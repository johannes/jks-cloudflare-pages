"""File sources for a deployment."""
from __future__ import annotations

import io
import mimetypes
import os
from dataclasses import dataclass
from typing import BinaryIO, Callable, Iterable

DEFAULT_IGNORE = ("_worker.js", "functions", ".DS_Store", "node_modules", ".git")
SPECIAL_FILES = ("/_headers", "/_redirects", "/_routes.json")
DEFAULT_CONTENT_TYPE = "application/octet-stream"

_EXTRA_TYPES = {".geojson": "application/geo+json", ".webmanifest": "application/manifest+json",
                ".js": "text/javascript", ".mjs": "text/javascript", ".svg": "image/svg+xml"}


def guess_content_type(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in _EXTRA_TYPES:
        return _EXTRA_TYPES[ext]
    return mimetypes.guess_type(path)[0] or DEFAULT_CONTENT_TYPE


def normalize_path(path: str) -> str:
    path = "/" + path.replace("\\", "/").lstrip("/")
    if path.endswith("/") or "/../" in path + "/" or "/./" in path:
        raise ValueError(f"invalid site path: {path!r}")
    return path


@dataclass(frozen=True)
class PagesFile:
    """One file of the site. ``open`` returns a fresh binary stream every call (read twice: hash, upload)."""

    path: str
    open: Callable[[], BinaryIO]
    size: int
    content_type: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "path", normalize_path(self.path))

    @property
    def resolved_content_type(self) -> str:
        return self.content_type or guess_content_type(self.path)

    @classmethod
    def from_bytes(cls, path: str, data: bytes, content_type: str | None = None) -> "PagesFile":
        data = bytes(data)
        return cls(path, lambda: io.BytesIO(data), len(data), content_type)

    @classmethod
    def from_path(cls, path: str, disk_path: str | os.PathLike, content_type: str | None = None) -> "PagesFile":
        disk_path = os.fspath(disk_path)
        return cls(path, lambda: open(disk_path, "rb"), os.path.getsize(disk_path), content_type)

    @classmethod
    def from_stream(cls, path: str, opener: Callable[[], BinaryIO], size: int,
                    content_type: str | None = None) -> "PagesFile":
        return cls(path, opener, size, content_type)


def files_from_directory(root: str | os.PathLike, *, ignore: Iterable[str] = DEFAULT_IGNORE) -> list[PagesFile]:
    """All regular files below ``root``, sorted by path. Symlinks and ignored names are skipped."""
    root = os.fspath(root)
    ignored = set(ignore)
    result: list[PagesFile] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = os.path.relpath(dirpath, root)
        top_level = rel_dir == "."
        # "functions" and "_worker.js" are only special at the top level; the other names anywhere.
        dirnames[:] = sorted(d for d in dirnames
                             if not os.path.islink(os.path.join(dirpath, d))
                             and d not in ignored - {"functions", "_worker.js"}
                             and not (top_level and d in ignored))
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            if name in ignored - {"functions", "_worker.js"} or (top_level and name in ignored):
                continue
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            rel = os.path.relpath(full, root)
            result.append(PagesFile.from_path(rel, full))
    result.sort(key=lambda f: f.path)
    return result
