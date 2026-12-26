# ADR-006: Near-duplicate photo search by tiled all-pairs numpy comparison

- **Status:** accepted
- **Date:** 2026-12-26
- **Change request:** CR-002

## Context

BR-005 groups photos whose phash and dhash are both within `viewer.copy_max_distance` bits. The spec asked for a sub-quadratic candidate search. The first two implementations used a chunk multi-index. Critics measured it at up to 50 s for 10,000 photos at distance 16, and 49-117 s on hashes that share high bits. A signed hex hash also crashed grouping, which made every viewer page return 500.

## Decision

Drop the chunk index. `_close_pairs` in `web/grouping.py` compares every distinct hash with every other one, using numpy XOR and popcount in 256 x 2048 tiles. Temporary arrays stay at a few MB at any library size. Only 1-16 plain hex digits count as a hash (`_parse_hash`); anything else is treated as missing. On numpy below 2.0 a hand-written popcount is used.

The user accepted the quadratic search as a deviation from the spec when the second build run escalated.

## Alternatives considered

- **Chunk (pigeonhole) multi-index:** sub-quadratic in theory, but slow at higher limits and on hashes with shared bits, and it was the source of most review findings.
- **BK-tree or prefix buckets (the spec's suggestion):** not built. The all-pairs cost was small enough at the target size.

## Consequences

- Run time does not depend on the hash values or the limit: 0.15 s at 10,000 photos, 1.1 s at 30,000.
- It grows with the square of the number of distinct hashes. If libraries well beyond about 30,000 matched photos are expected, this needs revisiting.
- numpy is now imported at runtime by `grouping.py`. It was already a declared dependency.
- `_close_pairs` stores every close pair before joining them, so a large cluster of mutually close hashes costs memory in proportion to the square of the cluster size (open minor finding).
