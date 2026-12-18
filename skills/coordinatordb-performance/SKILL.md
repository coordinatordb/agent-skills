---
name: coordinatordb-performance
description: Design high-speed CoordinatorDB tables and optimize slow queries, memory usage, disk spilling, indexing, partitioning, codecs, TTL, and bulk ingestion. Use when choosing ORDER BY / PRIMARY KEY / PARTITION BY, adding skipping indexes or projections, tuning max_query_memory / max_server_memory / max_sort_memory / max_group_by_memory, reading EXPLAIN output, or troubleshooting OOM (6001/6002), TOO_MANY_PARTS (1091), TOO_MANY_PARTITIONS (1126), or slow scans.
license: Elastic-2.0
metadata:
  author: coordinatordb
  version: "0.1.0"
---

# CoordinatorDB Performance & Schema Optimization

CoordinatorDB is engineered for trillions of rows with strict RAM budgets. Most slowdowns and out-of-memory failures come from a small set of schema, ingestion, or memory-configuration decisions. Check the highest-impact categories first.

## Rules by Impact Priority

| Priority | Category | Impact | Reference |
| :---: | --- | --- | --- |
| 1 | Sorting keys (`ORDER BY` / `PRIMARY KEY`), column pruning, types, `CODEC` | **CRITICAL** | [references/critical-sorting-key.md](references/critical-sorting-key.md) |
| 2 | Batch ingestion, `PARTITION BY`, `OPTIMIZE`, `TTL`, `MergeColumns` settings | **CRITICAL** | [references/critical-inserts-and-partitioning.md](references/critical-inserts-and-partitioning.md) |
| 3 | Memory ceilings, external disk spilling, caches, concurrency | **CRITICAL** | [references/critical-memory-and-spill.md](references/critical-memory-and-spill.md) |
| 4 | Data skipping indexes, projections, in-memory dictionaries, `SAMPLE BY` | **HIGH** | [references/high-indexes-projections.md](references/high-indexes-projections.md) |
| 5 | `EXPLAIN`, `system.*` diagnostics, mutations, error quick-fixes | **MEDIUM** | [references/medium-explain-and-diagnostics.md](references/medium-explain-and-diagnostics.md) |

## Symptom-to-Fix Router

Match the observed symptom and read the linked reference before changing SQL or config:

| Symptom / Error | Read First |
| --- | --- |
| `QUERY_MEMORY_LIMIT_EXCEEDED` (`6001`) or `SERVER_MEMORY_LIMIT_EXCEEDED` (`6002`) | [references/critical-memory-and-spill.md](references/critical-memory-and-spill.md) |
| `TOO_MANY_PARTS` (`1091`) or tiny parts piling up | [references/critical-inserts-and-partitioning.md](references/critical-inserts-and-partitioning.md) |
| `TOO_MANY_PARTITIONS` (`1126`) during `INSERT` | [references/critical-inserts-and-partitioning.md](references/critical-inserts-and-partitioning.md) |
| `SORTING_KEY_ELEMENT_NOT_A_STORED_COLUMN` (`1088`) | [references/critical-sorting-key.md](references/critical-sorting-key.md) |
| Slow filter on a non-key column or repeated `GROUP BY` dashboard | [references/high-indexes-projections.md](references/high-indexes-projections.md) |
| New index or projection does not prune old data | [references/high-indexes-projections.md](references/high-indexes-projections.md) (run `REALIZE INDEX` / `REALIZE PROJECTION`) |
| Unsure whether pruning, indexes, or projections actually fire | [references/medium-explain-and-diagnostics.md](references/medium-explain-and-diagnostics.md) |

## Top 5 Non-Negotiable Rules

1. **Order `ORDER BY` from equality filters (low → high cardinality) to range/time last.** Keep `PRIMARY KEY` as a shorter leading prefix of `ORDER BY`. Put derived expressions into `REALIZED` columns.
2. **Never loop single-row `INSERT`s into `MergeColumns`.** Batch 10,000–1,000,000 rows per insert using `parquet`, `arrow_stream`, or `binary_column_blocks`.
3. **Keep `PARTITION BY` coarse (months, not days or user IDs).** Drop old data with `CHANGE TABLE t DROP PARTITION ...`, not row-by-row `DELETE`.
4. **Cap RAM and enable disk spill in production.** Set `<limits><max_server_memory>` to 70%–80% of physical RAM, set `max_sort_memory` and `max_group_by_memory` (> 0), and leave `<cache><uncompressed_cache_size>0</uncompressed_cache_size>` for analytical scans.
5. **Always `REALIZE` new indexes/projections and verify with `EXPLAIN`.** Only plain `EXPLAIN <stmt>` exists; new indexes only cover new inserts until `CHANGE TABLE t REALIZE INDEX <name> SETTINGS wait_for_mutations = 2`.

## Settings Precedence (Lowest → Highest)

`built-in defaults` → `config.xml` (`<limits>`) → CLI flags (`--max_workers 4`) → session `SET` → per-statement `SETTINGS`. All setting names are case-sensitive (`snake_case`).
