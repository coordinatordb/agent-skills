# Analytical SQL, Modern DML, Transactions & Programmability

## Friendly & Analytical SQL

```sql
-- Star modifiers & SELECT alias reuse
SELECT * EXCLUDE (internal_note) REPLACE (amount * 2 AS amount) FROM sales ORDER BY id;
SELECT id, amount * 0.1 AS tax, amount + tax AS total FROM sales;

-- DISTINCT ON (ORDER BY prefix must match DISTINCT ON keys)
SELECT DISTINCT ON (author) author, title, year
FROM books ORDER BY author, year DESC;

-- QUALIFY (filters window results without a subquery)
SELECT team, id, amount FROM sales
QUALIFY row_number() OVER (PARTITION BY team ORDER BY amount DESC) = 1
ORDER BY team;

-- LIMIT extensions: top-N per group (LIMIT BY), WITH TIES, negative, fractional
SELECT team, id, amount FROM sales ORDER BY team, amount DESC LIMIT 2 BY team;
SELECT id, score FROM results ORDER BY score DESC LIMIT 5 WITH TIES;
SELECT id, score FROM results ORDER BY score DESC FETCH FIRST 5 ROWS WITH TIES;
```

### Time-Series Gap Filling (`WITH FILL` / `INTERPOLATE` / `LOCF`) & Buckets
Modifier order in `ORDER BY`: `ASC|DESC`, `NULLS FIRST|LAST`, `COLLATE 'locale'`, `WITH FILL [FROM] [TO] [STEP] [STALENESS]`.
```sql
SELECT sensor_id, time_bucket(INTERVAL 1 MINUTE, ts) AS bucket, avg(reading) AS val
FROM sensor_readings
GROUP BY sensor_id, bucket
ORDER BY sensor_id ASC, bucket ASC
    WITH FILL STEP INTERVAL 1 MINUTE STALENESS INTERVAL 5 MINUTE
    INTERPOLATE (val AS LOCF);
-- Also: tumble_start / tumble_end / hop_start / hop_end
```

### Joins (`ASOF`, `LATERAL`, `ARRAY JOIN`, `SEMI`/`ANTI`) & `PIVOT`/`UNPIVOT`
```sql
-- ASOF [LEFT] JOIN: nearest ordered match (one inequality >=, >, <=, < plus optional equalities)
SELECT t.sym, t.ts, q.price
FROM trades AS t
ASOF LEFT JOIN quotes AS q ON t.sym = q.sym AND t.ts >= q.ts;

-- LATERAL correlated subquery / UDTF
SELECT u.id, top.order_id
FROM users AS u
LEFT JOIN LATERAL (
    SELECT id AS order_id FROM orders WHERE user_id = u.id ORDER BY amount DESC LIMIT 1
) AS top ON true;

-- [LEFT] ARRAY JOIN (synchronous multi-array expansion; different lengths -> 1049)
SELECT id, tag FROM articles LEFT ARRAY JOIN tags AS tag;

-- PIVOT & UNPIVOT (in FROM)
SELECT * FROM quarterly_sales
PIVOT (sum(revenue) FOR quarter IN ('Q1' AS q1, 'Q2' AS q2))
ORDER BY region;

SELECT * FROM wide_sales
UNPIVOT EXCLUDE NULLS (revenue FOR quarter IN (q1 AS Q1, q2 AS Q2));
```
Also supported: `LEFT SEMI`, `RIGHT SEMI`, `LEFT ANTI`, `RIGHT ANTI`, `NATURAL`, `USING (col)`.

### `GROUPING SETS`, `WITH RECURSIVE`, `SAMPLE`, Combinators & Funnels
```sql
-- GROUPING SETS / ROLLUP / CUBE / WITH TOTALS (max 64 expanded sets -> 1118)
SELECT region, category, sum(amount), grouping(region, category) AS grp
FROM sales
GROUP BY GROUPING SETS ((region, category), (region), ());

-- Recursive CTE (requires UNION ALL or UNION DISTINCT; max 1000 rounds -> 1069)
-- Non-recursive CTEs also support `WITH cte AS REALIZED (SELECT ...)` (`NOT REALIZED` unsupported)
-- Set ops also include `EXCEPT [ALL|DISTINCT]` and `INTERSECT [ALL|DISTINCT]` (bare defaults to ALL)
WITH RECURSIVE tree AS (
    SELECT id, parent_id, 0 AS depth FROM nodes WHERE parent_id IS NULL
    UNION DISTINCT
    SELECT n.id, n.parent_id, t.depth + 1
    FROM nodes AS n JOIN tree AS t ON n.parent_id = t.id
)
SELECT * FROM tree ORDER BY depth, id;

-- Deterministic sampling (requires SAMPLE BY on MergeColumns)
SELECT count() * 10 AS approx_rows FROM events SAMPLE 1/10 OFFSET 1/10;
```
- **Window extensions**: `EXCLUDE {CURRENT ROW | GROUP | TIES | NO OTHERS}`, `IGNORE NULLS` / `RESPECT NULLS`, negative offsets in `lag`/`lead`.
- **Aggregates**: `count()`, `FILTER (WHERE ...)`, `WITHIN GROUP (ORDER BY ...)` (`percentile_cont`, `percentile_disc`, `mode`), exact-case combinators `-If`, `-Distinct`, `-State`, `-Merge`, `-MergeState` (`sumDistinctIf`, `uniqState`/`uniqMerge`), `argMin`/`argMax`, `topK(N)`, `quantileExact`/`quantileTDigest`, `array_map(x -> x * 2, arr)`.
- **Event analysis** (case-insensitive, support `-State`/`-Merge`/`-If`): `retention(c1, c2, ...)`, `window_funnel(window[, modes...])(ts, c1, ...)`, `sequence_match(pattern)(ts, c1, ...)`, `sequence_count(pattern)(ts, c1, ...)`, `sequence_next_node(direction, base)(ts, event[, c1, ...])`.

## Modern DML (`INSERT`, `ON CONFLICT`, `REPLACE`, `UPDATE`, `DELETE`, `MERGE`)

```sql
-- UPSERT (Memory uses UNIQUE; MergeColumns uses explicit conflict cols or PRIMARY KEY -> else 1119)
INSERT INTO items (id, price) VALUES (1, 19.99), (2, 9.50)
ON CONFLICT (id) DO UPDATE SET price = excluded.price WHERE excluded.price > 0
RETURNING id, price;

REPLACE INTO items (id, price) VALUES (1, 24.00) RETURNING *;

-- UPDATE with FROM + RETURNING (pre-update RHS evaluation; WHERE required by default)
UPDATE orders AS o
SET status = 'vip', discount = d.pct
FROM discounts AS d
WHERE o.tier = d.tier
RETURNING o.id, o.discount;

-- DELETE with USING + RETURNING (marks deleted; reclaimed on merge / OPTIMIZE FINAL)
DELETE FROM sessions AS s
USING revoked_users AS r
WHERE s.user_id = r.user_id
RETURNING s.id;

-- MERGE INTO (two source rows modifying one target row fails with INCORRECT_DATA 1025)
MERGE INTO inventory AS t
USING staging AS s ON t.sku = s.sku
WHEN MATCHED AND s.qty = 0 THEN DELETE
WHEN MATCHED THEN UPDATE SET qty = t.qty + s.qty
WHEN NOT MATCHED THEN INSERT (sku, qty) VALUES (s.sku, s.qty)
WHEN NOT MATCHED BY SOURCE THEN DO NOTHING
RETURNING t.sku, t.qty;
```
Cluster caveats (`UNSUPPORTED_FEATURE` `1013` in multi-shard mode): cross-shard `ON CONFLICT`, `REPLACE`, `MERGE`, `RETURNING`, `UPDATE ... FROM`, `DELETE ... USING`, `UPDATE`/`DELETE` with `WITH` CTE or table alias, `CALL`/`DO`, `CREATE`/`REFRESH MATERIALIZED VIEW`, persistent `SEQUENCE` DDL, `IDENTITY`/`SERIAL`/`AUTO_INCREMENT` columns, and mixing schema DDL with shard-local partition commands in one `CHANGE TABLE`.

## MVCC Transactions & Savepoints

```sql
BEGIN TRANSACTION READ WRITE; -- or START TRANSACTION [READ ONLY]
SET TRANSACTION READ WRITE;   -- switch mode before first statement
INSERT INTO accounts VALUES (1, 100);
SAVEPOINT sp1;
UPDATE accounts SET balance = balance - 50 WHERE id = 1;
ROLLBACK TO SAVEPOINT sp1;
RELEASE SAVEPOINT sp1;
COMMIT;
```
- **Snapshot Isolation** with read-your-own-writes and First-Committer-Wins (`TRANSACTION_CONFLICT` `1110`).
- Forbidden inside an open transaction (`INVALID_TRANSACTION_STATE` `1014`): `OPTIMIZE TABLE`, `SYSTEM ...`, `KILL MUTATION`, `CHANGE TABLE` partition commands / `REALIZE INDEX|PROJECTION|TTL` / `CLEAR INDEX`; in clusters, persistent DDL inside `BEGIN` is also forbidden. `BEGIN`/`COMMIT`/`ROLLBACK` cannot run inside stored procedures or `DO` blocks.
- Over HTTP, a transaction must start and finish within one `POST` request.

## Views, Materialized Views, UDFs, Triggers, Procedures, Sequences & Prepared Statements

### Views & Materialized Views
```sql
CREATE [OR REPLACE] [TEMPORARY] VIEW [IF NOT EXISTS] active_orders AS
SELECT * FROM orders WHERE status = 'active';

-- Incremental MV (runs synchronously inside source INSERT/UPSERT/MERGE tx; max chain depth 16 -> 1120)
CREATE MATERIALIZED VIEW mv_daily_sales TO daily_sales [POPULATE] AS
SELECT to_date(ts) AS day, sum(amount) AS revenue FROM orders GROUP BY day;

-- Refreshable MV (decoupled from writes; supports EVERY or AFTER, APPEND or REPLACE, WITH [NO] DATA)
CREATE MATERIALIZED VIEW mv_hourly_summary
ENGINE = MergeColumns ORDER BY hour
REFRESH EVERY 10 MINUTE [OFFSET 1 MINUTE] REPLACE [WITH DATA] AS
SELECT time_bucket(INTERVAL 1 HOUR, ts) AS hour, count() AS cnt FROM events GROUP BY hour;

REFRESH MATERIALIZED VIEW CONCURRENTLY mv_hourly_summary;
SYSTEM PAUSE REFRESH mv_hourly_summary;
SYSTEM RESUME REFRESH mv_hourly_summary;
```
Omitting `TO target_table` creates an owned `.inner_id.<uuid>` backing table dropped with the MV. Direct DML on an MV is rejected.

### User-Defined Functions (Scalar UDF, Table UDTF, Aggregate UDAF)
```sql
-- Scalar lambda UDF (case-sensitive name)
CREATE [OR REPLACE] [TEMPORARY] FUNCTION net_price AS (price, tax) -> price * (1 + tax);

-- Table-valued UDTF (supports predicate pushdown & LATERAL)
CREATE [OR REPLACE] [TEMPORARY] FUNCTION recent_orders(uid UInt64, lim UInt64)
RETURNS TABLE (id UInt64, amount Float64) AS $$
    SELECT id, amount FROM orders WHERE user_id = uid ORDER BY ts DESC LIMIT lim
$$;

-- Aggregate UDAF (non-Nullable params skip NULL rows before STEP)
CREATE [OR REPLACE] [TEMPORARY] FUNCTION weighted_avg(v Float64, w Float64)
RETURNS Float64
AGGREGATE (
    INIT = (0.0, 0.0),
    STEP = (acc, x, wt) -> (acc.1 + x * wt, acc.2 + wt),
    MERGE = (a, b) -> (a.1 + b.1, a.2 + b.2),
    FINALIZE = (acc) -> if(acc.2 = 0.0, 0.0, acc.1 / acc.2)
);
```

### Triggers
```sql
CREATE [OR REPLACE] TRIGGER trg_normalize_email
BEFORE INSERT OR UPDATE OF email ON users
FOR EACH ROW
WHEN (NEW.email IS NOT NULL)
EXECUTE BEGIN
    SET NEW.email = lower(NEW.email);
END;
```
- `BEFORE ROW` supports `SET NEW.col = expr` and `RETURN NULL` (skip row); `FOR EACH STATEMENT` and initial `ENABLED`/`DISABLED` are also supported. `RAISE EXCEPTION expr` aborts (`1102`); nested DML runs inside the same MVCC transaction. Max depth `16` (`1121`).
- Manage: `CHANGE TABLE users ENABLE | DISABLE TRIGGER trg_normalize_email | ALL`, `DROP TRIGGER trg_normalize_email ON users`.

### Stored Procedures & `DO` Blocks
```sql
CREATE [OR REPLACE] PROCEDURE transfer(IN src UInt64, IN dst UInt64, IN amt Float64) AS
DECLARE cur Float64;
BEGIN
    SELECT balance INTO STRICT cur FROM accounts WHERE id = src;
    IF cur < amt THEN
        RAISE EXCEPTION 'insufficient funds: %', cur; -- PROCEDURE_EXCEPTION (1123)
    END IF;
    UPDATE accounts SET balance = balance - amt WHERE id = src;
    UPDATE accounts SET balance = balance + amt WHERE id = dst;
EXCEPTION
    WHEN NO_DATA_FOUND THEN
        RAISE EXCEPTION 'account % not found', src;
END;

CALL transfer(1, 2, 25.0);
DO $$ BEGIN INSERT INTO audit_log VALUES (now(), 'ran'); END $$;
```
- Supports `IN`/`OUT`/`INOUT` params with defaults, `IF`/`ELSIF`/`ELSE`, `WHILE`, `LOOP`, `FOR i IN 1..10`, `FOR rec IN (SELECT ...)`, and labeled `<<lbl>>` `EXIT`/`CONTINUE`. `EXCEPTION` blocks wrap work in an MVCC savepoint and expose `SQLSTATE`, `SQLCODE`, `SQLERRM`. Max `CALL` depth `32` (`1122`). Requires `<execute>` privilege.

### Sequences, Dictionaries & Prepared Statements
```sql
-- Sequences (not rolled back on ROLLBACK; exhaustion -> SEQUENCE_EXHAUSTED 1117)
CREATE [TEMPORARY] SEQUENCE [IF NOT EXISTS] order_seq AS UInt64 START WITH 1000 INCREMENT BY 1 CACHE 16 NO CYCLE;
CHANGE SEQUENCE order_seq RESTART WITH 2000;
SELECT nextval('order_seq'), currval('order_seq'), lastval(), setval('order_seq', 5000);

-- Dictionaries (source MUST be persistent Memory table with UNIQUE on KEY and no eviction caps)
CREATE TABLE countries_src (code String UNIQUE, name String) ENGINE = Memory;
CREATE DICTIONARY countries SOURCE countries_src KEY (code);
SELECT * FROM dictionary('countries');

-- Prepared statements & bind parameters (?, $1, :name, @name, {name:Type})
PREPARE find_orders (UInt64, Float64) AS
SELECT id, amount FROM orders WHERE user_id = $1 AND amount >= $2 ORDER BY id;
EXECUTE find_orders(42, 100.0);
DEALLOCATE PREPARE find_orders; -- or DEALLOCATE ALL
```
Stateless HTTP does not support `PREPARE`/`EXECUTE`; use URL query parameters `param_<name>=<value>` with `{name:Type}`, `:name`, or `@name`.
