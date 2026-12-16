# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-16

### Added

- `coordinatordb-sql` skill and reference guides covering CoordinatorDB SQL dialect rules, `MergeColumns` vs. `Memory` engines, all data types, analytical SQL, modern DML, MVCC transactions, materialized views, triggers, procedures, UDF/UDTF/UDAF, all 21 data formats, direct file/S3/R2 queries, and `system.*` tables.
- `coordinatordb-performance` skill with impact-prioritized rules and symptom routing for sorting keys, compression codecs, batch ingestion, coarse partitioning, TTL lifecycles, memory ceilings, external disk spilling, skipping indexes, projections, dictionaries, `SAMPLE BY`, `EXPLAIN`, and `system.data_parts` diagnostics.
- `coordinatordb-search` skill covering BM25 full-text search, quantized HNSW vector similarity, `QBit` bit-sliced reranking, and hybrid RRF SQL queries.
- `coordinatordb-clients` skill covering the `coordinator-db` CLI, Native TCP/TLS wire protocol (v20), loopback HTTP API, Browser Playground, and embedded Rust `coordinator` crate.
- `coordinatordb-ops` skill covering strict `config.xml`, fail-closed `users.xml` RBAC, Native TLS, nginx HTTPS/WebSocket reverse proxy, AWS S3 and Cloudflare R2 tiered storage with local NVMe LRU caching, equal-peer Raft clustering, distributed 2PC transactions, `SYSTEM` commands, offline backups, and PITR recovery.
- Native plugin manifests for Claude Code, Cursor, Codex, and the Agent Plugins standard, plus zero-dependency CI validation (`scripts/validate_skills.py`).

[Unreleased]: https://github.com/coordinatordb/agent-skills/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/coordinatordb/agent-skills/releases/tag/v0.1.0
