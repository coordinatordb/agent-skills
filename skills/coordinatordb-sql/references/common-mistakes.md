# CoordinatorDB SQL Common Mistakes, Identifier Rules & Error Codes

## Wrong vs. Right Dialect Checklist

| Topic | Wrong | Right | Error Code / Reason |
| --- | --- | --- | --- |
| Table / sequence DDL | `ALTER TABLE t ADD x Int32;` | `CHANGE TABLE t ADD COLUMN x Int32;` | Uses `CHANGE TABLE` / `CHANGE SEQUENCE`; `COLUMN` keyword is required. |
| Chaining `MODIFY SETTING` | `CHANGE TABLE t MODIFY SETTING part_limit = 5000, ADD COLUMN x Int32;` | `CHANGE TABLE t ADD COLUMN x Int32, MODIFY SETTING part_limit = 5000;` | `MODIFY SETTING` must appear last. |
| Temporary tables | `CREATE TEMP TABLE t (x Int32);` | `CREATE TEMPORARY TABLE t (x Int32);` | Full `TEMPORARY` keyword required; defaults to `Memory`. |
| `UNION` | `SELECT 1 UNION SELECT 2;` | `SELECT 1 UNION ALL SELECT 2;` or `UNION DISTINCT` | `EXPECTED_ALL_OR_DISTINCT` (`1068`). |
| Sorting a `UNION` | `SELECT id FROM a UNION ALL SELECT id FROM b ORDER BY id;` | `SELECT id FROM (SELECT id FROM a UNION ALL SELECT id FROM b) ORDER BY id;` | Trailing `ORDER BY` / `LIMIT` applies only to the last branch. |
| Expression in table `ORDER BY` | `CREATE TABLE t (ts DateTime) ORDER BY to_date(ts);` | `CREATE TABLE t (ts DateTime, day Date REALIZED to_date(ts)) ORDER BY (day, ts);` | `SORTING_KEY_ELEMENT_NOT_A_STORED_COLUMN` (`1088`). `ORDER BY` / `PRIMARY KEY` accept stored columns only. |
| `PRIMARY KEY` prefix | `PRIMARY KEY (b) ORDER BY (a, b)` | `PRIMARY KEY (a) ORDER BY (a, b)` | `PRIMARY_KEY_NOT_PREFIX_OF_SORTING_KEY` (`1090`). |
| `PRIMARY KEY` uniqueness | Expecting `MergeColumns` PK to reject duplicates | Use `ENGINE = Memory` with `UNIQUE`, or `ON CONFLICT` / `MERGE INTO` | `MergeColumns` PK is a sparse granule index, not a uniqueness constraint. |
| Query output ordering | Expecting `SELECT * FROM t` to match table `ORDER BY` | Add `ORDER BY ...` (and tie-breaker for `LIMIT`/`OFFSET`) on `SELECT` | Parallel multi-part scans return blocks in arbitrary order. |
| Nullable columns | `CREATE TABLE t (x Int32);` then inserting `NULL` | `CREATE TABLE t (x Nullable(Int32));` or `x Int32 NULL` | Columns are non-nullable by default; `NULL` coerces to type default (`0`, `''`). |
| Unfiltered `UPDATE` / `DELETE` | `DELETE FROM t;` | `TRUNCATE TABLE t;` or `DELETE FROM t WHERE true;` or `SETTINGS allow_unfiltered_mutations = 1` | `SYNTAX_ERROR` (`1001`) — `WHERE` is mandatory by default. |
| Generated columns | `INSERT INTO t (realized_col) ...` or relying on `SELECT *` | Omit `REALIZED` / `ALIAS` from `INSERT`; name them explicitly in `SELECT` | `REALIZED` / `ALIAS` are excluded from `SELECT *` and read-only. |
| System metadata | `SELECT * FROM information_schema.tables;` or `SYSTEM.TABLE_CATALOG` | `SELECT * FROM system.table_catalog;` | Uses lowercase, case-sensitive `system.*` tables. |
| Engine / native type casing | `ENGINE = mergecolumns`, `int32`, `uint64` | `ENGINE = MergeColumns`, `Int32`, `UInt64` | `UNKNOWN_STORAGE` (`1071`), `UNKNOWN_TYPE` (`1037`). |
| `LowCardinality` on numbers | `LowCardinality(UInt32)` | `LowCardinality(String)` or `LowCardinality(Nullable(String))` | `SUSPICIOUS_TYPE_FOR_LOW_CARDINALITY` (`1050`); supports `String`, `FixedString(N)`, `UUID` (and `Nullable` thereof). |
| String quotes | `SELECT "hello";` | `SELECT 'hello';` or `$tag$raw 'text'$tag$` | `"..."` and `` `...` `` are always identifiers. |
| `CHECK` constraints | `CREATE TABLE t (price Float64 CHECK (price > 0));` | `CREATE TABLE t (price Float64, CONSTRAINT positive_price CHECK price > 0);` | Column-level `CHECK` is rejected; use a table-level constraint (named `CONSTRAINT` recommended; unnamed table-level `CHECK (...)` also works). |
| Multi-file archive without `::` | `SELECT * FROM url('https://.../multi.zip');` | `SELECT * FROM url('https://.../multi.zip :: data/*.csv', 'csv_with_column_names');` | Single-file archives auto-open without `::`, but multi-file `.zip`/`.tar`/`.7z` archives require an explicit `::` member pattern (`INVALID_ARGUMENT` `1012`). |
| `EXPLAIN` sub-modes | `EXPLAIN QUERY PLAN SELECT ...;` | `EXPLAIN SELECT ...;` or `SELECT * FROM (EXPLAIN SELECT ...);` | Only plain `EXPLAIN <statement>` is supported. |

## Quoting, Case Sensitivity, Comments & Literals

- **Identifier quoting**: `"my col"` or `` `my col` ``. Escape embedded quotes by doubling (`""`) or backslash. After a dot (`.`), reserved keywords can stay unquoted (e.g., `doc.null`).
- **Case-insensitive**: SQL keywords, table/view/column/index names (case preserved in output headers), CTE names, standard SQL type aliases (`INT`, `BIGINT`, `VARCHAR`, `TEXT`, `BOOLEAN`, `TIMESTAMP`, `NUMERIC`), case-insensitive native types (`Bool`, `Date`, `Date32`, `DateTime`, `DateTime32`, `DateTime64`, `Time`, `Time64`, `Decimal*`, `Enum`, `Array`, `Map`, `JSON`, `Bitmap`), and bitmap/event funnel aggregates.
- **Case-sensitive**:
  - Database names and `system.*` tables (always lowercase).
  - Table engines: `MergeColumns`, `Memory`.
  - Query & table settings (`snake_case`).
  - User-defined function names (`CREATE FUNCTION`).
  - Case-sensitive native types (`Int8`–`Int256`, `UInt8`–`UInt256`, `Float16`, `BFloat16`, `Float32`, `Float64`, `String`, `FixedString`, `UUID`, `IPv4`, `IPv6`, `IntervalSecond`/`IntervalDay`/etc., `Nullable`, `LowCardinality`, `Variant`, `Dynamic`, `QBit`, `Point`..`MultiPolygon`, and both `Geometry` and `GEOMETRY` — lowercase `geometry` fails with `1037`).
  - Exact-case aggregate functions & combinators: `any`, `avgWeighted`, `groupArray`, `median`, `quantile`, `quantiles`, `uniq`, `uniqExact`, `-If`, `-Distinct`, `-State`, `-Merge`, `-MergeState`.
- **Join keywords as aliases**: `LEFT`, `RIGHT`, `INNER`, `OUTER`, `CROSS`, `FULL`, `NATURAL`, `SEMI`, `ANTI` require explicit `AS` when used as a table alias (`FROM users AS left`).
- **Comments**: `-- line`, `// line`, `# line` (followed by space or `!`), and nested `/* ... /* ... */ ... */`.
- **Literals & operators**: `1_000_000`, `0xFF_FF`, `2.5e-3`, `'it''s'`, `$tag$raw$tag$`, `x'4869'`, `b'01001000'`, `true`/`false`, `NULL`, `CURRENT_DATE`, `CURRENT_TIMESTAMP`, `expr::Type`, negative array indexing `arr[-1]`, null-safe equality `<=>` (`IS NOT DISTINCT FROM`).
- **Parser safety limits** (`SQL_LIMIT_EXCEEDED` `1032`): nesting depth `32`, chained binary ops `1000`, tables per `FROM` `64`, compound `SELECT` branches `500`, recursive CTE depth `1000` (`TOO_DEEP_RECURSION` `1069`), `GROUPING SETS` expansion `64` (`TOO_MANY_GROUPING_SETS` `1118`).

## Common SQL Error Codes

Errors format as `CoordinatorDB::Exception [code=<N> name=<NAME>]: <message>`.

| Range / Code | Name | Meaning / Fix |
| ---: | --- | --- |
| `1001` | `SYNTAX_ERROR` | Invalid SQL syntax or missing `WHERE` on `UPDATE`/`DELETE`. |
| `1002`–`1006`, `1008` | `UNKNOWN_TABLE` / `COLUMN` / `DATABASE` / `INDEX` / `VIEW` / `FUNCTION` | Verify exact name and casing (`system.table_catalog`, `system.sql_functions`). |
| `1013` | `UNSUPPORTED_FEATURE` | Unsupported operation for current engine, cluster mode, or format. |
| `1014` | `INVALID_TRANSACTION_STATE` | Disallowed statement inside `BEGIN ... COMMIT` (e.g., `OPTIMIZE`, `SYSTEM`, or cluster DDL). |
| `1017` | `READ_ONLY` | Write/DDL attempted on `GET /` or read-only transaction. |
| `1037` / `1039` / `1040` | `UNKNOWN_TYPE` / `DATA_TYPE_CANNOT_BE_USED_IN_TABLES` / `ILLEGAL_TYPE_OF_ARGUMENT` | Fix native type casing; `Nothing` cannot be a column; `JSON`/`Nullable`/`Variant`/`Dynamic`/`QBit` cannot be key columns (`1040`). |
| `1049` | `SIZES_OF_ARRAYS_DONT_MATCH` | Parallel `ARRAY JOIN` arrays differ in length. |
| `1050` | `SUSPICIOUS_TYPE_FOR_LOW_CARDINALITY` | Only wrap `String`, `FixedString(N)`, `UUID`, or `Nullable(...)` thereof. |
| `1068` | `EXPECTED_ALL_OR_DISTINCT` | Replace bare `UNION` with `UNION ALL` or `UNION DISTINCT`. |
| `1071` / `1072` | `UNKNOWN_STORAGE` / `UNKNOWN_INDEX_TYPE` | Use `MergeColumns`/`Memory`; valid index types are `minmax`, `set`, `bloom_filter`, `full_text`, `vector_similarity`. |
| `1073` / `1074` | `UNKNOWN_SETTING` / `INVALID_SETTING_VALUE` | Settings are strictly validated and case-sensitive (`snake_case`). |
| `1085` / `1088` / `1090` | `SORTING_KEY_*` / `PRIMARY_KEY_*` | `ORDER BY` is `MergeColumns`-only, stored columns only, and `PRIMARY KEY` must be a leading prefix. |
| `1091` / `1126` | `TOO_MANY_PARTS` / `TOO_MANY_PARTITIONS` | Batch inserts and coarsen `PARTITION BY` (see `coordinatordb-performance`). |
| `1110` | `TRANSACTION_CONFLICT` | First-Committer-Wins write conflict — retry transaction. |
| `1119` | `CONFLICT_TARGET_REQUIRED` | `ON CONFLICT` / `REPLACE` needs a `UNIQUE` key (`Memory`) or explicit columns / `PRIMARY KEY` (`MergeColumns`). |
| `1120`–`1125` | `MATERIALIZED_VIEW_CYCLE`, `TRIGGER_RECURSION_LIMIT`, `PROCEDURE_*`, `NO_DATA_FOUND`, `TOO_MANY_ROWS` | Procedural / MV / trigger runtime guards. |
| `3002` | `DATABASE_IN_USE` | Exclusive `flock` held on `system-head.cdb` by another process. Never delete `system-head.cdb`. |
| `4004`–`4006` | `CHECK_VIOLATION` / `UNIQUE_VIOLATION` / `FOREIGN_KEY_VIOLATION` | Data violated table constraint. |
| `6001`–`6005` | `QUERY_MEMORY_LIMIT_EXCEEDED`, `SERVER_MEMORY_LIMIT_EXCEEDED`, `TOO_MANY_QUERIES`, `TOO_MANY_CONNECTIONS`, `TIMEOUT_EXCEEDED` | Resource limit hit (see `coordinatordb-performance`). |
