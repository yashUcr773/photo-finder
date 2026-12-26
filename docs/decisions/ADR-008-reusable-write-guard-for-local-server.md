# ADR-008: A reusable `guard_writes` dependency protects state-changing routes

- **Status:** accepted
- **Date:** 2026-12-26
- **Change request:** CR-002

## Context

The bookmark API is the local server's first write endpoint. A server bound to 127.0.0.1 can still be attacked by a web page in the user's browser, through cross-site requests or DNS rebinding. A later CR will add delete, which makes this more important.

## Decision

`guard_writes` in `web/app.py` is a FastAPI dependency (BR-009). It returns 403 and changes nothing unless all of these hold:

- the content type is `application/json`;
- the `Host` header is `127.0.0.1:<port>` or `localhost:<port>`;
- any `Origin` header equals `http://<Host header>`.

Every state-changing route must add `dependencies=[Depends(guard_writes)]` (recorded in `.factory/conventions.md`). Media ids in paths are taken as strings and matched in full against `[0-9]{1,18}` with `fullmatch`. An earlier `^\d{1,18}$` with `match` accepted `1%0A` and non-ASCII digits, which broke AC-23.

## Alternatives considered

- **No guard:** leaves the bookmark API, and later delete, open to cross-site requests.

## Consequences

- The Origin check is strict. A page loaded from `localhost:<port>` posting to `127.0.0.1:<port>` is rejected. The viewer always posts to its own origin, so normal use is not affected.
- The guard is a shared mechanism, so the delete CR gets the same protection by adding one dependency.
- GET requests never change state.
