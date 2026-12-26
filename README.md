# Photos Finder

Offline macOS face search for local photos and videos.

This v1 targets macOS on Apple Silicon. It uses InsightFace `buffalo_l`, stores results locally in SQLite, leaves original media untouched, generates thumbnails only for matches, and provides Markdown, HTML, and local web views.

## Install

Use Python 3.12+ with `uv`.

```bash
uv venv --python 3.12
uv sync --extra dev
```

InsightFace downloads the configured model on first use. After that, scanning runs locally.

## Configure

Create a config:

```bash
uv run photos-finder init-config config.yaml
```

Then edit:

- `reference_path`: folder containing 10–50 reference photos of one person
- `scan_paths`: local folders/drives to scan
- `output_dir`: generated database, logs, thumbnails, reports; defaults to `outputs`

Reference validation is strict. Each reference photo must contain exactly one face. If any image contains zero or multiple faces, validation fails.

For small, dark, blurry, side-angle, or glasses-heavy reference photos, the app runs extra reference-only detection passes by default:

```yaml
face_detection:
  det_size: 640
  reference_det_sizes:
    - 640
    - 960
    - 1280
  enhance_reference_images: true
  reference_tile_size: 1800
  reference_tile_overlap: 0.35
```

For very large images where the face is a small part of the frame, the app also runs overlapping tiled detection. If one reference still fails, the most reliable fix is to crop that image around the face and make the face brighter/larger. If needed, you can raise `reference_det_sizes` to `[640, 960, 1280, 1600]` or lower `reference_tile_size` to `1400`, but reference validation will be slower.

## Usage

```bash
uv run photos-finder verify --config config.yaml
uv run photos-finder scan --config config.yaml
uv run photos-finder report --config config.yaml
uv run photos-finder web --config config.yaml
```

Open the local web UI at:

```text
http://127.0.0.1:8765
```

The web viewer shows one card per matched file:

- A photo uses its best match. A video uses its first appearance of the face, with the timestamp.
- Copies of the same photo (identical content, or the same picture at another size or re-save)
  sit side by side under a "Same photo" label. `viewer.copy_max_distance` in the config
  (0-16, default 4) sets how close the perceptual hashes must be. Videos group only when
  byte-identical.
- Search, type, "Bookmarked only", sort (best match, newest file, path) and page size
  (10, 20, 50, 100, 200) are kept in the URL, so a page can be bookmarked or shared.
- The star on each card saves a bookmark by file path in SQLite. Bookmarks survive rescans.
- The server only accepts changes (bookmarks) from JSON requests sent from its own page on
  `127.0.0.1` or `localhost`.

The static `results.html` report stays a simple summary with one card per match.

## Commands

- `uv run photos-finder init-config config.yaml`: write a default YAML config
- `uv run photos-finder scan --config config.yaml`: run an incremental scan by default
- `uv run photos-finder scan --config config.yaml --full-scan`: force a full rescan
- `uv run photos-finder resume --config config.yaml`: resume with an incremental scan
- `uv run photos-finder report --config config.yaml`: generate `outputs/reports/results.md` and `results.html`
- `uv run photos-finder reindex --config config.yaml`: rebuild the identity embedding from reference photos
- `uv run photos-finder stats --config config.yaml`: print database statistics
- `uv run photos-finder verify --config config.yaml`: check config, database integrity, and scan paths
- `uv run photos-finder clean --config config.yaml`: delete generated `outputs` state after typing `DELETE`
- `uv run photos-finder find --config config.yaml`: search matches by similarity, type, and path
- `uv run photos-finder duplicates --config config.yaml`: show exact duplicates among matched media with SHA256 hashes
- `uv run photos-finder reclassify-noise --config config.yaml`: mark known `/Volumes` broad-scan noise as skipped
- `uv run photos-finder benchmark --config config.yaml`: lightweight IO hashing benchmark
- `uv run photos-finder web --config config.yaml`: start the local web viewer (paged, grouped, with bookmarks)

## Data layout

```text
outputs/
  database/photos_finder.sqlite
  logs/
  reference/
  reports/
  thumbnails/
```

Original media files are never modified.

## Database schema

Core tables:

- `identities`: single v1 identity with averaged reference embedding
- `media`: indexed media metadata, status, hashes, dimensions, duration
- `matches`: matching faces only, including embedding, similarity, bbox, timestamp, thumbnail
- `checkpoints`: resume/checkpoint markers
- `errors`: processing and filesystem errors

SQLite runs with WAL mode enabled.

## Performance notes

Defaults are conservative for a 16 GB Apple Silicon Mac:

- one model worker
- streaming traversal
- no full filename list in memory
- thumbnails generated only for matches
- hashes computed only for matched media unless command-specific work requires them

Raise `worker_count` only after measuring memory use. Multiple InsightFace model instances can consume significant RAM.

## Scanning all of `/Volumes`

You can scan all mounted local volumes:

```yaml
scan_paths:
  - /Volumes
```

Broad scans will encounter development dependencies, app bundles, simulator runtimes, Crossover pseudo-drives, cache files, and other files that are not personal media. The scanner now filters common false positives before processing, especially TypeScript files that end in `.ts` but are not MPEG transport-stream videos:

- `.d.ts`
- `.component.ts`
- `.service.ts`
- `.module.ts`
- `.test.ts`
- `.spec.ts`
- TypeScript files under `node_modules`

Reports separate current failures into:

- actionable failures
- expected broad-scan noise

If you already scanned `/Volumes` before this filtering existed, run:

```bash
uv run photos-finder reclassify-noise --config config.yaml
uv run photos-finder report --config config.yaml
```

This updates known noisy failed rows to `skipped` without deleting matches or source records.

This keeps `/Volumes` scans usable without requiring you to know every folder that might contain photos.

## Development

Run checks with:

```bash
uv run ruff check .
uv run mypy photos_finder
uv run pytest
```

## Privacy

All data stays local. The SQLite database stores face embeddings for the configured identity and matched faces. These are biometric data and should be treated as sensitive.

## Limitations in v1

- macOS only
- single identity only
- local filesystem only; network mounts are skipped
- OpenCV video sampling reports nearest sampled timestamp
- duplicate detection is exact SHA256 for matched media
- Metal/CoreML acceleration is attempted through available ONNX Runtime providers; CPU fallback is expected and supported
