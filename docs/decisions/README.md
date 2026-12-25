# Decision records

Architecture and design decisions (ADRs). One file per decision: `ADR-NNN-slug.md`.

| ADR | Title | CR | Status |
|-----|-------|----|--------|
| [ADR-001](ADR-001-engine-factory-seam-for-offline-e2e-tests.md) | Inject the face engine through an `engine_factory` seam | CR-001 | accepted |
| [ADR-002](ADR-002-thumbnail-cleanup-by-resolved-location.md) | Delete unreferenced thumbnails by resolved location, opt-in per database | CR-001 | accepted |
| [ADR-003](ADR-003-prune-by-scan-root-no-mount-guard.md) | Prune rows for missing files under the scan roots, with no mounted-volume guard | CR-001 | accepted |
| [ADR-004](ADR-004-chromium-browser-tests-fail-not-skip.md) | Browser tests use Chromium, fail instead of skipping, and use a live uvicorn thread | CR-001 | accepted |
