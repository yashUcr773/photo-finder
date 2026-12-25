# ADR-002: Delete unreferenced thumbnails by resolved location, opt-in per database

- **Status:** accepted
- **Date:** 2026-12-26
- **Change request:** CR-001

## Context

BR-002 requires that when a media row's matches are replaced or removed, thumbnail files no longer referenced by any match are deleted, and only inside `thumbnails_dir`. The stored `thumbnail_path` can spell the same file differently (relative or absolute, `/tmp` or `/private/tmp`). A plain string comparison deleted a still-referenced thumbnail (a review finding). Resolving every stored path on each call made a full rescan quadratic (220.9 ms per call at 10,000 matches). A leading-wildcard `LIKE` made pruning O(pruned x matches): 22.7 s at 10,000 rows and 85.2 s at 20,000.

## Decision

- `Database.__init__` takes `thumbnails_dir=None`. Only `run_scan` passes it. When it is `None`, nothing is deleted from disk, so any other caller that replaces matches keeps old behaviour.
- A candidate is deleted only if it resolves inside `thumbnails_dir`, is a file, and is not referenced by any match.
- Reference check: first an exact-path query using the new index `idx_matches_thumbnail ON matches(thumbnail_path)`. Candidates with no exact hit share one `SELECT DISTINCT thumbnail_path FROM matches WHERE thumbnail_path IS NOT NULL` per call, and only rows whose file name matches a candidate are resolved and compared by resolved location.
- This relies on thumbnail names being unique (`sha1(resolved media path)_<index>.jpg`).

## Alternatives considered

- **Compare stored strings.** Simple, but deletes still-referenced files when path spellings differ.
- **Resolve every stored path per call.** Correct, but quadratic on a full rescan.
- **`LIKE '%name'` per candidate.** Correct, but cannot use an index, so pruning was quadratic.
- **Store thumbnail paths in one canonical form at write time.** The cleanest option and recorded as follow-up 1, but it needs a change to the processor and a way to handle rows written earlier. It was not done in this CR.

## Consequences

- Pruning is 0.64 s at 10,000 rows (5,000 pruned) and 2.27 s at 20,000 (10,000 pruned).
- `replace_matches` that drops a thumbnail with no exact hit still scans `matches` once, so a `--full-scan` where K files lose matches costs O(K x matches). Fix: canonical storage (follow-up 1, before or with CR-4).
- If two different files ever shared a thumbnail name, a thumbnail could be kept that could have been deleted, never the reverse.
- A symlink loop in the thumbnails folder raises `RuntimeError`, which the `OSError` handlers miss (follow-up 2).
- Existing databases get the index on open (`CREATE INDEX IF NOT EXISTS`); no migration.
