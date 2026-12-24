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

Releases are published by GitHub Actions (`.github/workflows/release.yml`) with PyPI
[Trusted Publishing](https://docs.pypi.org/trusted-publishers/), so no PyPI token is stored anywhere.

1. Set the version in `pyproject.toml` and `src/jks_cloudflare_pages/__init__.py` and add a
   `CHANGELOG.md` section `## X.Y.Z` (a test checks that the three agree).
2. Commit and push to `main`, and wait for CI to pass.
3. `git tag -a vX.Y.Z -m "jks-cloudflare-pages X.Y.Z" && git push origin vX.Y.Z`

The release workflow then runs CI again (without the optional macOS job), checks that the tag matches the package version, uploads
to PyPI (with attestations) and creates a GitHub release with the distributions, using the
CHANGELOG section as release notes. A version on PyPI can never be uploaded again, so a mistake
means a new version.

### One-time setup

- **PyPI:** project *jks-cloudflare-pages* → *Settings → Publishing → Add a new publisher* →
  GitHub, owner `johannes`, repository `jks-cloudflare-pages`, workflow `release.yml`,
  environment `pypi`.
- **GitHub:** *Settings → Environments → New environment* `pypi`. Under *Deployment branches and
  tags*, allow only tags matching `v*`; optionally add yourself as required reviewer, so every
  upload waits for a click.
