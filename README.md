# jsk-cloudflare-pages

Deploy a static site to **Cloudflare Pages** by direct upload from Python, without Node.js or Wrangler.

This is **not an official Cloudflare client** and covers Pages deployment only. Depends only on
`requests` and `blake3`; no web framework.

> **Warning:** Cloudflare documents only the final "create deployment" call. The four upload calls
> (upload token, check-missing, upload, upsert-hashes) are not documented. They were derived from
> Wrangler 4.14.4 (`src/pages/upload.tsx`, `src/pages/hash.ts`) and can change without notice. They
> all live in `deployer.py`, and errors name the failing step.

## Usage

```python
from jsk_cloudflare_pages import PagesDeployer, PagesFile, files_from_directory

deployer = PagesDeployer(api_token, account_id, "my-project")
deployer.check_access()        # optional: fails early on a bad token, account or project

files = files_from_directory("site/")                       # a directory
files.append(PagesFile.from_bytes("/data.json", b"{}"))     # in-memory content
files.append(PagesFile.from_path("/big.bin", "/tmp/big"))   # a file elsewhere on disk
files.append(PagesFile.from_stream("/s.txt", lambda: open("s.txt", "rb"), size=12))  # streamed

result = deployer.deploy(files, branch="main", commit_message="Update")
print(result.url, result.uploaded_files, result.skipped_files)
```

- Files Cloudflare already has (same hash) are not uploaded again.
- `_headers`, `_redirects` and `_routes.json` are sent with the deployment; `_worker.js` and `functions/`
  are skipped (Pages Functions are not supported). `files_from_directory` also skips symlinks,
  `.DS_Store`, `node_modules` and `.git`.
- Content types come from the file extension (default `application/octet-stream`) unless given.
- A failure before the last call creates no deployment, so the live site stays as it was.
- Limits: 20,000 files and 25 MiB per file, checked before any request.
- Failed requests (network errors, 429, 5xx) are retried with exponential backoff; an expired upload
  token is refreshed once.

## Errors

All derive from `PagesError` with `step` (`validate`, `upload-token`, `check-missing`, `upload`,
`upsert-hashes`, `create-deployment`), `status` and `cloudflare_errors`. Subclasses:
`ConfigurationError`, `AuthenticationError`, `ProjectNotFoundError`, `LimitError`, `ApiError`,
`TransportError`. Messages are English; the token never appears in them.

## Testing without Cloudflare

```python
from jsk_cloudflare_pages.testing import FakePagesServer

with FakePagesServer(token="t") as server:
    PagesDeployer("t", "acc", "proj", base_url=server.base_url).deploy(files)
    assert server.deployments
```

Failure injection: `fail_next(path_suffix, status, times)`, `expire_jwt_after(n)`, `reject_token()`,
`unknown_project()`.

## Development

```sh
pip install -e '.[test]' && python -m pytest tests
```

MIT licence.
