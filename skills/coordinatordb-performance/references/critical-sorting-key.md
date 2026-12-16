# CRITICAL: Sorting Keys, Column Pruning, Compact Types & Codecs

## 1. `MergeColumns` Granules, `ORDER BY`, and `PRIMARY KEY`

`MergeColumns` stores each column separately inside sorted immutable disk parts divided into **granules** of `index_step = 8192` rows (range `1`–`1048576`, fixed at `CREATE TABLE`; modifying later raises `READONLY_SETTING` `1093`). The sparse primary index keeps one mark per granule.

- **Key ordering rule**:
  1. Frequent equality filters (`=`, `IN`) first, ordered from **lower to higher cardinality** (e.g., `tenant_id`, then `service`).
  2. Range / time columns (`ts >= ... AND ts < ...`) **last**, so equality predicates narrow the granule range before range scanning.
  3. Make `PRIMARY KEY` a shorter leading prefix of `ORDER BY` to keep the in-memory mark index small while trailing `ORDER BY` columns still sort rows inside each granule for better compression. Violating prefix order fails with `PRIMARY_KEY_NOT_PREFIX_OF_SORTING_KEY` (`1090`).
- **Stored columns only**: `ORDER BY` and `PRIMARY KEY` reject expressions, constants, and `ALIAS` columns (`SORTING_KEY_ELEMENT_NOT_A_STORED_COLUMN` `1088`), and reject disallowed key types such as raw `JSON`, `Nullable`, `Variant`, `Dynamic`, and `QBit` (`ILLEGAL_TYPE_OF_ARGUMENT` `1040`). Materialize derived or extracted values in a `REALIZED` column first.
- **Wide-row tables**: When rows contain large text, `JSON`, or arrays, set `max_granule_bytes = 10485760` (10 MiB; default `0` uses `index_step` only) so point lookups decompress smaller granules.
- **Table `ORDER BY` != `SELECT` output order**: Multi-part parallel scans return blocks in arbitrary order. Always include explicit `ORDER BY` (plus a deterministic tie-breaker for pagination) in `SELECT`.

### Wrong vs. Right

```sql
-- WRONG: expression in ORDER BY -> fails with SORTING_KEY_ELEMENT_NOT_A_STORED_COLUMN (1088)
CREATE TABLE events_bad (ts DateTime, tenant_id UInt32) ORDER BY (tenant_id, to_date(ts));

-- WRONG: unique ID first forces full scan for tenant + time queries
CREATE TABLE events_slow (id UInt64, tenant_id UInt32, ts DateTime) ORDER BY id;

-- RIGHT: equality filters (low -> high cardinality) first, REALIZED column, shorter PRIMARY KEY, time last
CREATE TABLE api_requests (
    tenant_id UInt32,
    service LowCardinality(String),
    ts DateTime64(3) CODEC(DoubleDelta, LZ4),
    day Date REALIZED to_date(ts),
    status_code UInt16 CODEC(T64, ZSTD(3)),
    latency_ms Float32 CODEC(Gorilla, ZSTD(3)),
    request_id FixedString(36) CODEC(NONE),
    path String
)
ENGINE = MergeColumns
PRIMARY KEY (tenant_id, service, day)
ORDER BY (tenant_id, service, day, ts);
```

## 2. Column Pruning (`SELECT *`) & Compact Data Types

`MergeColumns` reads only column files referenced by the query and automatically applies **`PREWHERE`** (evaluating selective filter columns before reading payload columns for matching granules). Always list only the columns needed instead of `SELECT *`.

- Pick the narrowest integer (`UInt8`/`UInt16`/`UInt32` over `UInt64`/`Int64`) and `Date` over `DateTime` when time-of-day is unused.
- Avoid `Nullable(T)` unless `NULL` is genuinely needed (saves a 1-byte null mask per row).
- Use `LowCardinality(String)` (valid only on `String`, `FixedString(N)`, `UUID`, and their `Nullable` wrappers — numeric/date types fail with `1050`) for repeated strings with < ~10,000 distinct values. Skip it on random UUIDs or unique URLs.
- Use `Enum8` / `Enum16` for fixed closed value sets (1–2 bytes per row; rejects unknown values with `1044`).
- Store native `UUID` (16 B), `IPv4` (4 B), `IPv6` (16 B), and `Decimal(P, S)` rather than `String`.
- For `JSON` columns, pin hot fields with typed path hints, drop noisy subtrees via `SKIP path` / `SKIP REGEXP '^tmp_'`, cap `max_dynamic_paths` / `max_dynamic_types`, and promote filtered paths to `REALIZED` columns.

## 3. Column Compression Codecs (`CODEC(...)`)

Default compression is fast `LZ4`. `CODEC(...)` applies **only to fixed-width `MergeColumns` columns** (and their `Nullable` wrappers). Variable-width `String` columns do **not** accept `CODEC(...)` — use `LowCardinality(String)` or table-level `TTL ... RECOMPRESS CODEC(ZSTD(6))`.

| Column Pattern | Recommended `CODEC(...)` | Notes |
| --- | --- | --- |
| Regular timestamps (`DateTime`, `DateTime64`) | `CODEC(DoubleDelta, LZ4)` | Encodes second-order time deltas cleanly. |
| Monotonic IDs / counters (`UInt64`, `Int64`) | `CODEC(Delta, ZSTD(1))` | First-order diffs (1, 2, 4, 8, 16-byte types). |
| Narrow integers (`UInt16` HTTP status, percentages) | `CODEC(T64, ZSTD(3))` | Bit-packs unused upper bits. |
| Smooth floats (`Float32`, `Float64` metrics) | `CODEC(Gorilla, ZSTD(3))` | XOR float encoding for smooth series. |
| Random UUIDs / hashes (`FixedString(36)`) | `CODEC(NONE)` | Avoids wasting CPU on incompressible data. |

Supported compressors: `LZ4` (default), `ZSTD` / `ZSTD(level)` (`-5`..`22`, default `3`), `NONE`.

Measure actual compression ratios per column:
```sql
SELECT column_name, data_type, used_in_sort_key, used_in_primary_key,
       uncompressed_bytes, compressed_bytes,
       round(uncompressed_bytes / greatest(compressed_bytes, 1), 2) AS ratio
FROM system.column_catalog
WHERE database_name = 'default' AND table_name = 'api_requests'
ORDER BY compressed_bytes DESC;
```
