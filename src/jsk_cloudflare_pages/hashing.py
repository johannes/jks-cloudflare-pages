"""The file hash Cloudflare Pages uses: blake3(base64(content) + extension)[:32]."""
from __future__ import annotations

import base64
import os
from typing import BinaryIO

import blake3

# A multiple of 3, so base64 of each chunk has no padding and chunks concatenate correctly.
_CHUNK = 3 * 64 * 1024


def extension_of(path: str) -> str:
    """The extension without the dot ('' if none), as Wrangler's path.extname(...).substring(1)."""
    return os.path.splitext(path)[1][1:]


def page_hash(stream: BinaryIO, path: str) -> str:
    """Hash a stream in one pass without holding the whole file in memory."""
    hasher = blake3.blake3()
    while True:
        chunk = stream.read(_CHUNK)
        if not chunk:
            break
        while len(chunk) < _CHUNK:  # fill, so only the last chunk may need padding
            more = stream.read(_CHUNK - len(chunk))
            if not more:
                break
            chunk += more
        hasher.update(base64.b64encode(chunk))
        if len(chunk) < _CHUNK:
            break
    hasher.update(extension_of(path).encode())
    return hasher.hexdigest()[:32]
