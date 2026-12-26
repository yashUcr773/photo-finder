# Code conventions (photos-finder)

Derived from the code as it stands (CR-free baseline). Cited paths are relative to the repo root.

## Stack and commands
- Python 3.12 package `photos_finder` managed by uv (`pyproject.toml`, `[tool.uv] package = true`). Entry point: `photos_finder.cli.app:app` (Typer).
- Runtime: Typer CLI, FastAPI read-only web UI, pydantic v2 BaseModel config (not BaseSettings), PyYAML config, SQLite via stdlib `sqlite3`, InsightFace/onnxruntime, OpenCV, Pillow, rawpy, imagehash, Jinja2 (declared in pyproject but unused in code).
- Commands (see `.factory/config.json`): test `uv run python -m pytest -q`, lint `uv run ruff check .`, typecheck `uv run python -m mypy photos_finder`. CI (`.github/workflows/ci.yml`) runs `uv sync --extra dev`, ruff, mypy, pytest on macos-14.
- Ruff: line-length 100, target py312, rules `E,F,I,UP,B,SIM` (`pyproject.toml` `[tool.ruff*]`). Mypy: non-strict, `ignore_missing_imports = true` (`[tool.mypy]`).
- Use `uv run python -m <tool>` rather than bare console scripts (stale shebangs in `.venv`).

## Layout and module organization
- One sub-package per concern, each with an `__init__.py` that is only a docstring (e.g. `photos_finder/database/__init__.py`, `photos_finder/scanner/__init__.py`). Do not add re-exports to them; import from the defining module.
- Packages: `cli/app.py` (Typer commands), `config/settings.py` (AppConfig), `constants.py` (extension sets, default paths), `database/{db,schema}.py`, `models/media.py` (frozen dataclasses), `reports/generator.py`, `scanner/{scan,processor,classifier}.py`, `utils/{files,logging}.py`, `vision/{face_engine,hashing}.py`, `web/{app,grouping,paging,render}.py` (app: routes, cache and write guard; grouping and paging: pure functions; render: escaped HTML).
- Orchestration lives in `scanner/scan.py` (`run_scan`, `prepare_identity`); per-file work in `scanner/processor.py` (`MediaProcessor`); pure path/extension rules in `scanner/classifier.py`.
- Module docstring on every module (one line, e.g. `"""SQLite repository layer."""`). Tests have none.
- Keep the layering: CLI and web call into `scanner`, `reports`, `database`; `database` and `config` do not import from `cli` or `web`.

## Module header and typing
- Every source module starts with the docstring then `from __future__ import annotations` (all files under `photos_finder/` that have code). Tests do not use it.
- Modern syntax: `X | None`, `list[...]`, `dict[...]`, `set[str]`; no `typing.Optional`/`List`. `typing.Any` is used for loose dicts/rows (`database/db.py`, `reports/generator.py`).
- Annotate all public functions and return types (`-> None`, `-> Path`, `-> dict[str, int]`). Methods use `self` without annotation.
- Dataclasses: `@dataclass(frozen=True)` for value objects (`models/media.py` FaceMatch, ProcessResult; `scanner/classifier.py` Classification; `utils/files.py` FileIdentity). Pydantic `BaseModel` for config only (`config/settings.py`).
- Keyword-only args for multi-parameter calls with optional flags: `def upsert_media(self, *, path, ...)` (`database/db.py`), `run_scan(config, *, full_scan=False, ...)` (`scanner/scan.py`), `_match_faces(..., *, timestamp=...)` (`scanner/processor.py`).
- Constants are module-level `UPPER_CASE` (`constants.py`, `scanner/classifier.py: MIN_REASONABLE_MEDIA_BYTES`, `TYPESCRIPT_SUFFIXES`).
- No type aliases; `np.ndarray` is used directly in signatures.

## Naming
- Modules and functions: `snake_case`; classes `PascalCase`; private helpers prefixed `_` (`MediaProcessor._match_faces`, `_process_video`, `FaceEngine._providers`).
- Module loggers are named `LOGGER` (uppercase), not `logger` (`scanner/scan.py:17`, `scanner/processor.py:16`, `vision/face_engine.py:28`). Follow this.
- Config fields are snake_case and map 1:1 to YAML keys (`config.example.yaml`, `config/settings.py`). Nested sections are separate BaseModel classes (`FaceDetectionConfig`, `VideoSamplingConfig`, `CheckpointConfig`).
- Database tables plural snake (`identities`, `media`, `matches`, `checkpoints`, `errors`); indexes `idx_<table>_<col>` (`database/schema.py`).
- Status values are lowercase strings: `scan_status` in {`processed`, `matched`, `failed`, `skipped`, `pending`}; `media_type` in {`image`, `video`, `unknown`}.

## Docstrings and comments
- Docstrings on classes and public functions, imperative/short (`"""Fetch media row by path."""`). Multi-line only when behaviour needs explaining (`config/settings.py: FaceDetectionConfig`, `scanner/classifier.py` header).
- Comments are rare and explain why (e.g. `# pragma: no cover - optional dependency import guard`, `vision/face_engine.py:15`).

## Configuration
- Single YAML file loaded by `load_config(path)` -> `AppConfig.model_validate` (`config/settings.py`). `None` path returns defaults. `write_default_config` dumps defaults for `init-config`.
- Derived paths are properties on `AppConfig` (`reports_dir`, `thumbnails_dir`, `logs_dir`, `reference_store_path`); create them with `ensure_output_dirs()` (`config/settings.py`). Call it before writing.
- Validators: `@field_validator(...)` + `@classmethod` for normalization (`normalize_extensions` lowercases and dots extensions).
- Defaults live in `constants.py` (`DEFAULT_DB_PATH`, `DEFAULT_THRESHOLD`) and are referenced from settings; do not hard-code paths elsewhere.
- `config.yaml` and `reference/` are local, gitignored artifacts (`.gitignore`); `config.example.yaml` is the documented template.

## Error handling
- Expected user-facing failures: raise `ValueError` with a message that tells the user the fix (e.g. `vision/face_engine.py:168-185`, `No reference images found`, "must contain exactly one detectable face ... remove this reference, or raise ..."). Keep messages actionable.
- CLI converts `ValueError` into `typer.Exit(1)` after printing a red rich message: pattern `except ValueError as exc: print(f"[red]...:[/red] {exc}"); raise typer.Exit(1) from exc` (`cli/app.py:46-51`, `:58-63`, `:80-85`). Use `raise ... from exc`.
- Per-file processing never aborts a scan: `MediaProcessor` catches `Exception`, logs with `LOGGER.exception("Failed to process image %s", path)` and returns `ProcessResult(status="failed", error=str(exc))` (`scanner/processor.py:85-88`, `:131-134`). Failures are persisted via `db.upsert_media(status="failed")` and `db.add_error(path, stage, message)` (`database/db.py`), and retried on later scans (`docs/architecture.md`).
- Stat/IO errors: catch `OSError`, record via `db.add_error`, increment `counters["failed"]`, `continue` (`scanner/scan.py:66-79`).
- Broad `except Exception` is accepted only at optional-dependency imports (`vision/face_engine.py:15-25`) and at best-effort helpers that return a safe default (`vision/hashing.py:30`, `utils/files.py:60`). Do not add new broad catches in business logic.
- Internal invariant failures raise `RuntimeError` (`scanner/scan.py:55`, `vision/face_engine.py:36`).
- Database `message` is truncated to 4000 chars before insert (`database/db.py: add_error`).

## Logging
- Std `logging` only. `utils/logging.py: setup_logging(log_dir, verbose)` installs console + `app.log` (14 days) + `errors.log` (ERROR, 30 days) handlers on the root logger; it clears existing handlers. Call it once via the CLI helper `cli/app.py: cfg()`.
- Format: `%(asctime)s %(processName)s %(levelname)s %(name)s: %(message)s`.
- Use lazy `%s` arguments, not f-strings, in log calls (`LOGGER.info("Initializing InsightFace model=%s ...", ...)`).
- User-facing CLI output uses `from rich import print` with markup (`[red]`, `[green]`), not logging (`cli/app.py:9`).

## Database access
- `database/db.py: Database` is a small repository over `sqlite3` with `row_factory = sqlite3.Row`; schema applied with `executescript(SCHEMA)` in `__init__` (`database/schema.py`). Use it as a context manager (`with Database(path) as db:`) so `close()` runs.
- Write methods are explicit (`upsert_identity`, `upsert_media`, `replace_matches`, `add_error`, `checkpoint`) and each calls `self.conn.commit()` immediately. Add new writes the same way; do not leave transactions open across methods.
- Use parameterized SQL (`?` placeholders). The one dynamic query (`search_matches`) builds only the WHERE clause from fixed fragments and binds values through `params`. Keep that rule.
- Upserts use `INSERT ... ON CONFLICT(...) DO UPDATE` with `COALESCE(excluded.x, media.x)` for hash fields (`database/db.py: upsert_media`).
- Embeddings are stored as float32 BLOBs via `embedding_to_blob` / `embedding_from_blob`; bbox as JSON text.
- Schema changes are edited in `database/schema.py` with `CREATE ... IF NOT EXISTS`; there is no migration framework. Note this when schema changes are needed (`docs/schema.md`).
- Raw `conn.execute` is also used directly from `reports/generator.py` (`db.conn.execute(...)`). Prefer adding a method to `Database` instead.
- Paths are stored as `str(path)`; rows come back as `sqlite3.Row` (index by column name).

## Scanning and file handling
- Use `pathlib.Path` everywhere; open files with `path.open("rb")` or `Path.read_text(encoding=...)`/`write_text(..., encoding="utf-8")` (`reports/generator.py:85`, `config/settings.py:138`). Note `settings.py:130` reads without an explicit encoding.
- Shared file helpers in `utils/files.py` (`stat_path`, `sha256_file`, `is_network_mount`, `iter_media_files`, `human_size`). Reuse these instead of re-implementing stat/hash/walk.
- Extension checks use `path.suffix.lower()` against `config.all_extensions`/`config.video_extensions`; for `.ts` ambiguity use `classifier.classify_path` / `is_false_positive_ts_video`, not raw suffix checks.
- Images and video frames go through OpenCV/Pillow helpers in `vision/face_engine.py` (`load_image_bgr`, `create_thumbnail`); embeddings go through `FaceEngine.normalize` and `FaceEngine.cosine_similarity`.

## Web and reports
- FastAPI app built by a factory `create_app(config)` (`web/app.py`), returning an `FastAPI`; routes are closures defined inside the factory. HTML is built by f-strings, so escape user data with `html.escape` (as `reports/generator.py` does, line ~105). All HTML is built in `web/render.py` and escapes every interpolated value (BR-004). State-changing routes add `dependencies=[Depends(guard_writes)]` from `web/app.py` (BR-009: JSON content type, local Host, same Origin) and take the id as a string validated by regex.
- Reports are written to `config.reports_dir` as `results.md` / `results.html` (`reports/generator.py`), by string building with `"\n".join(lines)`.

## Tests
- Framework: pytest, plain functions with `assert`, no classes (`tests/test_classifier.py`, `tests/test_config.py`, `tests/test_database.py`). Test functions are named `test_<behaviour>` and typed `-> None` in the newer file.
- `pyproject.toml` sets `testpaths = ["tests"]` and `pythonpath = ["."]`, so imports resolve as `from photos_finder...`. Tests import helpers as `from tests.helpers.<module> import ...`.
- Offline and deterministic: every test runs with cwd in its own `tmp_path` (autouse `_offline_isolation` in `tests/conftest.py`), a socket guard that allows localhost only, and a model guard that blocks real InsightFace. Never read the repo's `config.yaml`, `outputs/` or `reference/`; build input inline or with the generators.
- Shared fixtures (`tests/conftest.py`): `make_config_for(**overrides)` and `app_config` (AppConfig with absolute tmp paths), `make_scan_env(images=..., videos=...)` and `scanned_env` (reference, scan root and generated media; `env.scan()` runs `run_scan` through the `engine_factory` seam), `fake_engine_default` (monkeypatches `photos_finder.scanner.scan.default_engine_factory` once so the whole CLI uses the fake), `fake_face_analysis` (fakes the InsightFace boundary), `cli_env` (CliRunner that restores root logging handlers and cwd after each call).
- `FakeFaceEngine` (`tests/helpers/fake_engine.py`) decodes "faces" from solid colour patches; the colour decides the embedding ("me" matches the reference, "other" does not). Media generators live in `tests/helpers/media.py` (images, MJPG `.avi` videos, tiny/junk files); database seeding in `tests/helpers/db_seed.py`. Fixtures must stay above 256 bytes unless testing the too-small floor.
- Production seam for tests: pass `engine_factory` to `run_scan`/`prepare_identity`, or patch `scan.default_engine_factory`. Do not add test-only switches to shipped code.
- Markers (registered in `pyproject.toml`): `realmodel` (real model, only with `PF_REAL_MODEL=1`), `browser` (Playwright Chromium), `e2e` (tests under `tests/e2e/`, browser tests, CLI pipelines). Browser tests are never skipped: without Chromium they fail with the hint `uv run python -m playwright install chromium`.
- Live web UI browser tests start uvicorn on a free localhost port in a background thread (`tests/helpers/browser.py`); use explicit waits, not sleeps.
- Coverage: `uv run python -m pytest -q --cov=photos_finder --cov-fail-under=75` (CI enforces 75%).

## Imports
- Order enforced by ruff `I` (isort): stdlib, third-party, first-party, separated by blank lines. First-party is `photos_finder`. Use absolute imports.
- Optional heavy deps are imported lazily or guarded in `try/except` (`vision/face_engine.py`, `vision/hashing.py: imagehash` inside the function).
- `from typing import Any` where needed; `collections.abc.Iterator` for generators (`utils/files.py`).

## Style notes and known inconsistencies
- Ruff and mypy are clean as of setup. Wrap code to 100 columns. Long lines inside embedded HTML/CSS template strings (`web/render.py`, `reports/generator.py`) carry a `# noqa: E501` after the closing `"""`; Typer `Argument`/`Option` defaults are allowed via `extend-immutable-calls` in `pyproject.toml`. Untyped insightface results are typed `Any` (`vision/face_engine.py`).
- `from __future__ import annotations` is missing from `tests/*.py`; keep it out of tests to match.
- `Database.__enter__` returns the string annotation `"Database"` (`database/db.py`); new code can use the bare name because of the future import.
- Mixed import ordering exists in `scanner/processor.py` (`logging` before `hashlib`). Ruff `I` would flag it; fix only in lines you touch.
- No `__all__` anywhere; no `print` for logs; no `Optional`; no `async` code yet (FastAPI routes are sync `def`).

## Business rules and change docs
- Business rules live in `docs/business-rules.md` with stable IDs `BR-n`; enforce them where the table says and keep IDs unchanged.
- Architecture decisions go in `docs/decisions/` (README index there). Change request write-ups go in `docs/changes/` (index in `docs/changes/README.md`).
- Per-run artifacts are under `.factory/runs/CR-*/`.

## Things a new contributor must know
- Never change original media; the app only reads them and writes thumbnails, reports, and the SQLite DB under `output_dir` (`docs/architecture.md`).
- Incremental scans key on `(inode, size, modified_time)`; changing those fields affects re-processing (`database/db.py: needs_processing`).
- Thresholds (`similarity_threshold`, default 0.45 from `constants.py`) are user-tunable config, not hard-coded.
- The app is macOS-first (CoreML provider, `is_network_mount`, `macos-14` CI). Keep Linux-only assumptions out of new code.
