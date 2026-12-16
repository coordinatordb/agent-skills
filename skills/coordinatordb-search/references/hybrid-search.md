# Full-Text BM25, HNSW Vector, `QBit` & Hybrid RRF Reference

## 1. Full-Text Search (`full_text` + `bm25()`)

- **Index syntax**: `INDEX idx_name col TYPE full_text('simple')` or `full_text('simple', k1, b)` on one stored `String` column (`k1 >= 0` default `1.2`, `0 <= b <= 1` default `0.75`). Strictly accepts **1 or 3 arguments** (passing 2 args is rejected).
- **Standalone creation & backfill**:
  ```sql
  CREATE INDEX IF NOT EXISTS idx_body ON articles (body) TYPE full_text('simple', 1.2, 0.75);
  CHANGE TABLE articles REALIZE INDEX idx_body SETTINGS wait_for_mutations = 2;
  ```
- **Multi-column text search**: materialize a `REALIZED` column (virtual `ALIAS` columns cannot be indexed):
  ```sql
  CREATE TABLE kb (
      id UInt64,
      title String,
      body String,
      search_text String REALIZED concat_with_separator(' ', title, body),
      INDEX idx_search search_text TYPE full_text('simple')
  ) ORDER BY id;
  ```
- **Query activation**: `bm25(col, query) -> Float64`. The index probe activates only on a clean `SortingKeyScan -> Filter* -> Project -> Sort -> Limit` query block with a single `ORDER BY bm25(col, 'constant or bind param') DESC LIMIT N` — no `NULLS FIRST`, `WITH TIES`, `LIMIT 0`, or window functions in the same `SELECT`.

## 2. Vector Similarity (`vector_similarity` HNSW)

- **Index syntax**:
  ```sql
  INDEX idx_vec embedding TYPE vector_similarity(
      'hnsw',
      metric,          -- 'l2_distance' | 'cosine_distance' | 'dot_product'
      dimensions       -- positive integer; INSERT rejects vectors with mismatched length
      [, quantization  -- 'f64' | 'f32' | 'f16' | 'bf16' (default) | 'i8' | 'b1'
      [, connectivity  -- graph links per node, default 32 (0 = default), max 512
      [, expansion_add -- build-time search width, default 128 (0 = default), max 3200
      ]]]
  )
  ```
  When `GRANULARITY` is omitted, `vector_similarity` defaults to `100000000` (effectively one HNSW graph per data part), whereas other index types default to `1`.
- **Supported column types**: stored `Array(Float16)`, `Array(BFloat16)`, `Array(Float32)`, `Array(Float64)`.
- **Adding & maintaining**: prefer inline in `CREATE TABLE` or `CHANGE TABLE`:
  ```sql
  CHANGE TABLE docs ADD INDEX IF NOT EXISTS idx_vec embedding
      TYPE vector_similarity('hnsw', 'cosine_distance', 768, 'i8', 48, 200);
  CHANGE TABLE docs REALIZE INDEX idx_vec SETTINGS wait_for_mutations = 2;
  CHANGE TABLE docs CLEAR INDEX IF EXISTS idx_vec;
  CHANGE TABLE docs DROP INDEX IF EXISTS idx_vec;
  ```
- **Distance functions** (accept equal-length numeric `Array(T)` or `Tuple(...)`; **HNSW index activation requires `Array(...)` as the reference vector, not `Tuple(...)`**):
  - `cosine_distance(a, b)` → `ORDER BY ... ASC LIMIT k` (`Float32` for `Float16`/`BFloat16`/`Float32` arrays, `Float64` otherwise)
  - `l2_distance(a, b)` → `ORDER BY ... ASC LIMIT k` (`Float32` for `Float16`/`BFloat16`/`Float32` arrays, `Float64` otherwise)
  - `dot_product(a, b)` → `ORDER BY ... DESC LIMIT k` (`Float32` for `Float16`/`BFloat16`/`Float32` arrays, promoted integer for integer arrays/tuples, `Float64` for `Float64`)
- **Quantization & exact rescoring**: quantized graphs (`'bf16'`, `'i8'`, `'b1'`) shrink index RAM and disk while final top candidates are always rescored at full column precision. For binary quantization (`'b1'`), raise `vector_search_index_fetch_multiplier` (e.g., `4.0`–`8.0`) to preserve recall.

## 3. HNSW Search & Filtering Settings

| Setting | Default | Range / Values | Purpose |
| --- | --- | --- | --- |
| `hnsw_candidate_list_size_for_search` | `256` | `>= 1` | HNSW `efSearch` beam width (higher = better recall, more CPU). |
| `vector_search_index_fetch_multiplier` | `1.0` | `1.0..=1000.0` | Over-fetch factor applied to `LIMIT` before post-filtering and full-precision rescoring. |
| `max_limit_for_vector_search_queries` | `100` | `>= 1` | Maximum `LIMIT + OFFSET` permitted for HNSW, `QBit`, and `bm25()` indexed searches (exceeding raises `INVALID_ARGUMENT` `1012`). |
| `vector_search_filter_strategy` | `'auto'` | `'auto'`, `'prefilter'`, `'postfilter'` | `'auto'` estimates filter selectivity (`<= 1%` uses exact prefilter; otherwise selectivity-aware ANN doubling candidates until `LIMIT` fills, falling back to exact prefilter if exhausted). |

```sql
SELECT id, title, cosine_distance(embedding, $1) AS dist
FROM docs
WHERE tenant_id = 7 AND category = 'billing'
ORDER BY dist ASC
LIMIT 10
SETTINGS hnsw_candidate_list_size_for_search = 512,
         vector_search_index_fetch_multiplier = 4.0,
         vector_search_filter_strategy = 'auto';
```

## 4. Bit-Sliced Vectors (`QBit`) — No HNSW Graph Needed

`QBit(element_type, dimension[, stride])` transposes vector bit planes into separate subcolumns (`vec.1`..`vec.N`), enabling low-memory coarse-to-fine search without maintaining an HNSW graph.

- `element_type`: `Int8`, `Float16`, `BFloat16`, `Float32`, `Float64`. Default value: zero vector of length `dimension`.
- Cannot be used in `PRIMARY KEY`, `UNIQUE`, or skipping index keys.
- **Transposed distance functions** (`-> Float64`):
  - `l2_distance_transposed(qbit_col, ref_vec, precision[, used_dims])`
  - `cosine_distance_transposed(qbit_col, ref_vec, precision[, used_dims])`
  - `dot_product_transposed(qbit_col, ref_vec, precision[, used_dims])`
  - `precision`: leading bit planes to read (`1..=8` for `Int8`, `1..=16` for `Float16`/`BFloat16`, `1..=32` for `Float32`, `1..=64` for `Float64`).
  - `used_dims` *(optional, multiple of `stride`)*: leading dimensions for Matryoshka embeddings.

```sql
CREATE TABLE docs_qbit (
    id UInt64,
    title String,
    vec QBit(Float16, 768)
) ENGINE = MergeColumns
ORDER BY id;

-- Two-stage rerank: coarse 6-bit scan -> exact 16-bit rescore
WITH candidates AS (
    SELECT id
    FROM docs_qbit
    ORDER BY cosine_distance_transposed(vec, $1, 6) ASC
    LIMIT 100
)
SELECT d.id, d.title, cosine_distance_transposed(d.vec, $1, 16) AS exact_dist
FROM docs_qbit AS d
JOIN candidates AS c ON d.id = c.id
ORDER BY exact_dist ASC
LIMIT 10;
```

## 5. Reciprocal Rank Fusion (`rrf_score`) & `EXPLAIN` Verification

- `rrf_score(rank[, rank_constant]) -> Float64` computes `1.0 / (rank_constant + rank)` (default `rank_constant = 60`).
- Always compute top-K `bm25()` and vector legs in separate inner CTEs **without** `row_number()`, then assign `row_number() OVER ()` in an outer CTE before `UNION ALL` (never bare `UNION`), `GROUP BY id`, and `sum(score)`.
- Verify index activation with plain `EXPLAIN`:
  - HNSW / full-text probe line: `{Full-text index|Vector index|Exact vector scan} <table>.<idx>: candidates <C>, rescored <R>, rows after post-filter <N>, materialization granules <G>, search rounds <S>[, estimated selectivity <F>]`
  - `QBit` probe line: `Vector index <table>.QBit.<precision>: candidates <K> (from <G> granules)`
  - **`Exact vector scan`** appears only when the vector probe is attached and uses exact prefilter (`vector_search_filter_strategy = 'prefilter'`, `'auto'` selectivity `<= 1%`, or `'auto'` candidate-doubling fallback).
  - If `EXPLAIN` shows only plain `SortingKeyScan` + `Sort` (no `Vector index` / `Full-text index` line at all), the index did not activate — check metric/sort direction, `Array(...)` reference vector, `REALIZE INDEX`, and ensure no window function sits in the same `SELECT`.
