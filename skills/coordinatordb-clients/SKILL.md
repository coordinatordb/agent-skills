---
name: coordinatordb-clients
description: Connect to and integrate with CoordinatorDB using the official Go client (coordinatordb-go, native & database/sql), JavaScript/TypeScript client (@coordinatordb/client for Node.js, browsers, Workers, Bun, Deno), Rust client (coordinatordb on Tokio/Hyper/Rustls), JDBC driver (coordinatordb-jdbc for Java, DataGrip, DBeaver, Spark), coordinator-db CLI, Native TCP/TLS protocol (port 24700), HTTP SQL API (port 24702), or Browser Playground (/play). Use when connecting Go, JS/TS, Rust, or Java services, configuring SQL IDEs, writing coordinatordb:// connection strings, curl HTTP queries, streaming batch inserts, or CLI pipelines.
license: Elastic-2.0
metadata:
  author: coordinatordb
  version: "0.1.3"
---

# CoordinatorDB Clients & Interfaces

CoordinatorDB ships as one binary (`coordinator-db`) serving Native TCP/TLS, HTTP, CLI, and Browser Playground with the exact same SQL dialect and `.cdb` storage format, plus official Go, JavaScript / TypeScript, Rust, and JDBC clients over HTTP/HTTPS.

## Choosing an Interface

| Interface | Default Bind / Transport | Session State | Auth (`users.xml`) | Default Output |
| --- | --- | --- | --- | --- |
| **Go Client (`coordinatordb-go`)** | HTTP/HTTPS (`127.0.0.1:24702`) | Stateless or stateful (`Session`, `Tx`) | HTTP Basic | `tsv_with_column_names_and_types` |
| **JS / TS Client (`@coordinatordb/client`)** | HTTP/HTTPS (`127.0.0.1:24702`) | Stateless or stateful (`newSession`, `tx`) | HTTP Basic | `tsv_with_column_names_and_types` |
| **Rust Client (`coordinatordb`)** | HTTP/HTTPS (`127.0.0.1:24702`) | Stateless or stateful (`new_session`, `tx`) | HTTP Basic | `tsv_with_column_names_and_types` |
| **JDBC Driver (`coordinatordb-jdbc`)** | HTTP/HTTPS (`127.0.0.1:24702`) | Stateless or stateful (`setAutoCommit(false)`) | HTTP Basic | `tsv_with_column_names_and_types` |
| **Native TCP / CLI** | `127.0.0.1:24700` (built-in TLS) | Stateful (`USE`, `SET`, temp tables, `PREPARE`, tx) | Native `HELLO` credentials | `table` (TTY), `tsv` (batch) |
| **HTTP SQL API** | `127.0.0.1:24702` (**loopback only**) | Stateless (or stateful with `session_id`) | HTTP Basic (except `/ping`, `OPTIONS /`) | `tsv` |
| **Browser Playground** | `http://127.0.0.1:24702/play` | Stateful per tab (30-min timeout) | HTTP Basic + `HttpOnly` cookie | `table` |

## Key Connection Rules

1. **Use the official Go client for Go 1.21+ services**: install `go get github.com/coordinatordb/coordinatordb-go`. Prefer `coordinatordb.Open(&coordinatordb.Options{...})`, `QueryAll[T]`/`QueryOne[T]`, `PrepareBatch`, `Export`/`InsertReader`, `Tx`, or `github.com/coordinatordb/coordinatordb-go/stdlib` for `database/sql`.
2. **Use the official JavaScript / TypeScript client for Node.js, browsers, and edge**: install `npm install github:coordinatordb/coordinatordb-js` (`@coordinatordb/client` for Node.js 18+ or `@coordinatordb/client/web` for browsers, Cloudflare Workers, Bun, and Deno). Prefer `open(...)` / `openDSN(...)`, `queryAll<T>()`, `prepareBatch()`, `exportBytes()`/`insertStream()`, `newSession()`, and `tx()`.
3. **Use the official Rust client for async Rust services**: install `cargo add --git https://github.com/coordinatordb/coordinatordb-rs`. Prefer `Client::open(...)` / `Client::open_dsn(...)`, `query_with()`, `prepare_batch()`, `export_bytes()`/`insert_stream()`, `new_session()`, and `tx()`.
4. **Use the official JDBC driver for Java 11+ & SQL IDEs**: download `coordinatordb-jdbc.jar` from `https://github.com/coordinatordb/coordinatordb-jdbc/releases/latest` (`com.coordinatordb.jdbc.CoordinatorDriver`, URL `jdbc:coordinatordb://127.0.0.1:24702/default`).
5. **Native URI format**: `coordinatordb://[user[:password]@]host[:port][/database][?tls=true[&tls_ca=PATH]]` (defaults to `coordinatordb://default@127.0.0.1:24700/default`). `tls=false` is rejected; `tls_ca` requires `tls=true`. Percent-encode `@` (`%40`) and spaces (`%20`).
6. **HTTP binds loopback interfaces only** (any loopback IP such as `127.0.0.1`, `::1`, or `localhost`). Put a TLS reverse proxy (nginx/Caddy) in front for remote access (see `coordinatordb-ops`).
7. **HTTP query params**: `query`, `database`, `param_<name>` (`\N` binds `NULL` when coerced to a `Nullable(...)` typed placeholder such as `{x:Nullable(Int64)}`; untyped `:name`/`@name` params receive literal `\N`), plus stateful session params (`session_id`, `session_timeout`, `session_check`, `session_close`). Unknown or repeated params return `400`. `GET /?query=...` is strictly read-only (`403 READ_ONLY` on writes).
8. **Never open the same `<data_dir>` from two processes**: `system-head.cdb` holds an exclusive OS `flock` (`DATABASE_IN_USE` `3002`). Run a single `coordinator-db serve` process and connect multiple clients over Native TCP or HTTP.

## Quick Reference Router

| Task | Reference |
| --- | --- |
| Go client (`coordinatordb-go` native & `database/sql`) and JDBC driver (`coordinatordb-jdbc`, DataGrip, DBeaver, Spark) | [references/go-and-jdbc.md](references/go-and-jdbc.md) |
| JavaScript / TypeScript client (`@coordinatordb/client`) and Rust client (`coordinatordb`) | [references/js-and-rust.md](references/js-and-rust.md) |
| CLI subcommands, flags, console commands (`\G`, `import`), output formats, HTTP API endpoints/status codes, Playground routes, Wire Protocol v20 | [references/cli-http-playground.md](references/cli-http-playground.md) |
