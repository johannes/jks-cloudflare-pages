# jks-cloudflare-pages

[![CI](https://github.com/johannes/jks-cloudflare-pages/actions/workflows/ci.yml/badge.svg)](https://github.com/johannes/jks-cloudflare-pages/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/jks-cloudflare-pages)](https://pypi.org/project/jks-cloudflare-pages/)

Deploy a static site to **Cloudflare Pages** by direct upload from Python, without Node.js or Wrangler.

This is **not an official Cloudflare client** and covers Pages deployment only. Depends only on
`requests` and `blake3`; no web framework.

> **Warning:** Cloudflare documents only the final "create deployment" call. The four upload calls
> (upload token, check-missing, upload, upsert-hashes) are not documented. They were derived from
> Wrangler 4.14.4 (`src/pages/upload.tsx`, `src/pages/hash.ts`) and can change without notice. They
> all live in `deployer.py`, and errors name the failing step.

## Installation

```sh
pip install jks-cloudflare-pages
```

Requires Python 3.10 or newer.

## Credentials and token requirements

`PagesDeployer` needs three values:

| Value | Where to find it |
|---|---|
| `account_id` | Cloudflare dashboard → *Workers & Pages* → right-hand sidebar, or the 32-character hex ID in the dashboard URL |
| `project_name` | The Pages project's name (the `<name>` in `<name>.pages.dev`) |
| `api_token` | An API token created under *My Profile → API Tokens → Create Token → Custom token* |

The API token needs exactly one permission:

| Scope | Resource | Access |
|---|---|---|
| Account | Cloudflare Pages | **Edit** |

Under *Account Resources*, limit it to the one account that holds the project. No zone permissions are
needed, and neither is *Workers Scripts* (Pages Functions are not supported).

Notes:

- **Only API tokens work.** The legacy *Global API Key* (sent as `X-Auth-Key`/`X-Auth-Email`) does not:
  the library always sends `Authorization: Bearer <token>`.
- **The project must exist.** The library does not create projects. Create it once in the dashboard
  (*Workers & Pages → Create → Pages → Direct Upload*) or with `wrangler pages project create`. An
  unknown account or project raises `ProjectNotFoundError`. A token that is missing, expired or lacks
  the permission raises `AuthenticationError`.
- **The token is account-wide for Pages.** Cloudflare's Pages permission cannot be limited to one
  project, so the token can deploy to, change and delete *every* Pages project in that account. Treat
  it as a deploy secret: keep it in an environment variable or secret store, not in the repository.
  Consider setting a *TTL* and *Client IP Address Filtering* on the token.
- The API token is used only for the first call (fetching a short-lived upload JWT) and the last one
  (creating the deployment). The asset uploads in between use the JWT. When the JWT expires mid-deploy,
  the library fetches a new one once with the API token.
- `deployer.check_access()` checks token, account and project without uploading anything, so it is a
  good way to test a new token.

## Usage

```python
from jks_cloudflare_pages import PagesDeployer, PagesFile, files_from_directory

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
from jks_cloudflare_pages.testing import FakePagesServer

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

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). MIT licence.
