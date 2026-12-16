# HIGH: Data Skipping Indexes, Projections, Dictionaries & `SAMPLE BY`

## Choosing the Right Acceleration Structure

| Access Pattern | Best Tool | Trade-Off |
| --- | --- | --- |
| Primary filter pattern | `ORDER BY` / `PRIMARY KEY` | Zero extra data copies; defines physical part order. |
| Infrequent lookup on non-key column (`trace_id`, `email`) | Data skipping index (`bloom_filter` / `minmax` / `set`) | Small disk overhead; preserves original row order. |
| Frequent range scan / sort on an alternate key | Sort `PROJECTION` | Extra storage for projected columns; fast alternate key lookups. |
| Repeated dashboard `GROUP BY` (`count`/`sum`/`min`/`max`) | Aggregate `PROJECTION` | Tiny footprint; near-instant pre-aggregated summaries. |
| Joining codes/IDs against a small mutable lookup table | `CREATE DICTIONARY` | RAM-resident; MVCC-consistent with `Memory` source. |
| Fast approximate analytics over billions of rows | `SAMPLE BY` | Skips granules deterministically when at start of `ORDER BY`. |

## 1. Data Skipping & Search Indexes (`MergeColumns`)

Exactly **5 index `TYPE`s** exist in CoordinatorDB (any other name fails with `UNKNOWN_INDEX_TYPE` `1072`):

| `TYPE` | Parameters & Defaults | Best Use Case |
| --- | --- | --- |
| `minmax` | None | Range filters (`<`, `>`, `BETWEEN`) on clustered numbers/dates. Ineffective if values are scattered randomly across blocks. |
| `set(N)` | `N >= 0` max distinct values per index block | `=` / `IN` on low-cardinality columns (`status`, `country`). |
| `bloom_filter[(p)]` | Optional false-positive rate `0.0 < p < 1.0` (default `0.025`) | `=` / `IN` on high-cardinality columns or expressions (`trace_id`, `lower(status)`). |
| `full_text('simple'[, k1, b])` | 1 arg (`'simple'`) or 3 args (`'simple', k1, b`); `k1=1.2`, `b=0.75` (2 args rejected) | BM25 keyword search on one stored `String` column (see `coordinatordb-search`). |
| `vector_similarity('hnsw', metric, dims[, quant, m, ef])` | Metrics `'l2_distance'`\|`'cosine_distance'`\|`'dot_product'`; quant `'bf16'` default; default `GRANULARITY` `100000000` (1 graph/part) | HNSW vector search on `Array(Float*)` (see `coordinatordb-search`). |

### Rules & Backfill Requirement

- `CREATE INDEX` requires `TYPE` (`SYNTAX_ERROR`); `WHERE`, `ASC`/`DESC`, and `CREATE UNIQUE INDEX` are unsupported.
- `WHERE` expressions must match the indexed expression exactly (e.g., `lower(status) = 'paid'` for an index on `lower(status)`).
- Lower `GRANULARITY` (`1`–`4`) prunes more tightly at higher index disk size.
- **Critical**: Adding an index to an existing table only indexes **new** parts. Always run `REALIZE INDEX` to backfill existing parts!

```sql
-- Wrong: adding index without REALIZE leaves existing parts unindexed
CREATE INDEX idx_trace ON events (trace_id) TYPE bloom_filter(0.01) GRANULARITY 4;

-- Right: add, backfill existing parts synchronously, and verify with EXPLAIN
CREATE INDEX IF NOT EXISTS idx_trace ON events (trace_id) TYPE bloom_filter(0.01) GRANULARITY 4;
CHANGE TABLE events REALIZE INDEX idx_trace SETTINGS wait_for_mutations = 2;
EXPLAIN SELECT id FROM events WHERE trace_id = 'tr-102';

-- Clear index data (keeping definition) or drop completely:
CHANGE TABLE events CLEAR INDEX IF EXISTS idx_trace;
CHANGE TABLE events DROP INDEX IF EXISTS idx_trace; -- or DROP INDEX idx_trace ON events;
```

## 2. Projections (`PROJECTION`, `MergeColumns` Only)

Projections store an alternate sort order or pre-aggregated rollup (`count`, `sum`, `min`, `max`) inside each data part. The planner selects them automatically when beneficial (verify via `EXPLAIN`). Projection key columns must be plain ordered types (`Int8`–`Int64`, `UInt8`–`UInt64`, `Date`, `Date32`, `DateTime`, `DateTime64`, `String`, `FixedString(N)`) — **`LowCardinality(...)` keys are rejected** (`INVALID_DEFINITION`).

```sql
CREATE TABLE orders (
    id UInt64,
    customer_id UInt64,
    country_code FixedString(2),
    created_at DateTime,
    amount UInt64,
    PROJECTION by_customer (SELECT * ORDER BY customer_id, id),
    PROJECTION country_totals (SELECT country_code, count(), sum(amount) GROUP BY country_code)
) ENGINE = MergeColumns
ORDER BY (created_at, id);

-- Adding to an existing table also requires REALIZE PROJECTION for old parts:
CHANGE TABLE orders ADD PROJECTION IF NOT EXISTS by_country_time (SELECT * ORDER BY country_code, created_at);
CHANGE TABLE orders REALIZE PROJECTION by_country_time SETTINGS wait_for_mutations = 2;
CHANGE TABLE orders DROP PROJECTION IF EXISTS by_country_time;
```

## 3. In-Memory Dictionaries (`CREATE DICTIONARY`)

Dictionaries accelerate enrichment joins in RAM with MVCC snapshot consistency. The source table **must** be a **persistent `Memory` table** with a `UNIQUE` constraint on `KEY` and **no eviction caps** (`min_bytes`/`max_bytes`/`min_rows`/`max_rows` off). Dictionaries are linked by table UUID (survive `RENAME TABLE`) and cannot be `TEMPORARY`.

```sql
CREATE TABLE countries_src (
    code String UNIQUE,
    country_name String,
    region String
) ENGINE = Memory;

CREATE DICTIONARY IF NOT EXISTS countries SOURCE countries_src KEY (code);

SELECT d.country_name, count() AS orders, sum(o.amount) AS revenue
FROM orders AS o
JOIN dictionary('countries') AS d ON o.country_code = d.code
GROUP BY d.country_name;
```

## 4. `SAMPLE BY` Approximate Analytics

Put the unsigned integer `SAMPLE BY` column at the **start of `ORDER BY` / `PRIMARY KEY`** so whole granules are skipped on disk:
```sql
CREATE TABLE events (
    event_id UInt64,
    country LowCardinality(String),
    amount Float64
) ENGINE = MergeColumns
ORDER BY (event_id, country)
SAMPLE BY event_id;

SELECT country, count() * 10 AS approx_events, sum(amount) * 10 AS approx_revenue
FROM events SAMPLE 1/10
GROUP BY country;
```
Using `SAMPLE` on a table without `SAMPLE BY` fails with `UNSUPPORTED_FEATURE` (`1013`).
