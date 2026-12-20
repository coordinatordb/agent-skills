---
name: coordinatordb-clients
description: Connect to and integrate with CoordinatorDB using the official Go client (coordinatordb-go, native & database/sql), JDBC driver (coordinatordb-jdbc for Java, DataGrip, DBeaver, Spark), coordinator-db CLI, Native TCP/TLS protocol (port 24700), HTTP SQL API (port 24702), or Browser Playground (/play). Use when connecting Go or Java services, configuring SQL IDEs, writing coordinatordb:// connection strings, curl HTTP queries, streaming batch inserts, or CLI pipelines.
license: Elastic-2.0
metadata:
  author: coordinatordb
  version: "0.1.2"
---

# CoordinatorDB Clients & Interfaces

CoordinatorDB ships as one binary (`coordinator-db`) serving Native TCP/TLS, HTTP, CLI, and Browser Playground with the exact same SQL dialect and `.cdb` storage format, plus official zero-dependency Go and JDBC clients over HTTP/HTTPS.

## Choosing an Interface

| Interface | Default Bind / Transport | Session State | Auth (`users.xml`) | Default Output |
| --- | --- | --- | --- | --- |
| **Go Client (`coordinatordb-go`)** | HTTP/HTTPS (`127.0.0.1:24702`) | Stateless (`USE` tracked in `database/sql`) | HTTP Basic | `tsv_with_column_names_and_types` |
| **JDBC Driver (`coordinatordb-jdbc`)** | HTTP/HTTPS (`127.0.0.1:24702`) | Stateless (`USE` tracked) | HTTP Basic | `tsv_with_column_names_and_types` |
| **Native TCP / CLI** | `127.0.0.1:24700` (built-in TLS) | Stateful (`USE`, `SET`, temp tables, `PREPARE`, tx) | Native `HELLO` credentials | `table` (TTY), `tsv` (batch) |
| **HTTP SQL API** | `127.0.0.1:24702` (**loopback only**) | Stateless (or stateful with `session_id`) | HTTP Basic (except `/ping`, `OPTIONS /`) | `tsv` |
| **Browser Playground** | `http://127.0.0.1:24702/play` | Stateful per tab (30-min timeout) | HTTP Basic + `HttpOnly` cookie | `table` |

## Key Connection Rules

1. **Use the official Go client for Go 1.21+ services**: install `go get github.com/coordinatordb/coordinatordb-go` instead of writing ad-hoc `net/http` wrappers. Prefer `coordinatordb.Open(&coordinatordb.Options{...})`, `QueryAll[T]`/`QueryOne[T]`, `PrepareBatch` (streaming O(1)-memory inserts), `Export`/`InsertReader`, or `github.com/coordinatordb/coordinatordb-go/stdlib` for `database/sql`.
2. **Use the official JDBC driver for Java 11+ & SQL IDEs**: download `coordinatordb-jdbc.jar` from `https://github.com/coordinatordb/coordinatordb-jdbc/releases/latest` (`com.coordinatordb.jdbc.CoordinatorDriver`, URL `jdbc:coordinatordb://127.0.0.1:24702/default`).
3. **Native URI format**: `coordinatordb://[user[:password]@]host[:port][/database][?tls=true[&tls_ca=PATH]]` (defaults to `coordinatordb://default@127.0.0.1:24700/default`). `tls=false` is rejected; `tls_ca` requires `tls=true`. Percent-encode `@` (`%40`) and spaces (`%20`).
4. **HTTP binds loopback interfaces only** (any loopback IP such as `127.0.0.1`, `::1`, or `localhost`). Put a TLS reverse proxy (nginx/Caddy) in front for remote access (see `coordinatordb-ops`).
5. **HTTP query params**: `query`, `database`, `param_<name>` (`\N` binds `NULL` when coerced to a `Nullable(...)` typed placeholder such as `{x:Nullable(Int64)}`; untyped or non-nullable params receive literal `\N`), plus stateful session params (`session_id`, `session_timeout`, `session_check`, `session_close`). Unknown or repeated params return `400`. `GET /?query=...` is strictly read-only (`403 READ_ONLY` on writes).
6. **Never open the same `<data_dir>` from two processes**: `system-head.cdb` holds an exclusive OS `flock` (`DATABASE_IN_USE` `3002`). Run a single `coordinator-db serve` process and connect multiple clients over Native TCP or HTTP.

## Quick Reference Router

| Task | Reference |
| --- | --- |
| Go client (`coordinatordb-go` native & `database/sql`) and JDBC driver (`coordinatordb-jdbc`, DataGrip, DBeaver, Spark) | [references/go-and-jdbc.md](references/go-and-jdbc.md) |
| CLI subcommands, flags, console commands (`\G`, `import`), 19 output formats, HTTP API endpoints/status codes, Playground routes, Wire Protocol v20 | [references/cli-http-playground.md](references/cli-http-playground.md) |
