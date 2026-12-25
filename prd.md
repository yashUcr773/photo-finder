# Prompt: Generate a Production-Grade Offline Face Search Engine

You are a Principal Software Engineer with expertise in Computer Vision, Python, Distributed Systems, High Performance Computing, macOS development, and scalable software architecture.

Your task is to generate a **complete production-ready Python application** that scans local storage and finds every image and video containing a specific person.

The final output should be a **fully working project**, not pseudocode, not partial implementations, and not simplified examples.

The implementation must be suitable for scanning **1,000,000+ media files** on a single machine while remaining memory efficient, fault tolerant, resumable, and completely offline after the model is downloaded once.

---

# Primary Goal

Build an offline face search engine.

Input:

* One folder containing 10–50 reference photos of me.
* One or more folders/drives to scan.

Output:

A searchable database and reports containing every image/video where I appear.

No cloud services.

No APIs.

Everything runs locally.

---

# Functional Requirements

The application must:

* Scan multiple drives recursively.
* Scan network-mounted drives.
* Scan symbolic links safely.
* Detect duplicate folders.
* Handle permission failures.
* Resume after interruption.
* Continue after crashes.
* Skip already processed files.
* Process only changed files on future scans.
* Generate Markdown reports.
* Generate HTML reports.
* Store results inside SQLite.
* Support incremental rescans.

---

# Supported Image Formats

* jpg
* jpeg
* png
* bmp
* gif
* webp
* heic
* heif
* tiff
* tif

RAW formats:

* CR2
* CR3
* NEF
* ARW
* ORF
* RAF
* RW2
* DNG

---

# Supported Video Formats

* mp4
* mov
* m4v
* mkv
* avi
* webm
* mpg
* mpeg
* ts
* mts
* m2ts

---

# Face Detection

Use InsightFace.

Model:

buffalo_l

Do NOT use cloud APIs.

Do NOT use OpenAI Vision.

Everything must run offline.

Support GPU if available.

Fallback to CPU automatically.

Support:

* CUDA
* Apple Silicon
* CPU

---

# Face Recognition

Generate embeddings for every face.

Store embeddings.

Normalize embeddings.

Use cosine similarity.

Threshold configurable.

Allow multiple reference images.

Average multiple embeddings into a single identity.

Support multiple identities in the future.

---

# Video Processing

Never decode the entire video.

Sample intelligently.

Example:

Videos under 1 minute

sample every 1 second

Videos under 10 minutes

sample every 2 seconds

Videos under 60 minutes

sample every 5 seconds

Videos longer than 60 minutes

sample every 10 seconds

If a face match is found

perform a refinement scan around the timestamp

to determine the exact appearance interval.

Output:

video path

timestamp

similarity

frame number

duration

---

# Scalability

Must support

1 million+

media files.

Requirements:

* multiprocessing
* work stealing
* producer consumer architecture
* bounded queues
* no memory leaks
* streaming processing
* never load all filenames into RAM
* iterator-based filesystem traversal
* efficient batching

---

# Database

Use SQLite.

Schema should include:

Media

* id
* path
* inode
* device
* file size
* modified time
* hash
* media type
* duration
* width
* height
* scan status

Faces

* media id
* face id
* bbox
* embedding
* similarity

Checkpoint

* worker id
* directory
* filename
* timestamp

Reports

Statistics

Errors

Configuration

Indexes

Design indexes for

* rescans
* searches
* reports

---

# Incremental Scan

Do NOT process unchanged files.

Determine changes using

* inode
* size
* modification time

Only hash files when required.

Support

--full-scan

--incremental

---

# Duplicate Detection

Detect duplicate media.

Support

SHA256

Perceptual hash

Average hash

Difference hash

Allow duplicate reporting.

---

# Checkpointing

Checkpoint every

N files

and

every N seconds.

Recover automatically.

Never restart from zero after interruption.

---

# Performance

Use

multiprocessing

shared queues

batch inference

memory pools

numpy optimization

lazy loading

zero-copy where possible

Avoid

global locks

blocking IO

loading all embeddings into RAM

---

# Reports

Generate

results.md

Include

Similarity

Media Type

Path

Clickable file:// link

Timestamp for videos

Modified Date

File Size

Thumbnail (optional)

Statistics

Summary

Directory-wise breakdown

Top folders

Errors

Skipped files

---

# HTML Report

Generate a beautiful HTML report.

Include

thumbnail grid

video preview

sorting

filtering

search

statistics

responsive layout

dark mode

---

# Logging

Use Python logging.

Create

logs/

daily logs

rotation

worker logs

performance logs

error logs

---

# Configuration

Use YAML.

Allow configuring

scan paths

ignore paths

extensions

similarity threshold

worker count

batch size

video sampling

checkpoint interval

database path

output folder

thumbnail size

---

# CLI

Implement using Typer.

Commands

scan

resume

report

reindex

stats

verify

clean

find

duplicates

benchmark

---

# Architecture

Organize code into modules.

Example

project/

config/

database/

models/

scanner/

workers/

vision/

reports/

cli/

tests/

utils/

docs/

Do NOT put everything in one file.

---

# Quality

Use

Python 3.12+

Type hints

Pydantic

Dataclasses

Context managers

Dependency injection where appropriate

Thread-safe code

Well documented

Google style docstrings

Unit tests

Integration tests

Benchmark suite

Linting

Formatting

Static typing

---

# README

Generate a professional README containing

installation

configuration

usage

examples

performance tuning

FAQ

architecture diagrams

database schema

benchmark results

screenshots placeholders

---

# Docker

Provide

Dockerfile

docker-compose.yml

CPU version

GPU version

---

# CI

GitHub Actions

Run

lint

tests

type checking

---

# Deliverables

Generate every source file.

Do NOT omit any implementation.

Do NOT write placeholders.

Do NOT write "implementation omitted."

Do NOT summarize code.

Generate complete runnable code.

If the response becomes too large, continue automatically in subsequent responses without repeating previous files.

Maintain file-by-file continuity until the entire repository is complete.

Each file must begin with:

```
File: path/to/file.py
```

and end before starting the next file.

Continue generating until every file in the repository has been produced.
