---
name: data
description: Data collectors, ETL and trading bots. NOT for one-shot fetches (use sh or py).
when_to_use: "building a scraper, ETL pipeline, real-time feed, WebSocket data source, trading bot, exchange API, paper trading"
---

# Collector/Data Collection

A trading bot — exchange API, paper trading, order sizing, the bot state
machine: read `trader.md` on top of this file.

ALWAYS Read `../software/code.md` before the first edit — it owns naming,
comments, design and the boring-code rules.

## Testing

- ALWAYS test with real API after 10 lines (mental models are always wrong)
- Each source has main() for live API testing before integration

## Architecture

- asyncio-based, multiple collectors in single loop
- Sources yield articles via async iterators
- NEVER block event loop with synchronous requests

## State Management

- state.json for recovery: resume from last_processed + 1 (WISDOM § Shell: never re-fetch what is on disk)
- Save state every 10,000 items, keep portable (JSON)
- ALWAYS make pipeline writes idempotent (UPSERT by primary key, not INSERT) — retries must not duplicate
- ALWAYS version raw payloads (store source schema_version with data); NEVER drop a field the source sends — the raw blob keeps the unknown ones, and the typed record a reader produces carries every column or position the source has, not only the ones read today; only a clearly redundant field goes
- ALWAYS validate required fields + types BEFORE insert (reject to dead-letter, never write partial rows)

## Data Source Patterns

- **RSS**: feedparser, RssFeedSource base
- **REST API**: JsonSource base, test fixtures from saved responses
- **WebSocket**: WebsocketSource base, restart_on_failure decorator
- **Blockchain/RPC**: parallel fetching (10 concurrent), gRPC when available

## Error Handling

- restart_on_failure decorator for crash recovery
- Retry with exponential backoff, NEVER trust external APIs
- Cache-first: local cache before RPC fallback (WISDOM § Shell)
- LeakyBucket for expensive APIs (ChatGPT, etc.)

## Backfill

- ALWAYS store raw data (compressed JSON/XZ) for backfill
- NEVER delete historical data
- Incremental snapshots, CLI flag (-s slot) for start point

## Storage

- **PostgreSQL**: structured, indexed on frequent queries
- **Redis**: hot data cache (MGET <2ms for 100 accounts vs 1-5s RPC)
  - Key namespace: schema:, state:, stake:
- **BigQuery**: historical analysis, time-series
- **File**: compressed blocks (XZ level 6)

## Deduplication

- URL/primary key (database insert check)
- Vector similarity for semantic dedup (Weaviate)
- NEVER trust upstream deduplication

## Configuration

- NEVER hardcode secrets (env vars)
- Google Sheets for dynamic config (live reconfiguration without restart)

## Concurrency

- ALWAYS parallelize independent tasks
- Database constraints for dedup, not in-memory or advisory locks (`sql` skill § Concurrency)
- Redis atomic ops (INCR, SET NX), DashMap for lock-free reads

## Pipeline (file-based stages)

- Data is numpy/pandas/dataclasses. ALWAYS pure functions in modules. NEVER inheritance for behavior or testability — a test patches the symbol at its use site (see the `py` skill → `testing.md`); a dependency param is for a real production dependency, NEVER a test seam.
- Pipeline = stages of typed files. Each stage owns a directory. Stage N+1 reads stage N. Path = `{batch}/{key_path}/{date}.{pqt|jl}`. Day file = unit of work.
- ALWAYS tidy at ingestion: one row/observation, one col/variable, one table/entity. NEVER re-clean downstream.
- Raw is append-only. ALWAYS rebuild downstream from raw. NEVER UPDATE/DELETE raw.
- Storage is `.jl` or `.pqt`. NEVER CSV, NEVER pickle.
- ALWAYS `df.to_parquet(fn, coerce_timestamps='us', allow_truncated_timestamps=True)`.

## Paths and resume

- ALWAYS one `paths.py` per project. All path builders live there; NEVER hardcode paths elsewhere.
- ALWAYS pair `get_filename` (write) and `parse_filename` (read) in the same module, same strftime format both ways.
- ALWAYS expose `iter_available_*` from the filesystem for resume.
- Loader = path in, DataFrame out. NEVER clean in loaders — that's ingestion.
- Filesystem is pipeline state. NEVER track pipeline progress in state.json. ALWAYS gate work on output existence; continue day-loops past per-day failures.
- `state.json` is for collector resume only (live-feed cursor), distinct from pipeline-stage resume.
- ALWAYS write an unfinished period as `<file>.part` and rename it to its final name when complete; readers open final names only.
- ALWAYS write a period without data as an empty final file, so a resume skips it instead of fetching it again.
- ALWAYS walk a backfill newest to oldest and stop after N empty periods in a row, each confirmed by a second read: that is the earliest history the vendor serves, not proof of where the market began.
- NEVER write a downloaded dataset under a recorded dataset's name or path — ALWAYS give it its own name beside the recorded one.
- ALWAYS finalize a period from a vendor history API only after a later second read returns the same rows: a read can return only what the vendor has loaded so far.
