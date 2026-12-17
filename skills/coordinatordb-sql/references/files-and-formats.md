# Formats, Direct File/Object Queries & `system.*` Tables

## All 22 Built-In Data Formats

Compression auto-detection: `.gz`/`.gzip` (`gzip`), `.zst`/`.zstd` (`zstd`), `'auto'` (default), `'none'`. Archive containers (`.zip`, `.tar`, `.tar.gz`/`.tgz`, `.tar.zst`/`.tzst`, `.7z`) work across `url()`, `file()`, `s3()`, and `r2()` via `archive :: member_glob` syntax (or omit `::` for single-file archives). Schema inference previews up to 8 MiB / 10,000 rows.

| Format Name | In | Out | Extensions / Notes |
| --- | :---: | :---: | --- |
| `csv` / `csv_with_column_names` / `csv_with_column_names_and_types` | Yes | Yes | `.csv` |
| `tsv` / `tsv_with_column_names` / `tsv_with_column_names_and_types` | Yes | Yes | `.tsv`, `.tab` (`tsv` is default batch/HTTP output) |
| `json_lines` | Yes | Yes | `.json`, `.jsonl`, `.ndjson` |
| `parquet` | Yes | Yes | `.parquet` (Range-read & projection pushdown on `file()`/`url()`/`s3()`/`r2()`) |
| `arrow_file` / `arrow_stream` | Yes | Yes | `.arrow`, `.arrowstream` |
| `xlsx` | Yes | Yes | `.xlsx` (streaming reader & workbook exporter; settings: `xlsx_sheet`, `xlsx_range`, `xlsx_header`, `xlsx_skip_empty_rows`) |
| `binary_column_blocks` | Yes | Yes | `.native` (fastest columnar wire/bulk format) |
| `binary_rows_with_column_names` / `binary_rows_with_column_names_and_types` | Yes | Yes | Typed row-binary with headers |
| `message_pack` | Yes | Yes | `.msgpk`, `.msgpack` |
| `protobuf` | Yes | Yes | `.pb`, `.protobuf` (`protobuf_schema_directory` confined to `user_files/`) |
| `numpy` | Yes | Yes | `.npy` (single-column export) |
| `binary_rows` | Yes | No | `.bin`, `.rowbinary` |
| `regexp` | Yes | No | Settings: `regexp_pattern`, `regexp_value_format` (`Raw`\|`CSV`\|`JSON`\|`Escaped`\|`Quoted`), `regexp_skip_unmatched_lines` |
| `sql_values` | Yes | No | `.values` |
| `table` / `one_field_per_line` | No | Yes | Interactive table / vertical `\G` display |

## Table Functions & Direct Queries

### Local Files (`<data_dir>/user_files/` only)
Paths with `..` or absolute paths are rejected.
```sql
SELECT * FROM file('events/*.parquet');
SELECT * FROM file('logs.csv.zst', 'csv_with_column_names', 'ts DateTime, msg String', 'zstd');
SELECT * FROM filesystem('events'); -- lists name, type, size in user_files/
SELECT * FROM fileCluster('default', 'events/*.parquet', 'parquet', 'id UInt64, v Float64');
```

### HTTP(S) (`url()`)
```sql
-- Syntax: url(URL [, format [, structure [, compression]]])
SELECT * FROM url('https://example.com/data.jsonl.gz', 'json_lines');
SELECT id, amount FROM url('https://example.com/orders.parquet') WHERE amount > 100;
SELECT * FROM url('https://example.com/report.xlsx') SETTINGS xlsx_sheet = 'Sales', xlsx_range = 'A1:D50';
SELECT * FROM url('https://example.com/bundle.zip :: data/*.csv', 'csv_with_column_names');
SELECT * FROM url('https://example.com/logs.tar.gz :: 2026/{01..03}/*.jsonl');
```
- Supports all 20 input formats (including `parquet`, `arrow_file`, `arrow_stream`, and `xlsx`) and optional 4th `compression` argument (`'auto'`, `'none'`, `'gzip'`, `'zstd'`).
- Uses HTTP `Range` requests (`HEAD` / `Range: bytes=0-0` probe) with column projection pushdown for `parquet`, `arrow_file`, `xlsx`, `.zip`, and `.7z`, automatically falling back to a bounded temporary spool (`max_input_temp_file_bytes`) when the server does not support byte ranges or the file is externally compressed.
- Queries `.zip`, `.tar`, `.tar.gz`/`.tgz`, `.tar.zst`/`.tzst`, and `.7z` archives via `archive :: member_glob` (supporting `*`, `?`, `**`, `{a,b}`, `{N..M}`), or automatically opens single-file archives without `::`. The same archive syntax works in `file()`, `s3()`, and `r2()`.
- Blocks loopback, private, link-local, and cloud metadata IPs on every redirect and range hop in server mode.

### S3 & Cloudflare R2 (`s3()`, `r2()`, `s3Cluster()`, `r2Cluster()`)
Supports named `<connections>` from `config.xml` (recommended) or inline URLs (`s3://`, `r2://`, `https://`), globs (`*`, `**`, `?`, `{a,b}`, `{N..M}`), and hidden virtual columns `_file`, `_path`, `_size` (omitted from `*`).
```sql
-- Read via named connection from config.xml <connections>
SELECT _file, any(_size) AS bytes, count() AS rows
FROM r2('r2_lake', 'orders/2026/{01..12}/*.parquet')
GROUP BY _file ORDER BY _file;

-- Inline URL (secret_access_key / session_token auto-redacted to '***'; credentials_from_env forbidden -> 1106)
SELECT * FROM s3('s3://my-bucket/events/*.jsonl.gz',
    SETTINGS region = 'us-east-1', access_key_id = 'AKIA...', secret_access_key = '...');

-- Export (overwrites by default; SETTINGS if_not_exists = 1 raises OBJECT_STORAGE_ERROR 3003 if key exists)
INSERT INTO FUNCTION r2('r2_lake', 'exports/summary.parquet', 'parquet', SETTINGS if_not_exists = 1)
SELECT region, sum(amount) AS revenue FROM orders GROUP BY region;

-- Cluster-balanced read & parallel per-shard export ({shard} placeholder is multi-shard cluster mode only; on single-node servers `{` fails with INVALID_ARGUMENT 1012)
SELECT region, sum(amount) FROM r2Cluster('default', 'r2_lake', 'orders/2026/**/*.parquet') GROUP BY region;
INSERT INTO FUNCTION r2Cluster('default', 'r2_lake', 'exports/orders_{shard}.parquet', 'parquet')
SELECT id, region, amount FROM orders;
```
For `<connections>` XML configuration, see `coordinatordb-ops`.

### Streaming Transform, Multi-Table & Generator Functions
```sql
-- Single-pass streaming transform during INSERT (no GROUP BY/ORDER BY/JOIN/DISTINCT/LIMIT/windows)
INSERT INTO events (id, domain)
SELECT id, lower(domain) FROM input('id UInt64, domain String')
FORMAT json_lines
{"id": 1, "domain": "Example.COM"}

-- Inline string parsing
SELECT * FROM format('csv_with_column_names', 'id,name\n1,Ada\n2,Grace\n');

-- Scan multiple tables matching regex (adds _table column)
SELECT _table, count() FROM merge('default', '^events_2026_') GROUP BY _table;

-- Generators & helpers
SELECT number FROM numbers(0, 100, 5);                 -- also numbers_mt, zeros, zeros_mt
SELECT * FROM generate_series(1, 10, 2);
SELECT * FROM generateRandom('id UInt64, s String', 42, 16, 4) LIMIT 10;
SELECT * FROM values('a Int32, b String', (1, 'x'), (2, 'y'));
SELECT * FROM viewExplain('EXPLAIN', '', (SELECT * FROM events WHERE id = 1));
SELECT * FROM viewIfPermitted(SELECT * FROM secret_tbl ELSE null('id UInt64'));
```

## Exact `system.*` Tables (All Lowercase, Case-Sensitive)

- **Catalog & Schema**:
  - `system.database_catalog`
  - `system.table_catalog` (`object_name`, `engine_name`, `destination_database`, `destination_table`, `partition_expression`, etc.)
  - `system.column_catalog` (`database_name`, `table_name`, `column_name`, `data_type`, `ordinal`, `used_in_sort_key`, `used_in_primary_key`, `uncompressed_bytes`, `compressed_bytes`, `column_comment`)
  - `system.materialized_view_refreshes`
  - `system.sequences`, `system.triggers`, `system.procedures`
  - `system.sql_functions`, `system.source_functions`, `system.data_formats`
- **Storage & Mutations**:
  - `system.data_parts` (`database_name`, `table_name`, `partition_id`, `partition_value`, `data_part_name`, `row_count`, `mark_count`, `merge_depth`, `compressed_bytes`, `uncompressed_bytes`, `storage_disk`, `is_active`, `earliest_delete_at`, `latest_delete_at`)
  - `system.table_changes` (pending/completed mutations)
  - `system.storage_targets`, `system.placement_policies`, `system.storage_cache`, `system.storage_connections`
- **Runtime, Sessions & Cluster**:
  - `system.running_queries`, `system.transactions`, `system.distributed_transactions`
  - `system.client_connections`, `system.client_history` *(writable `MergeColumns` history log)*
  - `system.errors` *(use `SET system_events_show_zero_values = 1` to include zero-count codes)*
  - `system.nodes`, `system.metastore`, `system.replication_status`
