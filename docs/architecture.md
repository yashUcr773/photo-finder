# Architecture

```text
Typer CLI
  ├── config loader
  ├── scanner
  │   ├── streaming filesystem traversal
  │   ├── network mount skip
  │   ├── symlink cycle detection
  │   └── media processor
  │       ├── image loader: Pillow / pillow-heif / rawpy
  │       ├── video loader: OpenCV
  │       └── InsightFace face engine
  ├── SQLite repository
  ├── report generator
  └── FastAPI web UI (paged viewer, bookmark API)
```

The scanner checks `(inode, size, modified_time)` for incremental processing. Failed files are retried on later scans and recorded in `errors`.

Only matches store face embeddings and thumbnails. Original media is never changed.
