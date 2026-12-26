"""SQLite schema."""

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS identities (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    reference_path TEXT NOT NULL,
    embedding BLOB NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS media (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,
    inode INTEGER,
    device INTEGER,
    size INTEGER,
    modified_time REAL,
    hash TEXT,
    phash TEXT,
    ahash TEXT,
    dhash TEXT,
    media_type TEXT NOT NULL,
    duration REAL,
    width INTEGER,
    height INTEGER,
    scan_status TEXT NOT NULL,
    error TEXT,
    scanned_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY,
    media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    identity_id INTEGER NOT NULL REFERENCES identities(id) ON DELETE CASCADE,
    face_index INTEGER NOT NULL,
    bbox TEXT NOT NULL,
    embedding BLOB NOT NULL,
    similarity REAL NOT NULL,
    timestamp REAL,
    frame_number INTEGER,
    thumbnail_path TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bookmarks (
    path TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS checkpoints (
    id INTEGER PRIMARY KEY,
    worker_id TEXT NOT NULL,
    directory TEXT,
    filename TEXT,
    timestamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS errors (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL,
    stage TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_media_rescan ON media(path, inode, size, modified_time);
CREATE INDEX IF NOT EXISTS idx_media_status ON media(scan_status);
CREATE INDEX IF NOT EXISTS idx_media_type ON media(media_type);
CREATE INDEX IF NOT EXISTS idx_media_hash ON media(hash);
CREATE INDEX IF NOT EXISTS idx_matches_similarity ON matches(similarity);
CREATE INDEX IF NOT EXISTS idx_matches_media ON matches(media_id);
CREATE INDEX IF NOT EXISTS idx_matches_thumbnail ON matches(thumbnail_path);
CREATE INDEX IF NOT EXISTS idx_checkpoints_worker ON checkpoints(worker_id);
CREATE INDEX IF NOT EXISTS idx_errors_path ON errors(path);
"""
