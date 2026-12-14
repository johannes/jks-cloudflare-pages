import base64
import io

import blake3

from jsk_cloudflare_pages import page_hash


def reference(content: bytes, ext: str) -> str:
    return blake3.blake3(base64.b64encode(content) + ext.encode()).hexdigest()[:32]


def test_hash_matches_known_vector():
    h = page_hash(io.BytesIO(b"hello"), "/a.txt")
    assert len(h) == 32
    assert h == reference(b"hello", "txt")
    assert h == blake3.blake3(b"aGVsbG8=txt").hexdigest()[:32]


def test_hash_streaming_equals_whole_for_large_input():
    data = bytes(range(256)) * 3001 + b"xy"  # not a multiple of the chunk size
    assert page_hash(io.BytesIO(data), "/x.bin") == reference(data, "bin")


def test_hash_includes_extension():
    assert page_hash(io.BytesIO(b"a"), "/x.js") != page_hash(io.BytesIO(b"a"), "/x.css")
    assert page_hash(io.BytesIO(b"a"), "/noext") == reference(b"a", "")


def test_hash_of_stream_returning_short_reads():
    class Slow(io.RawIOBase):
        def __init__(self, data):
            self.b = io.BytesIO(data)

        def readable(self):
            return True

        def read(self, n=-1):
            return self.b.read(min(n, 7))

    data = b"abcdefghij" * 1000
    assert page_hash(Slow(data), "/a.txt") == reference(data, "txt")
