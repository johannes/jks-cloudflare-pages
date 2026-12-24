import os

import pytest

from jks_cloudflare_pages import PagesFile, files_from_directory, page_hash
from jks_cloudflare_pages.files import guess_content_type


def test_directory_skips_symlinks_dsstore_git_node_modules_functions_worker(tmp_path):
    (tmp_path / "index.html").write_text("x")
    (tmp_path / "js").mkdir()
    (tmp_path / "js" / "a.js").write_text("a")
    (tmp_path / ".DS_Store").write_text("")
    (tmp_path / "js" / ".DS_Store").write_text("")
    (tmp_path / "node_modules" / "m").mkdir(parents=True)
    (tmp_path / "node_modules" / "m" / "i.js").write_text("")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("")
    (tmp_path / "functions").mkdir()
    (tmp_path / "functions" / "f.js").write_text("")
    (tmp_path / "_worker.js").write_text("")
    os.symlink(tmp_path / "index.html", tmp_path / "link.html")
    os.symlink(tmp_path / "js", tmp_path / "linkdir")
    assert [f.path for f in files_from_directory(tmp_path)] == ["/index.html", "/js/a.js"]


def test_bytes_path_and_stream_sources_hash_identically(tmp_path):
    (tmp_path / "f.txt").write_bytes(b"content")
    sources = [PagesFile.from_bytes("/f.txt", b"content"),
               PagesFile.from_path("/f.txt", tmp_path / "f.txt"),
               PagesFile.from_stream("/f.txt", lambda: open(tmp_path / "f.txt", "rb"), 7)]
    hashes = set()
    for f in sources:
        with f.open() as s:
            hashes.add(page_hash(s, f.path))
        assert f.size == 7
    assert len(hashes) == 1


def test_content_type_guess_and_default():
    assert guess_content_type("/a.html") == "text/html"
    assert guess_content_type("/a.geojson") == "application/geo+json"
    assert guess_content_type("/a.unknownext") == "application/octet-stream"
    assert PagesFile.from_bytes("/a.html", b"", "text/x-custom").resolved_content_type == "text/x-custom"


def test_path_is_normalised_and_validated():
    assert PagesFile.from_bytes("a/b.txt", b"").path == "/a/b.txt"
    with pytest.raises(ValueError):
        PagesFile.from_bytes("/a/../b", b"")
