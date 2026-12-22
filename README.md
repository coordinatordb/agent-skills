<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/coordinatordb/coordinatordb/main/.github/assets/logo-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/coordinatordb/coordinatordb/main/.github/assets/logo-light.png">
    <img alt="CoordinatorDB" src="https://raw.githubusercontent.com/coordinatordb/coordinatordb/main/.github/assets/logo-light.png" width="442">
  </picture>
</p>

<h3 align="center">
  Agent Skills for CoordinatorDB
</h3>

<p align="center">
  <a href="https://coordinatordb.com"><img src="https://img.shields.io/badge/docs-coordinatordb.com-0A66C2?style=flat-square" alt="Documentation"></a>
  <a href="https://agentskills.io"><img src="https://img.shields.io/badge/standard-agentskills.io-111827?style=flat-square" alt="Agent Skills Standard"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Elastic%202.0-0A66C2?style=flat-square" alt="Elastic License 2.0"></a>
</p>

[Agent Skills](https://agentskills.io/) for **CoordinatorDB** — focused instructions and references that help AI coding agents (Claude Code, Cursor, Codex, Copilot, and others) write accurate CoordinatorDB SQL, optimize trillion-row workloads, build hybrid search, integrate clients, and operate clusters.

<p align="center">
  <strong>
    <a href="#installation">Installation</a> •
    <a href="#available-skills">Skills</a> •
    <a href="#try-it-out">Try it out</a> •
    <a href="#repository-layout">Layout</a> •
    <a href="#how-progressive-disclosure-works">How It Works</a> •
    <a href="#validation--contributing">Contributing</a> •
    <a href="#links--license">License</a>
  </strong>
</p>

## Installation

### Universal (`npx skills`)

Install all five CoordinatorDB skills into your project or globally:

```bash
# Install all CoordinatorDB skills
npx skills add coordinatordb/agent-skills

# Install globally across all projects
npx skills add coordinatordb/agent-skills -g

# Install a single skill
npx skills add coordinatordb/agent-skills --skill coordinatordb-sql
npx skills add coordinatordb/agent-skills --skill coordinatordb-performance
```

### As a Plugin

#### Claude Code

```bash
/plugin marketplace add coordinatordb/agent-skills
/plugin install coordinatordb@coordinatordb
```

#### Codex

```bash
codex plugin marketplace add coordinatordb/agent-skills
```

#### Cursor

Cursor discovers [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json) automatically, or install via `npx skills add coordinatordb/agent-skills`.

> **Tip:** Want live documentation search too? Connect our hosted, read-only [MCP Server](https://coordinatordb.com/docs/ai/coordinator-mcp-server) (`https://mcp.coordinatordb.com/mcp`) or follow the one-prompt [Agent Setup](https://coordinatordb.com/docs/ai/agent-setup) guide.

---

## Available Skills

| Skill | Description | Key Topics |
| --- | --- | --- |
| [`coordinatordb-sql`](skills/coordinatordb-sql/SKILL.md) | Core CoordinatorDB SQL dialect, data types, engines, DML, programmability, and file/object formats | `CHANGE TABLE`, non-nullable defaults, `UNION ALL`/`DISTINCT`, `REALIZED`/`ALIAS`, `MergeColumns` vs `Memory`, `Bitmap`/`JSON`/`Variant`/`Dynamic`/`Geometry`, `ASOF`/`LATERAL`/`ARRAY JOIN`/`PIVOT`/`QUALIFY`/`WITH FILL`, `ON CONFLICT`/`MERGE`, MVCC transactions, MVs, triggers, procedures, UDF/UDTF/UDAF, 22 formats (incl. `xlsx`), archives (`::`), `file()`/`url()`/`s3()`/`r2()`, `system.*` |
| [`coordinatordb-performance`](skills/coordinatordb-performance/SKILL.md) | Impact-prioritized performance rules and troubleshooting for trillion-row workloads | `ORDER BY`/`PRIMARY KEY` granule pruning, `CODEC(...)`, batch inserts (`TOO_MANY_PARTS`), coarse `PARTITION BY` (`TOO_MANY_PARTITIONS`), `TTL` expiration/rollups/tiering, `max_server_memory`/`max_query_memory` & disk spilling (`max_sort_memory`, `max_group_by_memory`), skipping indexes (`minmax`/`set`/`bloom_filter`), `PROJECTION`, `DICTIONARY`, `EXPLAIN`, `system.data_parts` |
| [`coordinatordb-search`](skills/coordinatordb-search/SKILL.md) | Native full-text, vector, and hybrid search in one SQL query | `full_text` BM25 (`bm25()`), `vector_similarity` HNSW (`cosine_distance`, `l2_distance`, `dot_product`, `'bf16'`/`'i8'`/`'b1'` quantization), `QBit` bit-sliced vectors & two-stage reranking, `rrf_score()` hybrid search, HNSW filter strategies |
| [`coordinatordb-clients`](skills/coordinatordb-clients/SKILL.md) | Connecting to CoordinatorDB from Go, JavaScript / TypeScript, Rust, JDBC, CLI, HTTP, Native TCP, or Browser Playground | Official [`coordinatordb-go`](https://github.com/coordinatordb/coordinatordb-go) (`database/sql` & native generics/batch), [`coordinatordb-js`](https://github.com/coordinatordb/coordinatordb-js) (`@coordinatordb/client` for Node.js/Web/Edge), [`coordinatordb-rs`](https://github.com/coordinatordb/coordinatordb-rs) (async Rust on Tokio/Hyper/Rustls), [`coordinatordb-jdbc`](https://github.com/coordinatordb/coordinatordb-jdbc) (Java/DataGrip/DBeaver), `coordinator-db` CLI flags & 22 output formats, `coordinatordb://` URI + TLS, HTTP API (`:24702`), Browser Playground (`/play`), Wire Protocol v20 (`:24700`) |
| [`coordinatordb-ops`](skills/coordinatordb-ops/SKILL.md) | Production configuration, security, cloud storage, clustering, and backups | Strict `config.xml` & `users.xml` fail-closed RBAC, Native TLS, nginx HTTPS/WebSocket proxy, AWS S3 & Cloudflare R2 disks + 16-sharded NVMe LRU cache + spillover + `shared_bucket`, equal-peer Raft cluster & replication, distributed 2PC transactions, `SYSTEM` commands, offline `backup` & PITR `restore --at` |

---

## Try it out

Once installed, give your agent a real CoordinatorDB task and it will automatically pull in the right skill and reference guides:

> Design an events analytics schema in CoordinatorDB (`MergeColumns`) for billions of clickstream rows with monthly `PARTITION BY`, optimal `ORDER BY` / `PRIMARY KEY`, column `CODEC(...)`, a `REALIZED` day column, and `TTL` tiering to Cloudflare R2 after 30 days. Then write a streaming Parquet ingestion pipeline over the HTTP API and an analytical query using `time_bucket`, `window_funnel`, and `EXPLAIN` verification.

If you don't have CoordinatorDB running locally yet, add *"install `coordinator-db` and start a local server"* (or *"start CoordinatorDB with Docker Compose"*).

### Other things to try

- *"Build a hybrid search query in CoordinatorDB combining BM25 full-text search (`full_text`) and quantized HNSW vector search (`vector_similarity`) with `rrf_score()`, and verify with `EXPLAIN` that both indexes activate."*
- *"Diagnose why my CoordinatorDB workload is hitting `TOO_MANY_PARTS` and `QUERY_MEMORY_LIMIT_EXCEEDED` using `system.data_parts` and `system.running_queries`, and configure external disk spilling in `config.xml`."*
- *"Configure a 3-node CoordinatorDB cluster with an embedded Raft metastore, `semi_sync` replication, native TCP TLS, and fail-closed `users.xml` RBAC behind an nginx HTTPS reverse proxy."*
- *"Query Parquet files directly from Cloudflare R2 with `r2()`, upsert them into a `MergeColumns` table with `MERGE INTO`, and export daily rollups back to R2."*

---

## Repository Layout

```text
coordinatordb/agent-skills/
├── .claude-plugin/                  # Native Claude Code marketplace & plugin manifests
│   ├── marketplace.json
│   └── plugin.json
├── .cursor-plugin/plugin.json       # Native Cursor plugin manifest
├── .codex-plugin/plugin.json        # Native Codex plugin manifest
├── .agents/plugins/marketplace.json # Agent Plugins open standard manifest
├── .github/workflows/ci.yml         # Automated frontmatter, manifest & link validation
├── scripts/validate_skills.py       # Zero-dependency validator
├── skills/
│   ├── coordinatordb-sql/
│   │   ├── SKILL.md
│   │   └── references/
│   ├── coordinatordb-performance/
│   │   ├── SKILL.md
│   │   └── references/
│   ├── coordinatordb-search/
│   │   ├── SKILL.md
│   │   └── references/
│   ├── coordinatordb-clients/
│   │   ├── SKILL.md
│   │   └── references/
│   └── coordinatordb-ops/
│       ├── SKILL.md
│       └── references/
├── AGENTS.md
├── CHANGELOG.md
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

---

## How Progressive Disclosure Works

1. **Discovery**: At session start, your agent loads only each skill's `name` and `description` (~2 lines per skill), keeping context overhead minimal.
2. **Activation**: When a prompt matches a skill's domain, the agent reads that skill's concise `SKILL.md` containing critical rules and a routing table.
3. **Deep Reference**: Only when a specific subtopic is required does the agent read the matching file under `references/`.

---

## Validation & Contributing

Every skill follows the [Agent Skills specification](https://agentskills.io/) and the maintenance guidelines in [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).

Run the local validator before opening a pull request:

```bash
python3 scripts/validate_skills.py
```

---

## Links & License

- **Documentation**: [coordinatordb.com](https://coordinatordb.com)
- **Agent Setup & MCP Server**: [Agent Setup](https://coordinatordb.com/docs/ai/agent-setup) · [MCP Server](https://coordinatordb.com/docs/ai/coordinator-mcp-server)
- **Database Repository**: [github.com/coordinatordb/coordinatordb](https://github.com/coordinatordb/coordinatordb)
- **Go Client**: [github.com/coordinatordb/coordinatordb-go](https://github.com/coordinatordb/coordinatordb-go)
- **JavaScript / TypeScript Client**: [github.com/coordinatordb/coordinatordb-js](https://github.com/coordinatordb/coordinatordb-js)
- **Rust Client**: [github.com/coordinatordb/coordinatordb-rs](https://github.com/coordinatordb/coordinatordb-rs)
- **JDBC Driver**: [github.com/coordinatordb/coordinatordb-jdbc](https://github.com/coordinatordb/coordinatordb-jdbc)
- **Helm Charts**: [github.com/coordinatordb/coordinatordb-helm](https://github.com/coordinatordb/coordinatordb-helm)
- **Homebrew Tap**: [github.com/coordinatordb/homebrew-tap](https://github.com/coordinatordb/homebrew-tap)
- **Changelog**: [CHANGELOG.md](CHANGELOG.md)
- **License**: [Elastic License 2.0 (ELv2)](LICENSE)
