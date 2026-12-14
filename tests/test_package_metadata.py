import pathlib
import tomllib

import jsk_cloudflare_pages

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_version_matches_pyproject_and_changelog():
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert meta["project"]["version"] == jsk_cloudflare_pages.__version__
    assert f"## {jsk_cloudflare_pages.__version__}" in (ROOT / "CHANGELOG.md").read_text()


def test_licence_is_mit():
    assert (ROOT / "LICENSE").read_text().startswith("MIT License")
    assert tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["license"] == "MIT"
