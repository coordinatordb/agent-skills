---
name: coordinatordb-sql
description: Write and troubleshoot CoordinatorDB SQL queries, schemas, data types, table engines, DML, MVCC transactions, materialized views, triggers, stored procedures, UDFs, and file/S3/R2 import-export formats. Use whenever working with CoordinatorDB SQL, CHANGE TABLE, MergeColumns, Memory tables, REALIZED/ALIAS columns, system.table_catalog, .cdb databases, file()/url()/s3()/r2() table functions, or converting SQL from another dialect to CoordinatorDB.
license: Apache-2.0
metadata:
  author: coordinatordb
  version: "0.1.0"
---

# CoordinatorDB SQL

CoordinatorDB is a strongly typed columnar SQL database with explicit rules that differ from other SQL engines. Follow these core rules before writing any statement.

## Non-Negotiable Dialect Rules

1. **Use `CHANGE TABLE` and `CHANGE SEQUENCE`**, not `ALTER TABLE` / `ALTER SEQUENCE`. Column mutations require the `COLUMN` keyword (`ADD COLUMN`, `DROP COLUMN`, `RENAME COLUMN`, `MODIFY COLUMN`). When chaining commands, place `MODIFY SETTING` last.
2. **Columns are non-nullable by default.** Declare `col Type NULL`, `col Nullable(Type)`, or `col Type DEFAULT NULL` when `NULL` values are expected; inserting `NULL` into a non-nullable column writes the type default (`0`, `''`, `false`, `[]`).
3. **Write `UNION ALL` or `UNION DISTINCT` explicitly.** Bare `UNION` fails with `EXPECTED_ALL_OR_DISTINCT` (`1068`). Wrap a union in a subquery to sort the combined output.
4. **Always include `WHERE` on `UPDATE` and `DELETE`.** Unfiltered mutations are rejected by default; use `WHERE true`, `TRUNCATE TABLE t`, or `SETTINGS allow_unfiltered_mutations = 1`.
5. **Write `CREATE TEMPORARY TABLE` in full** (`CREATE TEMP TABLE` is unsupported). Temporary tables default to `ENGINE = Memory`; persistent tables default to `ENGINE = MergeColumns`.
6. **Table `ORDER BY` is physical part layout, not query output order.** Always add top-level `ORDER BY` to `SELECT` when result order matters. Table `ORDER BY` / `PRIMARY KEY` accept stored columns only — put derived expressions into a `REALIZED` column first (`SORTING_KEY_ELEMENT_NOT_A_STORED_COLUMN` `1088`).
7. **Respect case sensitivity.** Table engines (`MergeColumns`, `Memory`), `system.*` tables (lowercase), query settings (`snake_case`), user-defined functions, and native types like `Int32`, `UInt64`, `String`, `UUID`, `Nullable`, `Variant`, `Geometry`/`GEOMETRY` are **case-sensitive** (while `Date*`, `DateTime*`, `Bitmap`, `JSON`, and SQL aliases like `INT`/`TEXT` are case-insensitive). Double quotes (`"..."`) and backticks are always identifiers, never strings.
8. **Use `REALIZED expr` (stored on write) and `ALIAS expr` (computed on read)** for generated columns. Both are omitted from `SELECT *` and cannot be passed in `INSERT`.
9. **Query `system.table_catalog` and `system.column_catalog`** instead of `information_schema`.
10. **Table-level `CHECK` constraints only:** column-level `col Type CHECK (...)` is rejected; write table-level `CONSTRAINT positive_price CHECK price > 0` (unnamed table-level `CHECK (price > 0)` is also accepted).

## Quick Reference Router

Read only the reference file needed for the current task:

| Task | Reference |
| --- | --- |
| Full Wrong-vs-Right cheat sheet, quoting, case rules, parser limits, error codes | [references/common-mistakes.md](references/common-mistakes.md) |
| `MergeColumns` vs `Memory`, `CREATE TABLE` / `CHANGE TABLE`, all data types (`Bitmap`, `QBit`, `JSON`, `Variant`, `Dynamic`, `LowCardinality`, `Geometry`, `AggregateFunction`), constraints | [references/types-and-engines.md](references/types-and-engines.md) |
| Analytical SQL (`ASOF JOIN`, `LATERAL`, `ARRAY JOIN`, `PIVOT`/`UNPIVOT`, `QUALIFY`, `DISTINCT ON`, `LIMIT BY`, `WITH FILL`/`LOCF`, `GROUPING SETS`, `SAMPLE`, funnels), DML (`ON CONFLICT`, `MERGE`, `RETURNING`), MVCC transactions, views/MVs, triggers, procedures, UDF/UDTF/UDAF, sequences, dictionaries, `PREPARE` | [references/analytics-and-dml.md](references/analytics-and-dml.md) |
| All 21 input/output formats, `file()`, `url()`, `s3()`/`r2()`/`s3Cluster()`/`r2Cluster()`, `input()`, generators, and all `system.*` tables | [references/files-and-formats.md](references/files-and-formats.md) |

## Sibling Skills

- For sorting keys, skipping indexes, projections, partitioning, TTL, codecs, memory limits, disk spill, and `EXPLAIN`, use **`coordinatordb-performance`**.
- For BM25 full-text, HNSW vector search, `QBit`, and `rrf_score()` hybrid search, use **`coordinatordb-search`**.
- For CLI, HTTP API, Native TCP, Browser Playground, and embedded Rust (`coordinator` crate), use **`coordinatordb-clients`**.
- For `config.xml`, `users.xml`, TLS, S3/R2 storage policies, Raft clusters, and backups/PITR, use **`coordinatordb-ops`**.

## Minimal Starter Pattern

```sql
CREATE TABLE events (
    tenant_id UInt32,
    kind LowCardinality(String),
    ts DateTime64(3) CODEC(DoubleDelta, LZ4),
    day Date REALIZED to_date(ts),
    amount Nullable(Float64),
    CONSTRAINT non_negative_amount CHECK amount IS NULL OR amount >= 0
)
ENGINE = MergeColumns
PARTITION BY to_yyyymm(ts)
PRIMARY KEY (tenant_id, day)
ORDER BY (tenant_id, day, kind, ts);

INSERT INTO events (tenant_id, kind, ts, amount) VALUES
    (1, 'signup',   '2026-12-01 09:00:00.000', NULL),
    (1, 'purchase', '2026-12-01 09:05:12.250', 49.50);

CHANGE TABLE events ADD COLUMN region LowCardinality(String) DEFAULT 'US';

SELECT day, kind, count() AS rows, sum(amount) AS revenue
FROM events
WHERE tenant_id = 1
GROUP BY day, kind
ORDER BY day, kind;
```
