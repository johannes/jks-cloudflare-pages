"""HTTP layer: bearer auth, timeouts, retry with exponential backoff, Cloudflare's JSON envelope.

This is the single seam to the network: a different client (for example an official SDK for the
documented "create deployment" call) can replace it by providing the same ``request`` method.
"""
from __future__ import annotations

import time
from typing import Any, Callable

import requests

from .errors import ApiError, AuthenticationError, PagesError, ProjectNotFoundError, TransportError

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class Transport:
    def __init__(self, base_url: str, *, timeout: float = 30, max_attempts: int = 5, backoff: float = 1.0,
                 session: requests.Session | None = None, sleep: Callable[[float], None] = time.sleep):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_attempts = max(1, max_attempts)
        self.backoff = backoff
        self.session = session or requests.Session()
        self.sleep = sleep

    def request(self, method: str, path: str, *, token: str, step: str, json: Any = None,
                data: Any = None, files: Any = None) -> Any:
        """Send a request and return the envelope's ``result``. Raises PagesError subclasses."""
        url = self.base_url + path
        last: PagesError | None = None
        for attempt in range(self.max_attempts):
            if attempt:
                self.sleep(self.backoff * 2 ** (attempt - 1))
            try:
                response = self.session.request(method, url, headers={"Authorization": f"Bearer {token}"},
                                                json=json, data=data, files=files, timeout=self.timeout)
            except requests.RequestException as exc:
                last = TransportError(f"Network error: {type(exc).__name__}", step=step)
                continue
            if response.status_code in RETRY_STATUSES:
                last = self._error(response, step)
                continue
            if response.status_code >= 400:
                raise self._error(response, step)
            return self._result(response, step)
        assert last is not None
        raise last

    @staticmethod
    def _envelope(response: requests.Response) -> dict:
        try:
            body = response.json()
        except ValueError:
            return {}
        return body if isinstance(body, dict) else {}

    def _error(self, response: requests.Response, step: str) -> PagesError:
        errors = tuple(str(e.get("message", e)) if isinstance(e, dict) else str(e)
                       for e in (self._envelope(response).get("errors") or []))
        status = response.status_code
        message = errors[0] if errors else f"HTTP {status}"
        cls = (AuthenticationError if status in (401, 403) else
               ProjectNotFoundError if status == 404 else ApiError)
        return cls(message, step=step, status=status, cloudflare_errors=errors)

    def _result(self, response: requests.Response, step: str) -> Any:
        body = self._envelope(response)
        if body.get("success") is False:
            raise self._error(response, step)
        if not body:
            raise ApiError("Unexpected answer from Cloudflare (no JSON envelope)", step=step,
                           status=response.status_code)
        return body.get("result")
