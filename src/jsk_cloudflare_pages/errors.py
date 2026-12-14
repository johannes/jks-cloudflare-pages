"""Errors raised by jsk_cloudflare_pages. All carry the step of the deployment that failed."""
from __future__ import annotations

STEPS = ("validate", "upload-token", "check-missing", "upload", "upsert-hashes", "create-deployment")


class PagesError(Exception):
    """A deployment failed. ``step`` names the failing step (one of STEPS)."""

    def __init__(self, message: str, *, step: str, status: int | None = None,
                 cloudflare_errors: tuple[str, ...] = ()):
        super().__init__(message)
        self.message = message
        self.step = step
        self.status = status
        self.cloudflare_errors = tuple(cloudflare_errors)


class ConfigurationError(PagesError):
    """Token, account or project name is empty."""


class AuthenticationError(PagesError):
    """Cloudflare answered 401 or 403."""


class ProjectNotFoundError(PagesError):
    """Cloudflare answered 404 (unknown account or project)."""


class LimitError(PagesError):
    """More than 20,000 files, or a file larger than 25 MiB."""


class ApiError(PagesError):
    """Any other unsuccessful answer."""


class TransportError(PagesError):
    """The network failed even after the retries."""
