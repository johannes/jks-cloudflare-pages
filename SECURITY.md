# Security policy

## Supported versions

Only the latest release gets fixes. The project is pre-1.0, so a fix may come with other changes.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem. Use GitHub's private reporting instead:
*Security → Report a vulnerability* on
[github.com/johannes/jks-cloudflare-pages](https://github.com/johannes/jks-cloudflare-pages/security/advisories/new).

Include the version, what you did, and what happened. You can expect a first answer within a week.

## Scope

This library handles a Cloudflare API token that can deploy to and change every Pages project in
an account. These are in scope, for example:

- the API token or the upload JWT appearing in exceptions, logs, `repr()` or anything sent to a
  host other than the configured `base_url`
- files outside the given directory being uploaded (for example through symlinks or `..` paths)
- TLS verification being weakened

Not in scope: Cloudflare's own API and services (report those to
[Cloudflare](https://www.cloudflare.com/disclosure/)), and `jks_cloudflare_pages.testing`, which is
meant for tests only and listens on localhost.
