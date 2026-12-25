# Project notes for Claude

<!-- software-factory:start -->
## Software Factory

This repo uses the Software Factory pipeline for feature work. Before changing behaviour:

- Business rules (source of truth): `docs/business-rules.md`. Read it before touching code that enforces a rule, and keep rule IDs (BR-n) stable.
- Change history, one doc per change request with a code-location map: `docs/changes/README.md`
- Architecture and design decisions: `docs/decisions/`
- Pipeline config (test, lint, typecheck and coverage commands): `.factory/config.json`; code conventions: `.factory/conventions.md`
- Per-request specs, test plans and reviews: `.factory/runs/CR-*/`

Start a change with `/software-factory:factory <request>`; resume with `/software-factory:factory resume`.
<!-- software-factory:end -->
