"""The Pages direct-upload flow (derived from Wrangler 4.14.4, src/pages/upload.tsx and hash.ts).

1. GET  /accounts/{a}/pages/projects/{p}/upload-token   (API token)  -> short-lived JWT
2. POST /pages/assets/check-missing                     (JWT)        -> hashes Cloudflare lacks
3. POST /pages/assets/upload                            (JWT)        -> upload the missing files
4. POST /pages/assets/upsert-hashes                     (JWT)        -> mark all hashes as used
5. POST /accounts/{a}/pages/projects/{p}/deployments    (API token)  -> create the deployment

Calls 1 to 4 are not documented by Cloudflare and may change; they are all in this module.
A failure before call 5 leaves no deployment, so the live site stays as it was.
"""
from __future__ import annotations

import base64
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Iterable

import requests

from .errors import AuthenticationError, ConfigurationError, LimitError, PagesError
from .files import SPECIAL_FILES, PagesFile
from .hashing import page_hash
from .transport import Transport

MAX_FILES = 20_000
MAX_FILE_SIZE = 25 * 1024 * 1024
MAX_BATCH_BYTES = 40 * 1024 * 1024
MAX_BATCH_FILES = 2_000
DEFAULT_BASE_URL = "https://api.cloudflare.com/client/v4"


@dataclass(frozen=True)
class DeployResult:
    deployment_id: str
    url: str
    environment: str | None
    total_files: int
    uploaded_files: int
    skipped_files: int


class PagesDeployer:
    def __init__(self, api_token: str, account_id: str, project_name: str, *, base_url: str = DEFAULT_BASE_URL,
                 timeout: float = 30, max_attempts: int = 5, backoff: float = 1.0, concurrency: int = 3,
                 session: requests.Session | None = None, sleep: Callable[[float], None] = time.sleep):
        for name, value in (("API token", api_token), ("account ID", account_id), ("project name", project_name)):
            if not value or not str(value).strip():
                raise ConfigurationError(f"The {name} is empty.", step="validate")
        self.api_token = api_token.strip()
        self.account_id = account_id.strip()
        self.project_name = project_name.strip()
        self.concurrency = max(1, concurrency)
        self._transport = Transport(base_url, timeout=timeout, max_attempts=max_attempts, backoff=backoff,
                                    session=session, sleep=sleep)
        self._jwt: str | None = None
        self._jwt_generation = 0
        self._jwt_lock = threading.Lock()

    def __repr__(self) -> str:  # never show the token
        return f"PagesDeployer(account_id={self.account_id!r}, project_name={self.project_name!r})"

    # -- call 1 -------------------------------------------------------------------------------
    @property
    def _project_path(self) -> str:
        return f"/accounts/{self.account_id}/pages/projects/{self.project_name}"

    def _fetch_jwt(self) -> str:
        result = self._transport.request("GET", self._project_path + "/upload-token",
                                         token=self.api_token, step="upload-token")
        jwt = (result or {}).get("jwt") if isinstance(result, dict) else None
        if not jwt:
            raise PagesError("Cloudflare returned no upload token.", step="upload-token")
        return jwt

    def check_access(self) -> None:
        """Verify token, account and project (call 1). Raises before anything is uploaded."""
        with self._jwt_lock:
            self._jwt = self._fetch_jwt()
            self._jwt_generation += 1

    def _jwt_call(self, method: str, path: str, step: str, **kwargs):
        """A call authenticated with the JWT; on 401 refresh the JWT once (one refresh at a time)."""
        with self._jwt_lock:
            if self._jwt is None:
                self._jwt = self._fetch_jwt()
                self._jwt_generation += 1
            token, generation = self._jwt, self._jwt_generation
        try:
            return self._transport.request(method, path, token=token, step=step, **kwargs)
        except AuthenticationError:
            with self._jwt_lock:
                if self._jwt_generation == generation:  # nobody refreshed meanwhile
                    self._jwt = self._fetch_jwt()
                    self._jwt_generation += 1
                token = self._jwt
            return self._transport.request(method, path, token=token, step=step, **kwargs)

    # -- deploy -------------------------------------------------------------------------------
    def deploy(self, files: Iterable[PagesFile], *, branch: str = "main", commit_message: str | None = None,
               commit_hash: str | None = None, commit_dirty: bool | None = None,
               progress: Callable[[str, str], None] | None = None) -> DeployResult:
        def report(step: str, message: str) -> None:
            if progress:
                progress(step, message)

        files = list(files)
        by_path: dict[str, PagesFile] = {}
        for f in files:
            by_path[f.path] = f  # later duplicates win
        manifest_files = {p: f for p, f in by_path.items()
                          if p not in SPECIAL_FILES and p != "/_worker.js" and not p.startswith("/functions/")}
        special = {p: f for p, f in by_path.items() if p in SPECIAL_FILES}
        self._validate([*manifest_files.values(), *special.values()])

        report("upload-token", "Checking access")
        self.check_access()

        report("check-missing", "Hashing files")
        hashes: dict[str, str] = {}  # path -> hash
        by_hash: dict[str, PagesFile] = {}
        for path, f in manifest_files.items():
            with f.open() as stream:
                h = page_hash(stream, path)
            hashes[path] = h
            by_hash.setdefault(h, f)
        unique = list(by_hash)

        missing: list[str] = []
        if unique:
            report("check-missing", f"Asking which of {len(unique)} files are missing")
            result = self._jwt_call("POST", "/pages/assets/check-missing", "check-missing", json={"hashes": unique})
            wanted = set(result or [])
            missing = [h for h in unique if h in wanted]

        if missing:
            batches = self._batches(missing, by_hash)
            report("upload", f"Uploading {len(missing)} files in {len(batches)} batches")
            with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
                for _ in pool.map(lambda b: self._upload_batch(b, by_hash), batches):
                    pass

        if unique:
            report("upsert-hashes", "Marking files as used")
            self._jwt_call("POST", "/pages/assets/upsert-hashes", "upsert-hashes", json={"hashes": unique})

        report("create-deployment", "Creating the deployment")
        form: list[tuple[str, tuple]] = [
            ("manifest", (None, json.dumps({p: h for p, h in sorted(hashes.items())}))),
            ("branch", (None, branch)),
        ]
        if commit_message is not None:
            form.append(("commit_message", (None, commit_message)))
        if commit_hash is not None:
            form.append(("commit_hash", (None, commit_hash)))
        if commit_dirty is not None:
            form.append(("commit_dirty", (None, "true" if commit_dirty else "false")))
        for path, f in sorted(special.items()):
            with f.open() as stream:
                form.append((path.lstrip("/"), (path.lstrip("/"), stream.read(), f.resolved_content_type)))
        result = self._transport.request("POST", self._project_path + "/deployments", token=self.api_token,
                                         step="create-deployment", files=form)
        result = result or {}
        return DeployResult(deployment_id=str(result.get("id", "")), url=str(result.get("url", "")),
                            environment=result.get("environment"), total_files=len(manifest_files),
                            uploaded_files=len(missing), skipped_files=len(manifest_files) - len(missing))

    # -- helpers ------------------------------------------------------------------------------
    @staticmethod
    def _validate(files: Iterable[PagesFile]) -> None:
        files = list(files)
        if len(files) > MAX_FILES:
            raise LimitError(f"{len(files)} files; Cloudflare Pages allows at most {MAX_FILES}.", step="validate")
        for f in files:
            if f.size > MAX_FILE_SIZE:
                raise LimitError(f"{f.path} is larger than the 25 MiB limit ({f.size} bytes).", step="validate")

    @staticmethod
    def _batches(missing: list[str], by_hash: dict[str, PagesFile]) -> list[list[str]]:
        """Greedy split: at most 2,000 files and 40 MiB of base64 payload per batch."""
        batches: list[list[str]] = []
        current: list[str] = []
        current_bytes = 0
        for h in missing:
            size = (by_hash[h].size + 2) // 3 * 4
            if current and (len(current) >= MAX_BATCH_FILES or current_bytes + size > MAX_BATCH_BYTES):
                batches.append(current)
                current, current_bytes = [], 0
            current.append(h)
            current_bytes += size
        if current:
            batches.append(current)
        return batches

    def _upload_batch(self, batch: list[str], by_hash: dict[str, PagesFile]) -> None:
        payload = []
        for h in batch:
            f = by_hash[h]
            with f.open() as stream:
                content = stream.read()
            payload.append({"key": h, "value": base64.b64encode(content).decode("ascii"),
                            "metadata": {"contentType": f.resolved_content_type}, "base64": True})
        self._jwt_call("POST", "/pages/assets/upload", "upload", json=payload)
