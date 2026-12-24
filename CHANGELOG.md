# Changelog

## 0.1.0

- First version: deploy a set of files to a Cloudflare Pages project by direct upload (upload token,
  check-missing, batched upload with retry and JWT refresh, upsert-hashes, create deployment).
- File sources: directory, bytes, path, stream.
- `jks_cloudflare_pages.testing.FakePagesServer` for tests without network access.
- Supports Python 3.10 to 3.14, `requests>=2.28` and `blake3>=0.3`.
