# 3. Recipes fail closed and say so

Status: accepted

## Context

Access-control and traffic-shaping configs tend to fail open: a missing list, an unknown host or an unexpected header silently lets traffic through.

## Decision

Where a recipe decides who gets in, the default is deny: unknown hosts get 404, clients not on the allowlist get 403, a CDN header is trusted only from CDN ranges, an unknown TLS name is closed. Rejections return a status code (403, 404, 429, 503) with `Retry-After` where a retry makes sense, and the tests assert the denial paths as carefully as the happy paths.

## Consequences

- A mistake in a list file locks people out instead of letting them in. That is noisier but safer, and the READMEs list the usual lock-out causes.
- Health checks and in-cluster proxies need explicit entries where an allowlist applies.
