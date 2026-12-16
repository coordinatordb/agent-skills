# MEDIUM: `EXPLAIN`, `system.*` Diagnostics, Maintenance & Error Quick-Fixes

## 1. Reading `EXPLAIN` Plans

CoordinatorDB supports **plain `EXPLAIN <statement>` only** (`EXPLAIN QUERY PLAN` or sub-modes like `EXPLAIN PIPELINE` are rejected). You can also query a plan as a table:

```sql
EXPLAIN SELECT id, amount FROM orders WHERE trace_id = 'tr-102';
SELECT * FROM (EXPLAIN SELECT id, amount FROM orders WHERE trace_id = 'tr-102');
```

What to verify in `EXPLAIN` output:
- **Primary key & `PREWHERE` pushdown**: confirms leading `ORDER BY` columns prune granules before reading non-filter columns.
- **Partition pruning**: confirms `PARTITION BY` skipped irrelevant partitions before opening parts.
- **Skipping index pruning**: look for `Index <table>.<idx>: granules <before> -> <after>`. If `<before>` equals `<after>` on an existing table, check that `REALIZE INDEX` ran and that the `WHERE` expression matches the index expression.
- **Projection selection**: confirms the planner chose a sort or aggregate `PROJECTION`.
- **Search / Vector plans**: `Full-text index ...`, `Vector index ...`, or `Exact vector scan ...`.
- **Distributed plans**: DAG waves, `Broadcast` vs `HashPartition` shuffles.

## 2. Essential `system.*` Diagnostic Queries

All `system.*` table names are **lowercase and case-sensitive**. Always use `system.data_parts` (not `system.parts`).

```sql
-- Active slow queries, peak RAM, and spillable RAM
SELECT query_id, user_name, round(elapsed_seconds, 2) AS elapsed_s,
       memory_bytes, peak_memory_bytes, reclaimable_memory_bytes, statement_kind, query_settings
FROM system.running_queries
ORDER BY memory_bytes DESC;

-- Part fragmentation per partition (spot TOO_MANY_PARTS risk early)
SELECT table_name, partition_id, count() AS active_parts,
       sum(row_count) AS rows, sum(compressed_bytes) AS comp_bytes
FROM system.data_parts
WHERE database_name = 'default' AND is_active = 1
GROUP BY table_name, partition_id
ORDER BY active_parts DESC;

-- Detailed parts, merge depth, storage disk & TTL delete windows
SELECT partition_id, partition_value, data_part_name, row_count, mark_count,
       merge_depth, compressed_bytes, uncompressed_bytes, storage_disk,
       earliest_delete_at, latest_delete_at
FROM system.data_parts
WHERE database_name = 'default' AND table_name = 'events' AND is_active = 1
ORDER BY partition_id, data_part_name;

-- Pending / stuck mutations (REALIZE INDEX / PROJECTION / TTL / UPDATE / DELETE)
SELECT database_name, table_name, mutation_id, change_command, pending_part_count, is_complete
FROM system.table_changes
WHERE is_complete = 0;

-- Object storage local LRU block cache efficiency
SELECT disk_name, used_bytes, max_bytes, hits, misses, remote_get_requests, remote_get_bytes
FROM system.storage_cache;

-- Live error counters
SELECT error_code, error_name, occurrences, last_message
FROM system.errors
WHERE occurrences > 0
ORDER BY occurrences DESC;
```

## 3. Maintenance & Mutation Recovery Commands

```sql
-- Merge eligible parts within max_merge_bytes & max_merge_parts
OPTIMIZE TABLE events;
-- Compact one finished partition down to 1 part (preferred over full-table FINAL)
OPTIMIZE TABLE events PARTITION 202605 FINAL;

-- Pause / resume merges (requires <role><system>true</system></role> or <user><admin>true</admin></user>; forbidden inside tx)
SYSTEM STOP MERGES [default.events];
SYSTEM START MERGES [default.events];

-- Preview then cancel a stuck background mutation (ASYNC default | SYNC | TEST)
KILL MUTATION WHERE database_name = 'default' AND table_name = 'events' AND mutation_id = 'mutation_3' TEST;
KILL MUTATION WHERE database_name = 'default' AND table_name = 'events' AND mutation_id = 'mutation_3' SYNC;
```

## 4. Parquet / Arrow Export & Distributed Tuning Settings

- **Parquet / Arrow export**: `parquet_compression` (`'zstd'` default, `'gzip'`, `'none'`), `parquet_rows_per_group` (`1000000`), `parquet_bytes_per_group` (`536870912` = 512 MiB), `arrow_compression` (`'lz4_frame'` default, `'none'`, `'zstd'`).
- **Distributed queries**: `distributed_execution_mode` (`'auto'`|`'dag'`|`'coordinator'`), `distributed_join_mode` (`'auto'`|`'broadcast'`|`'shuffle'`|`'coordinator'`), `distributed_group_by_mode` (`'auto'`|`'scatter'`|`'shuffle'`|`'coordinator'`), `cluster_compression` (`'lz4'`|`'zstd'`|`'none'`), `shuffle_broadcast_threshold_bytes` (`16777216` = 16 MiB).

## 5. Performance Error Codes Quick-Fix Table

| Code | Name | Root Cause & Fix |
| ---: | --- | --- |
| `1040` | `ILLEGAL_TYPE_OF_ARGUMENT` | Disallowed key type (`JSON`, `Nullable`, `Variant`, `Dynamic`, `QBit`) in `ORDER BY`/`PRIMARY KEY` → extract/cast to a stored `REALIZED` column. |
| `1088` | `SORTING_KEY_ELEMENT_NOT_A_STORED_COLUMN` | Expression or `ALIAS` in `ORDER BY`/`PRIMARY KEY` → materialize in a `REALIZED` column first. |
| `1090` | `PRIMARY_KEY_NOT_PREFIX_OF_SORTING_KEY` | Make `PRIMARY KEY` a leading prefix of `ORDER BY`. |
| `1091` | `TOO_MANY_PARTS` | Hit `part_limit` (`3000`) → run `SYSTEM START MERGES;`, `OPTIMIZE TABLE t;`, batch 10k–1M rows, coarsen `PARTITION BY`. |
| `1093` | `READONLY_SETTING` | Tried to change `index_step` after `CREATE TABLE` → recreate table to change granule size. |
| `1095` | `MERGES_STOPPED` | Merges were paused → run `SYSTEM START MERGES;`. |
| `1126` | `TOO_MANY_PARTITIONS` | Single `INSERT` touched > `max_partitions_per_insert_block` (`100`) → batch by partition, coarsen to `to_yyyymm(ts)`, or raise table setting. |
| `6001` | `QUERY_MEMORY_LIMIT_EXCEEDED` | Hit `max_query_memory` → enable `max_sort_memory` / `max_group_by_memory`, add `LIMIT`, lower `max_workers`. |
| `6002` | `SERVER_MEMORY_LIMIT_EXCEEDED` | Hit `<max_server_memory>` → enable disk spill, set `uncompressed_cache_size = 0`, cap `<max_running_queries>`. |
| `6003` | `TOO_MANY_QUERIES` | Hit `<max_running_queries>` → queue client requests or scale read replicas. |
| `6005` | `TIMEOUT_EXCEEDED` | Hit `max_query_time` / `<max_query_time_sec>` → inspect `EXPLAIN` and add key/index pruning. |
