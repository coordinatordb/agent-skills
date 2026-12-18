---
name: coordinatordb-search
description: Build full-text BM25, HNSW vector similarity, QBit bit-sliced vector, and hybrid RRF search queries inside CoordinatorDB SQL. Use when creating full_text or vector_similarity indexes, storing Float16/BFloat16/Float32/QBit embeddings, calling bm25(), cosine_distance(), l2_distance(), dot_product(), *_distance_transposed(), or rrf_score(), tuning HNSW recall/filtering, or combining lexical and semantic search in one SQL query.
license: Elastic-2.0
metadata:
  author: coordinatordb
  version: "0.1.0"
---

# CoordinatorDB Full-Text, Vector & Hybrid Search

CoordinatorDB runs BM25 full-text search, HNSW vector search, `QBit` bit-sliced search, and Reciprocal Rank Fusion (`rrf_score()`) directly inside SQL — no separate search or vector engine required.

## Core Rules

1. **Use `ENGINE = MergeColumns` for production search tables.** Put frequent filter keys (like `tenant_id`) before `id` in `ORDER BY` so primary-key granule pruning runs before index probing. *(Note: `Memory` also supports RAM-resident `full_text` and `vector_similarity` per block, but `MergeColumns` is the documented, scalable target.)*
2. **Match sort direction to metric**:
   - `bm25(col, 'query')`: **`ORDER BY ... DESC LIMIT N`**
   - `cosine_distance(vec, [...])` and `l2_distance(vec, [...])`: **`ORDER BY ... ASC LIMIT k`**
   - `dot_product(vec, [...])`: **`ORDER BY ... DESC LIMIT k`**
3. **Exact `bm25()` and HNSW planner trigger**: index probes activate only on a clean `SortingKeyScan -> Filter* -> Project -> Sort -> Limit` query block (`ORDER BY bm25(col, 'constant') DESC LIMIT N` or `ORDER BY cosine_distance(vec, Array) ASC LIMIT k`, no `NULLS FIRST`, no `WITH TIES`, no `LIMIT 0`, and **no window functions in the same `SELECT`**). Always wrap top-K search legs in a subquery before assigning `row_number() OVER ()` for RRF; otherwise `PlanNode::Window` disables both indexes and numbers rows before sorting!
4. **Search multiple text columns with a `REALIZED` column.** `full_text` indexes one stored `String` column (not `ALIAS`) and accepts 1 arg (`'simple'`) or 3 args (`'simple', k1, b`) — never 2 args. Combine columns via `search_text String REALIZED concat_with_separator(' ', title, body)`.
5. **Fixed vector dimensions & `REALIZE INDEX`**: every inserted vector must match the declared HNSW `dimensions` exactly or `INSERT` is rejected. When adding `full_text` or `vector_similarity` to an existing table, run `CHANGE TABLE t REALIZE INDEX <idx> SETTINGS wait_for_mutations = 2;` to backfill existing parts.
6. **Quantized HNSW always rescores at full precision.** `'bf16'` is the default HNSW quantization; `'i8'` and `'b1'` cut RAM sharply while rescoring final candidates against the full stored vectors (pair `'b1'` with a higher `vector_search_index_fetch_multiplier`, e.g., `4.0`).

## Quick Hybrid Search Template

```sql
CREATE TABLE docs (
    tenant_id UInt32,
    id UInt64,
    title String,
    body String,
    search_text String REALIZED concat_with_separator(' ', title, body),
    embedding Array(Float32),
    INDEX idx_text search_text TYPE full_text('simple', 1.2, 0.75),
    INDEX idx_vec embedding TYPE vector_similarity('hnsw', 'cosine_distance', 768, 'i8', 48, 200)
)
ENGINE = MergeColumns
ORDER BY (tenant_id, id);

WITH
    text_top AS (
        SELECT id, bm25(search_text, 'columnar vector search') AS score
        FROM docs
        WHERE tenant_id = 7
        ORDER BY score DESC
        LIMIT 20
    ),
    vec_top AS (
        SELECT id, cosine_distance(embedding, $1) AS dist
        FROM docs
        WHERE tenant_id = 7
        ORDER BY dist ASC
        LIMIT 20
    ),
    text_hits AS (
        SELECT id, row_number() OVER (ORDER BY score DESC) AS rnk FROM text_top
    ),
    vec_hits AS (
        SELECT id, row_number() OVER (ORDER BY dist ASC) AS rnk FROM vec_top
    ),
    fused AS (
        SELECT id, rrf_score(rnk) AS score FROM text_hits
        UNION ALL
        SELECT id, rrf_score(rnk) AS score FROM vec_hits
    )
SELECT d.id, d.title, round(sum(f.score), 4) AS hybrid_score
FROM fused AS f
JOIN docs AS d ON d.id = f.id
GROUP BY d.id, d.title
ORDER BY hybrid_score DESC
LIMIT 10;
```

## Detailed Reference

Read [references/hybrid-search.md](references/hybrid-search.md) for full `full_text` / `vector_similarity` parameter tables, `QBit` two-stage reranking and Matryoshka prefixes, HNSW filter strategies (`auto`/`prefilter`/`postfilter`), tuning settings, and `EXPLAIN` output verification.
