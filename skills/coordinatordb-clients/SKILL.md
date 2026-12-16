---
name: coordinatordb-clients
description: Connect to and integrate with CoordinatorDB using the coordinator-db CLI, Native TCP/TLS protocol (port 24700), HTTP SQL API (port 24702), Browser Playground (/play), or embedded Rust library (coordinator crate). Use when writing coordinatordb:// connection strings, curl HTTP queries, streaming stdin/HTTP inserts, CLI batch pipelines, or Rust Connection/QueryStream/EngineConfig code.
license: Apache-2.0
metadata:
  author: coordinatordb
  version: "0.1.0"
---

# CoordinatorDB Clients & Interfaces

CoordinatorDB ships as one binary (`coordinator-db`) serving Native TCP/TLS, HTTP, CLI, and Browser Playground, plus an in-process embedded Rust crate (`coordinator`) with the exact same SQL dialect and `.cdb` storage format.

## Choosing an Interface

| Interface | Default Bind | Session State | Auth (`users.xml`) | Default Output |
| --- | --- | --- | --- | --- |
| **Native TCP / CLI** | `127.0.0.1:24700` (built-in TLS) | Stateful (`USE`, `SET`, temp tables, `PREPARE`, tx) | Native `HELLO` credentials | `table` (TTY), `tsv` (batch) |
| **HTTP SQL API** | `127.0.0.1:24702` (**loopback only**) | Stateless (reset per request) | HTTP Basic (except `/ping`, `OPTIONS /`) | `tsv` |
| **Browser Playground** | `http://127.0.0.1:24702/play` | Stateful per tab (30-min timeout) | HTTP Basic + `HttpOnly` cookie | `table` |
| **Embedded Rust** | In-process (`coordinator` crate) | Stateful per `Connection` (`Send`) | Local `default` access | Typed `QueryResult` / `Value` |

## Key Connection Rules

1. **Native URI format**: `coordinatordb://[user[:password]@]host[:port][/database][?tls=true[&tls_ca=PATH]]` (defaults to `coordinatordb://default@127.0.0.1:24700/default`). `tls=false` is rejected; `tls_ca` requires `tls=true`. Percent-encode `@` (`%40`) and spaces (`%20`).
2. **HTTP binds loopback interfaces only** (any loopback IP such as `127.0.0.1`, `::1`, or `localhost`). Put a TLS reverse proxy (nginx/Caddy) in front for remote access (see `coordinatordb-ops`).
3. **HTTP accepts only 3 query params**: `query`, `database`, and `param_<name>` (`\N` binds `NULL` when coerced to a `Nullable(...)` typed placeholder such as `{x:Nullable(Int64)}`; untyped or non-nullable params receive literal `\N`). Unknown or repeated params return `400`. `GET /?query=...` is strictly read-only (`403 READ_ONLY` on writes). `PREPARE`, `EXECUTE`, and `DEALLOCATE` are rejected over HTTP (`400`).
4. **Never open the same `<data_dir>` from two processes**: `system-head.cdb` holds an exclusive OS `flock` (`DATABASE_IN_USE` `3002`). Inside one Rust process, share one database across threads via `db.server_context()?` + `Connection::open_with_context(&ctx)`.

## Quick Reference Router

| Task | Reference |
| --- | --- |
| CLI subcommands, flags, console commands (`\G`, `import`), 18 output formats, HTTP API endpoints/status codes, Playground routes, Wire Protocol v20 | [references/cli-http-playground.md](references/cli-http-playground.md) |
| Embedded Rust `coordinator` crate (`Connection`, `EngineConfig`, `ServerContext`, `query_with_params`, `prepare`, `query_stream`, `query_batch_*`, `ErrorCode`) | [references/rust-embedded.md](references/rust-embedded.md) |
