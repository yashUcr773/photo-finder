---
id: CR-001
source: chat
received_at: 2026-12-25T17:40:28+00:00
---

User feedback after running photos-finder (verbatim):

i ran this on and here are my feedbacks.
1. the html generated should group or show similar or same photos together.
2. in case of videos, if there are multiple instances of the face, then show only one instance or first instance.
3. it should provide an option to delete the file from the html itself.
4. it should let me bookmark and should have pagination
5. can we improve the face detection logic?
6. suggest feature improvements.
7. add automation tests and e2e tests.

Agreed split (with the user): this CR covers item 7 only, done first so existing flows are covered before anything changes.
Scope of this CR: add automation tests and end-to-end tests for the existing photos-finder flows
(config -> scan/resume -> matches in the database -> markdown/HTML report -> web UI -> CLI commands),
including whatever test seams and fixtures that needs (for example synthetic media and a way to run
without the real InsightFace models), so the suite runs offline and in CI on macos-14.

Later CRs, out of scope here:
- CR-2 results viewer in the local web server (`photos-finder web`): group similar/same photos, one entry per video (first instance), pagination, bookmarks (items 1, 2, 4).
- CR-3 delete files from the web viewer (item 3).
- CR-4 general face detection improvements (item 5; no specific failure reported).
- Feature suggestions (item 6) are answered in chat, not built.
