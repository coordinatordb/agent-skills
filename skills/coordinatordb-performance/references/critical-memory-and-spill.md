# CRITICAL: Memory Limits, External Disk Spilling, Caches & Concurrency

## 1. Two Nested Tracked-Memory Ceilings

1. **Server ceiling (`<limits><max_server_memory>` in `config.xml`, default `0` = unlimited)**: caps total tracked RAM across all queries, caches, and background merges. Exceeding raises `SERVER_MEMORY_LIMIT_EXCEEDED` (`6002`). **Set to 70%–80% of physical RAM** (e.g., `24G` on a 32 GiB host) to leave headroom for the OS page cache and untracked RSS.
2. **Per-query ceiling (`max_query_memory` via `SET` / `SETTINGS`, default `0` = unlimited)**: caps one query's tracked RAM. Exceeding raises `QUERY_MEMORY_LIMIT_EXCEEDED` (`6001`).

## 2. External Disk Spilling (`ORDER BY` & `GROUP BY`)

Spilling is **disabled by default** (`0` = in-memory only). Enable both thresholds in production so large sorts and high-cardinality aggregations spill gracefully instead of throwing `6001`/`6002`:

- **`max_sort_memory`** (`<limits><max_sort_memory>`, `SET`, or `SETTINGS`): byte threshold at which `ORDER BY` spills sorted runs to `$TMPDIR/coordinatordb-tmp-<hash>/`.
- **`max_group_by_memory`** (`<limits><max_group_by_memory>`, `SET`, or `SETTINGS`): byte threshold at which `GROUP BY` spills hash partitions to `$TMPDIR/coordinatordb-tmp-<hash>/`.
- **Interaction rule**: when both a spill threshold and `max_query_memory` are set, each spilling operator caps its in-RAM buffer at **`min(threshold, max_query_memory / 2)`**.
- **Temp storage**: point `TMPDIR` to fast local NVMe/SSD (`export TMPDIR=/mnt/nvme/tmp`). Spill files are deleted automatically on completion, error, or cancellation.
- **Top-N optimization**: `ORDER BY ... LIMIT N` uses a bounded top-N heap rather than sorting the full input. Always add `LIMIT N` when only top results are needed.

## 3. Caches & Concurrency Controls

| Setting | Scope | Default | Guidance |
| --- | --- | --- | --- |
| `<cache><part_cache_size>` | `config.xml` | `64M` | Two LRU partitions per database (metadata + search indexes), so total usage can reach `2 * part_cache_size` per DB. Raise to `256M`–`1G` for many tables/parts. |
| `<cache><uncompressed_cache_size>` | `config.xml` | `0` (off) | **Keep `0` for analytical scans.** Enable (`512M`–`4G`) only for high-QPS repeated point lookups. |
| `<limits><max_running_queries>` | `config.xml` | `0` (unlimited) | Cap concurrent queries in production (excess fails fast with `TOO_MANY_QUERIES` `6003`). |
| `<limits><max_clients>` | `config.xml` | `4096` | Excess connections fail with `TOO_MANY_CONNECTIONS` (`6004`). |
| `<limits><max_query_time_sec>` / `max_query_time` | `config.xml` / SQL | `0` (unlimited) | Query wall-clock timeout (`TIMEOUT_EXCEEDED` `6005`). |
| `max_workers` | SQL / CLI | `0` (all cores) | Lower (e.g., `4`) on memory-heavy `GROUP BY` queries to reduce per-worker hash buffers. |
| `merge_min_rows_per_task` | SQL / CLI | `16384` | Minimum rows per parallel scan worker task (2 granules). |
| `<limits><io_threads>` | `config.xml` | `0` (`min(cpus,8).max(2)`) | Shared Tokio async I/O threads for TCP/HTTP/cluster. |
| `<limits><query_workers>` | `config.xml` | `0` (`(cpus*2).clamp(8,128)`) | Shared SQL worker pool size. |

## Production `config.xml` & Query Override Example

```xml
<coordinator>
  <limits>
    <max_server_memory>24G</max_server_memory>
    <max_running_queries>32</max_running_queries>
    <max_query_time_sec>120</max_query_time_sec>
    <max_sort_memory>1G</max_sort_memory>
    <max_group_by_memory>1G</max_group_by_memory>
  </limits>

  <cache>
    <part_cache_size>256M</part_cache_size>
    <uncompressed_cache_size>0</uncompressed_cache_size>
  </cache>
</coordinator>
```

```sql
-- Per-query budget + disk spilling + controlled parallelism
SELECT user_id, count() AS events, sum(amount) AS total
FROM events
GROUP BY user_id
ORDER BY total DESC
LIMIT 100
SETTINGS max_query_memory = 2147483648,
         max_group_by_memory = 536870912,
         max_sort_memory = 536870912,
         max_workers = 4;
```

## Diagnosing Memory Pressure Live

```sql
-- reclaimable_memory_bytes = 0 on a large GROUP BY / ORDER BY means spilling is disabled!
SELECT query_id, user_name, round(elapsed_seconds, 2) AS elapsed_s,
       memory_bytes, peak_memory_bytes, reclaimable_memory_bytes,
       statement_kind, query_settings
FROM system.running_queries
ORDER BY memory_bytes DESC;
```
