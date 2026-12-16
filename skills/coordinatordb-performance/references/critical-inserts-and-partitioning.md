# CRITICAL: Batch Ingestion, Partitioning, TTL & `MergeColumns` Settings

## 1. Batch Inserts & Preventing `TOO_MANY_PARTS` (`1091`)

Every `INSERT` into `MergeColumns` writes at least one level-0 immutable part (`<partition_id>_<min>_<max>_<level>[_<mutation>]`). Small frequent inserts outpace background merges (`<background><threads>` default `16`, `<tasks_per_thread>` default `2`) and fail with `TOO_MANY_PARTS` (`1091`) at `part_limit` (default `3000` active parts per partition).

- **Batch 10,000–1,000,000 rows per `INSERT`.** Large streams split automatically at `max_insert_batch_rows` (default `1,048,449`).
- **Pre-sort batches roughly by `ORDER BY`** when practical to minimize merge work.
- **Prefer binary/columnar formats**: `parquet`, `arrow_stream`, `arrow_file`, `binary_column_blocks` over `csv`/`tsv`/`json_lines`.
- **Large local Parquet files**: place uncompressed files under `<data_dir>/user_files/` and run `INSERT INTO t SELECT * FROM file('data.parquet')` so CoordinatorDB seeks directly to the footer instead of spooling via stdin/HTTP (which caps at `max_input_temp_file_bytes`, default `1 GiB`).
- **Massive backfills**: load raw data first, then add skipping indexes/projections and run `CHANGE TABLE t REALIZE INDEX/PROJECTION ... SETTINGS wait_for_mutations = 2`.
- **Avoid frequent row-level `UPDATE`/`DELETE`** on `MergeColumns`; prefer `CHANGE TABLE t LIGHTWEIGHT UPDATE ... WHERE ...` (sparse patch), batch mutations, `TTL`, or `DROP PARTITION`.
- **Incremental vs. Refreshable MVs**: incremental MVs execute synchronously inside the `INSERT` transaction. Use refreshable MVs (`REFRESH EVERY ...` / `REFRESH MATERIALIZED VIEW CONCURRENTLY`) to decouple heavy rollups from write latency.

## 2. Coarse Partitioning (`PARTITION BY`) & Instant Lifecycle

Parts from different partitions **never merge together**. Planning prunes entire partitions on `WHERE` predicates (`=`, `!=`/`<>` on non-composite keys, `<`, `<=`, `>`, `>=`, `BETWEEN`, `IN`, `OR`; `IS [NOT] NULL` prunes when applied directly to the exact `PARTITION BY` key expression).

- Keep active partitions to dozens–a few hundred: prefer **months** (`to_yyyymm(ts)`) over days (`to_yyyymmdd(ts)`). Never partition by high-cardinality IDs (`user_id`, raw timestamps).
- Default guardrail: `max_partitions_per_insert_block = 100` (`0` = unlimited). Crossing it in a single `INSERT` raises `TOO_MANY_PARTITIONS` (`1126`).
- Partition DDL, `OPTIMIZE TABLE`, `SYSTEM`, `KILL MUTATION`, `REALIZE INDEX|PROJECTION|TTL`, and `CLEAR INDEX` **cannot run inside `BEGIN ... COMMIT`** (`INVALID_TRANSACTION_STATE` `1014`).

```sql
-- WRONG: row-by-row DELETE for old data; high-cardinality PARTITION BY
DELETE FROM events WHERE ts < '2026-02-01 00:00:00';
CREATE TABLE bad_events (user_id UInt64, ts DateTime) PARTITION BY user_id ORDER BY ts;

-- RIGHT: monthly partition + instant metadata drop
CREATE TABLE events (
    ts DateTime,
    region LowCardinality(String),
    user_id UInt64,
    amount Float64
)
ENGINE = MergeColumns
PARTITION BY to_yyyymm(ts)
ORDER BY (region, user_id, ts);

CHANGE TABLE events DROP PARTITION 202601;
CHANGE TABLE events DETACH PARTITION 202602;          -- reversible move to detached/
CHANGE TABLE events ATTACH PARTITION 202602;
CHANGE TABLE events ATTACH PART '202602_5_8_1';
CHANGE TABLE events MOVE PARTITION 202601 TO DISK 'r2_cold';
CHANGE TABLE events MOVE PARTITION 202601 TO VOLUME 'cold_r2';

-- Compact one finished partition rather than full-table FINAL on huge tables:
OPTIMIZE TABLE events PARTITION 202603 FINAL;

-- Backfill guardrail adjustment if batching by partition is impractical:
CHANGE TABLE events MODIFY SETTING max_partitions_per_insert_block = 300;
```

## 3. TTL Expiration, Rollups, Recompression & Tiered Storage

TTL runs lazily during background merges, throttled by `merge_ttl_delay` (default `14400` s = 4 h) and `merge_recompress_delay` (default `14400` s). Force immediate application with `CHANGE TABLE t REALIZE TTL SETTINGS wait_for_mutations = 2;`.

```sql
-- Multi-stage logs: column TTL + conditional delete + move to R2 + recompress + expire
CREATE TABLE app_logs (
    ts DateTime CODEC(DoubleDelta, LZ4),
    service LowCardinality(String),
    level LowCardinality(String),
    message String,
    debug_payload String TTL ts + INTERVAL 7 DAY
)
ENGINE = MergeColumns
PARTITION BY to_yyyymm(ts)
ORDER BY (service, level, ts)
TTL
    ts + INTERVAL 14 DAY DELETE WHERE level = 'debug',
    ts + INTERVAL 30 DAY TO DISK 'r2_cold',
    ts + INTERVAL 60 DAY RECOMPRESS CODEC(ZSTD(6)),
    ts + INTERVAL 180 DAY DELETE
SETTINGS storage_policy = 'tiered_r2';

-- Rollup TTL (GROUP BY keys MUST be a leading prefix of PRIMARY KEY — not trailing ORDER BY columns outside PRIMARY KEY)
CREATE TABLE host_metrics (
    host LowCardinality(String),
    day Date,
    ts DateTime,
    cpu_avg Float64,
    cpu_max Float64,
    samples UInt64
)
ENGINE = MergeColumns
PARTITION BY to_yyyymm(day)
ORDER BY (host, day, ts)
TTL
    ts + INTERVAL 30 DAY
        GROUP BY host, day
        SET cpu_avg = avg(cpu_avg), cpu_max = max(cpu_max), samples = sum(samples),
    ts + INTERVAL 365 DAY DELETE;
```

## 4. Key `MergeColumns` Table Settings

Set in `CREATE TABLE ... SETTINGS` or `CHANGE TABLE t MODIFY SETTING ...` (put `MODIFY SETTING` last when chaining; `index_step` is readonly after creation):

| Setting | Default | Purpose |
| --- | --- | --- |
| `index_step` | `8192` | Rows per granule (`1`–`1048576`, readonly after creation). |
| `max_granule_bytes` | `0` | Uncompressed byte cap per granule (`0` = disabled; set e.g. `10485760` for wide rows). |
| `max_insert_batch_rows` | `1048449` | Max rows buffered per new part. |
| `part_limit` | `3000` | Active parts per partition before `TOO_MANY_PARTS` (`1091`). |
| `max_partitions_per_insert_block` | `100` | Max partitions per insert block (`0` = unlimited; else `1126`). |
| `max_merge_parts` / `max_merge_bytes` | `100` / `150 GiB` | Background merge fan-in and size caps. |
| `max_merge_bytes_when_busy` / `merge_min_free_slots` | `1 MiB` / `8` | Shrinks merge size when background pool is busy. |
| `min_compression_block_size` / `max_compression_block_size` | `256 KiB` / `1 MiB` | Compression block sizing. |
| `sync_on_insert` / `sync_on_rename` | `0` / `0` | Enable (`1`) for strict per-part `fsync`. |
| `old_parts_retention` | `480` s | Seconds before inactive replaced parts are removed. |
| `merge_ttl_delay` / `merge_recompress_delay` | `14400` s | Minimum interval between background TTL / recompress passes. |
| `storage_policy` | `'default'` | Named policy from `config.xml` `<storage><policies>`. |
