# Changelog

## 0.2.1

- No changes to the API or behaviour.
- CI: the macOS job is optional. Its failure does not fail CI, and releases no longer wait for a
  macOS runner.

## 0.2.0

- Status is now beta (was alpha). No changes to the API or behaviour since 0.1.0.
- Releases are built and published by GitHub Actions with PyPI Trusted Publishing, with
  attestations; CI tests Python 3.10 to 3.14 on Linux, macOS and Windows, and the oldest supported
  `requests` and `blake3`.

## 0.1.0

- First version: deploy a set of files to a Cloudflare Pages project by direct upload (upload token,
  check-missing, batched upload with retry and JWT refresh, upsert-hashes, create deployment).
- File sources: directory, bytes, path, stream.
- `jks_cloudflare_pages.testing.FakePagesServer` for tests without network access.
- Supports Python 3.10 to 3.14, `requests>=2.28` and `blake3>=0.3`.
