# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.1] - 2026-12-17

### Changed

- Updated `coordinatordb-sql` (`SKILL.md`, `references/files-and-formats.md`, `references/common-mistakes.md`) for CoordinatorDB `v0.1.21`:
  - Documented HTTP `Range` support for `parquet`, `arrow_file`, `arrow_stream`, `xlsx`, and optional 4th `compression` argument in `url()`.
  - Added the built-in `xlsx` format (bringing the catalog to 22 formats) and its four settings:
    - `xlsx_sheet`
    - `xlsx_range`
    - `xlsx_header`
    - `xlsx_skip_empty_rows`
  - Documented archive container queries (`archive :: member_glob` and single-file auto-open) across `url()`, `file()`, `s3()`, and `r2()` for:
    - `.zip`
    - `.tar`
    - `.tar.gz` / `.tgz`
    - `.tar.zst` / `.tzst`
    - `.7z`
- Updated `coordinatordb-clients` (`SKILL.md`, `references/cli-http-playground.md`) and `README.md` with 19 output formats (adding `xlsx`) and 39 dynamic CLI setting flags.

## [0.1.0] - 2026-12-16

### Added

- `coordinatordb-sql` skill and reference guides covering CoordinatorDB SQL dialect rules, `MergeColumns` vs. `Memory` engines, all data types, analytical SQL, modern DML, MVCC transactions, materialized views, triggers, procedures, UDF/UDTF/UDAF, all 21 data formats, direct file/S3/R2 queries, and `system.*` tables.
- `coordinatordb-performance` skill with impact-prioritized rules and symptom routing for sorting keys, compression codecs, batch ingestion, coarse partitioning, TTL lifecycles, memory ceilings, external disk spilling, skipping indexes, projections, dictionaries, `SAMPLE BY`, `EXPLAIN`, and `system.data_parts` diagnostics.
- `coordinatordb-search` skill covering BM25 full-text search, quantized HNSW vector similarity, `QBit` bit-sliced reranking, and hybrid RRF SQL queries.
- `coordinatordb-clients` skill covering the `coordinator-db` CLI, Native TCP/TLS wire protocol (v20), loopback HTTP API, and Browser Playground.
- `coordinatordb-ops` skill covering strict `config.xml`, fail-closed `users.xml` RBAC, Native TLS, nginx HTTPS/WebSocket reverse proxy, AWS S3 and Cloudflare R2 tiered storage with local NVMe LRU caching, equal-peer Raft clustering, distributed 2PC transactions, `SYSTEM` commands, offline backups, and PITR recovery.
- Native plugin manifests for Claude Code, Cursor, Codex, and the Agent Plugins standard, plus zero-dependency CI validation (`scripts/validate_skills.py`).

[0.1.1]: https://github.com/coordinatordb/agent-skills/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/coordinatordb/agent-skills/releases/tag/v0.1.0
