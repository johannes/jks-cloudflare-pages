# Contributing

Bug reports and pull requests are welcome at
[github.com/johannes/jks-cloudflare-pages](https://github.com/johannes/jks-cloudflare-pages).
For security problems see [SECURITY.md](SECURITY.md).

## Setup

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e '.[test]'
python -m pytest
```

The tests use `jks_cloudflare_pages.testing.FakePagesServer` and never touch the network or
Cloudflare. Please keep it that way. A new API behaviour gets a matching change in the fake server.

## Guidelines

- Supported: Python 3.10 and newer. Runtime dependencies stay limited to `requests` and `blake3`.
- Every Cloudflare call lives in `deployer.py`. Four of them are not documented by Cloudflare. If
  you change one, say in the pull request where the new behaviour comes from (a Wrangler version and
  file, or an observed API response).
- Never let the API token or the JWT reach a message, log line or `repr()`.
- Add a line to `CHANGELOG.md` under the next version for any change a user would notice.

## Releasing

1. Set the version in `pyproject.toml` and `src/jks_cloudflare_pages/__init__.py` and add a
   `CHANGELOG.md` section with that version (a test checks that the three agree).
2. Commit, tag `vX.Y.Z` and push the tag.
3. `python -m build && python -m twine check dist/* && python -m twine upload dist/*`
