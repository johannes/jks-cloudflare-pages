"""A fake Cloudflare Pages server for tests, so applications need no network access to Cloudflare.

    with FakePagesServer() as server:
        deployer = PagesDeployer("t", "acc", "proj", base_url=server.base_url)
        deployer.deploy(files)
        assert server.deployments[0]["manifest"]

It implements the five calls of the direct-upload flow over real HTTP on 127.0.0.1.
"""
from __future__ import annotations

import base64
import email
import email.policy
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakePagesServer:
    def __init__(self, token: str = "t", project: str | None = None, upload_delay: float = 0.0):
        self.token = token
        self.project = project          # None: every project name exists
        self.upload_delay = upload_delay
        self.blobs: dict[str, bytes] = {}
        self.blob_types: dict[str, str] = {}
        self.upserted: list[list[str]] = []
        self.requests: list[dict] = []   # {"method", "path", "auth", "json"}
        self.deployments: list[dict] = []
        self.max_concurrent_uploads = 0
        self._lock = threading.Lock()
        self._failures: list[dict] = []
        self._jwt_counter = 0
        self._valid_jwts: set[str] = set()
        self._jwt_calls: dict[str, int] = {}
        self._expire_after: int | None = None
        self._active_uploads = 0
        self._token_rejected = False
        self._project_unknown = False
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    # -- control ------------------------------------------------------------------------------
    def fail_next(self, path_suffix: str, status: int, times: int = 1, message: str = "injected failure") -> None:
        """The next ``times`` requests whose path ends with ``path_suffix`` answer ``status``."""
        self._failures.append({"suffix": path_suffix, "status": status, "times": times, "message": message})

    def expire_jwt_after(self, calls: int) -> None:
        """The current upload JWT stops working after ``calls`` successful JWT calls (once)."""
        self._expire_after = calls

    def reject_token(self) -> None:
        self._token_rejected = True

    def unknown_project(self) -> None:
        self._project_unknown = True

    def requests_to(self, path_suffix: str) -> list[dict]:
        return [r for r in self.requests if r["path"].endswith(path_suffix)]

    @property
    def base_url(self) -> str:
        assert self._httpd is not None, "server not started"
        return f"http://127.0.0.1:{self._httpd.server_address[1]}"

    def __enter__(self) -> "FakePagesServer":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    def start(self) -> None:
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                status, payload = server._dispatch(self.command, self.path, self.headers, body)
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = _handle

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        self._thread = threading.Thread(target=self._httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    # -- the protocol -------------------------------------------------------------------------
    @staticmethod
    def _error(status: int, message: str):
        return status, {"success": False, "errors": [{"code": status, "message": message}], "result": None}

    @staticmethod
    def _ok(result):
        return 200, {"success": True, "errors": [], "messages": [], "result": result}

    def _dispatch(self, method: str, path: str, headers, body: bytes):
        auth = (headers.get("Authorization") or "").removeprefix("Bearer ")
        parsed = None
        if body and "json" in (headers.get("Content-Type") or ""):
            parsed = json.loads(body)
        with self._lock:
            self.requests.append({"method": method, "path": path, "auth": auth, "json": parsed})
            for failure in self._failures:
                if failure["times"] > 0 and path.endswith(failure["suffix"]):
                    failure["times"] -= 1
                    return self._error(failure["status"], failure["message"])
        try:
            return self._route(method, path, auth, headers, body, parsed)
        except Exception as exc:  # a bug in a test would otherwise hang the client
            return self._error(500, f"fake server error: {exc!r}")

    def _check_jwt(self, auth: str):
        with self._lock:
            if auth not in self._valid_jwts:
                return self._error(401, "Authentication error (jwt expired or invalid)")
            self._jwt_calls[auth] = self._jwt_calls.get(auth, 0) + 1
            if self._expire_after is not None and self._jwt_calls[auth] >= self._expire_after:
                self._valid_jwts.discard(auth)
                self._expire_after = None
        return None

    def _route(self, method, path, auth, headers, body, parsed):
        if path.startswith("/pages/assets/"):
            denied = self._check_jwt(auth)
            if denied:
                return denied
            if path == "/pages/assets/check-missing":
                with self._lock:
                    return self._ok([h for h in parsed["hashes"] if h not in self.blobs])
            if path == "/pages/assets/upload":
                with self._lock:
                    self._active_uploads += 1
                    self.max_concurrent_uploads = max(self.max_concurrent_uploads, self._active_uploads)
                try:
                    if self.upload_delay:
                        time.sleep(self.upload_delay)
                    with self._lock:
                        for item in parsed:
                            self.blobs[item["key"]] = base64.b64decode(item["value"])
                            self.blob_types[item["key"]] = item["metadata"]["contentType"]
                finally:
                    with self._lock:
                        self._active_uploads -= 1
                return self._ok({"successful_key_count": len(parsed), "unsuccessful_keys": []})
            if path == "/pages/assets/upsert-hashes":
                with self._lock:
                    self.upserted.append(list(parsed["hashes"]))
                return self._ok(None)
            return self._error(404, "no such endpoint")

        parts = path.split("?")[0].strip("/").split("/")
        # accounts/{a}/pages/projects/{p}/<what>
        if len(parts) == 6 and parts[0] == "accounts" and parts[2:4] == ["pages", "projects"]:
            project, what = parts[4], parts[5]
            if auth != self.token or self._token_rejected:
                return self._error(403, "Authentication error: invalid API token")
            if self._project_unknown or (self.project is not None and project != self.project):
                return self._error(404, f"Project not found. The specified project name does not match any of your existing projects. ({project})")
            if what == "upload-token" and method == "GET":
                with self._lock:
                    self._jwt_counter += 1
                    jwt = f"jwt-{self._jwt_counter}"
                    self._valid_jwts.add(jwt)
                return self._ok({"jwt": jwt})
            if what == "deployments" and method == "POST":
                return self._create_deployment(project, headers, body)
        return self._error(404, "no such endpoint")

    def _create_deployment(self, project: str, headers, body: bytes):
        message = email.message_from_bytes(
            b"Content-Type: " + headers["Content-Type"].encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + body,
            policy=email.policy.HTTP)
        fields: dict[str, str] = {}
        special: dict[str, bytes] = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if part.get_filename():
                special[name] = part.get_payload(decode=True)
            else:
                fields[name] = part.get_content()
        manifest = json.loads(fields.get("manifest", "{}"))
        with self._lock:
            absent = sorted(h for h in manifest.values() if h not in self.blobs)
            if absent:
                return self._error(400, f"Missing files for manifest hashes: {absent[:3]}")
            deployment_id = f"dep{len(self.deployments) + 1:04d}"
            self.deployments.append({"id": deployment_id, "project": project, "manifest": manifest,
                                     "fields": fields, "special": special})
        return self._ok({"id": deployment_id, "url": f"https://{deployment_id}.{project}.pages.dev",
                         "environment": "production" if fields.get("branch") == "main" else "preview"})
