---
id: CR-002
source: chat
received_at: 2026-12-25T21:14:06+00:00
---

User feedback items covered by this CR (verbatim from the original feedback):
1. the html generated should group or show similar or same photos together.
2. in case of videos, if there are multiple instances of the face, then show only one instance or first instance.
4. it should let me bookmark and should have pagination

Agreed with the user earlier: the viewer lives in the local web server (`photos-finder web`, FastAPI), not the static results.html, which stays a simple summary. The web server can paginate server-side and store bookmarks in the database.

Carried over from CR-001 review (deferred to this CR):
- `duplicate_groups` (and the `duplicates` command) should only include media whose scan_status is processed/matched, consistent with search_matches.
- Browser tests in tests/e2e/ use the current web UI selectors (#q, #t, .card, data-path); update them for the rebuilt viewer (they are locked from CR-001, so changing them is a test-stage decision in this CR).

Out of scope (later CRs): delete files from the viewer (CR-3), face detection improvements (CR-4).
