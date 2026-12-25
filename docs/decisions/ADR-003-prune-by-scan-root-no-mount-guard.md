# ADR-003: Prune rows for missing files under the scan roots, with no mounted-volume guard

- **Status:** accepted
- **Date:** 2026-12-26
- **Change request:** CR-001

## Context

Nothing removed `media` rows for files that were deleted from disk, so reports and the web UI kept listing them. The user asked to delete rows on the next scan. Two questions followed: which rows may be deleted, and whether an unplugged drive counts as "gone". A third came up during the build: what a path that disappears at stat time, or a broken symlink, should become.

## Decision

- At the end of every scan (`scan`, `--full-scan`, `resume`) `Database.prune_missing(config.scan_paths)` deletes each `media` row whose path is under a configured scan root and whose file no longer exists, together with its matches. The count is returned as `pruned`.
- Rows outside every current scan root are never touched, so editing `scan_paths` does not wipe other rows (added by Claude, confirmed by the user at checkpoint 1).
- No mounted-volume guard (user decision). A scan with an unplugged drive deletes that drive's rows, and a rescan restores them.
- "Gone" means `os.stat` raises `FileNotFoundError` or `NotADirectoryError`; a dangling symlink counts as gone. Other errors, such as `PermissionError`, count as present and are never pruned.
- At stat time in the scan loop, a missing path or broken symlink is counted as `vanished`, logged as a warning, and gets no media row and no `errors` row (user decision at checkpoint 3, round 2). Other `OSError`s are recorded as `failed`.

## Alternatives considered

- **Only prune files that were visited and are missing.** Misses files under scan roots that were never reached, and ties pruning to traversal.
- **A mounted-volume guard that skips pruning when a root is missing.** Safer for external drives, but the user chose simplicity over protection against a rescan cost.
- **Prune everything not seen in this scan.** Would delete rows outside the current scan roots.
- **Record a broken symlink as `failed`.** A `failed` row for a dangling symlink was never pruned once its target returned as a directory, and added an `errors` row on every scan.

## Consequences

- Destructive by design: the first scan after upgrading also prunes rows whose files are already gone.
- `pruned` and `vanished` are new counters in the `scan` and `resume` output.
- Pruning re-stats every row at the end of each scan, which roughly doubles filesystem calls on an unchanged `resume` over a network volume (follow-up 10).
- Persistent `PermissionError` paths add one `errors` row per scan (follow-up 8).
- A dangling symlink is not visible in "Current failed media" or `stats()['by_status']`.
- There are two public prune methods (`prune_missing`, and the alias `prune_missing_media` kept for a locked test helper).
