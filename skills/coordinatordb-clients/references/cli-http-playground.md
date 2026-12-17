# CLI, HTTP API, Browser Playground & Native Wire Protocol

## 1. `coordinator-db` CLI

### Subcommands
```bash
coordinator-db init [--path DIRECTORY] [--force]
coordinator-db serve [--addr HOST:PORT] [--path PATH] [--config PATH]
coordinator-db backup [--path PATH] [--config PATH] --to DIRECTORY
coordinator-db restore --from DIRECTORY [--path PATH] [--config PATH] [--journal DIRECTORY] [--at TIME]
coordinator-db client [--tcp] [CONNECTION_STRING] [--ask-password] [client options]
coordinator-db [--tcp] [CONNECTION_STRING] [--query SQL | --queries-file PATH | SQL] [client options]
```

### Common Client Flags & Examples
- `--ask-password`: prompts on `/dev/tty` without echo.
- `-q` / `--query SQL` (repeatable; mutually exclusive with `--queries-file` / positional SQL), `--queries-file PATH` (repeatable).
- `-m` / `--multiline`: wait for `;`, `\G`, or `\G;`.
- `--format NAME` / `--output-format NAME`, `--vertical` (`one_field_per_line`), `--interactive` (batch then REPL), `--ignore-error` (continue batch, exit `0`).
- Dynamic setting flags: pass any of the 39 query settings as `--<setting_name> <value>` (e.g., `--max_workers 4`, `--xlsx_sheet Sales`).
- Environment variable `COORDINATOR_CLIENT_AGENT` is sent in `HELLO` and recorded in `system.running_queries.invoking_agent`.
- Exit codes: `0` on success (or `--ignore-error`), `1` on invalid flags, connection/auth failure, or first unignored batch error.

```bash
# Connect with TLS and custom CA
coordinator-db client 'coordinatordb://analyst@db.example.com:24700/analytics?tls=true&tls_ca=./ca.pem' --ask-password

# Stream Parquet from stdin into a table
cat events.parquet | coordinator-db --query "INSERT INTO events FORMAT parquet"

# Export query to Parquet file
coordinator-db --query "SELECT id, amount FROM orders" --format parquet > orders.parquet
```

### Console Commands & Output Format Precedence
- Interactive console commands: `help [TOPIC]`, `exit`, `import <upload_id>` (case-insensitive; imports Playground upload), and `\G` / `\G;` (**case-sensitive uppercase only**, vertical `one_field_per_line`, cannot combine with `FORMAT`).
- Format precedence: `\G` > SQL `FORMAT` > `--format`/`--vertical` > mode default (`table` interactive, `tsv` batch).
- **TTY-safe formats (4)**: `table`, `tsv`, `one_field_per_line`, `json_lines`.
- **Pipe / file-redirect only (15)**: `tsv_with_column_names`, `tsv_with_column_names_and_types`, `csv`, `csv_with_column_names`, `csv_with_column_names_and_types`, `parquet`, `arrow_file`, `arrow_stream`, `binary_rows_with_column_names`, `binary_rows_with_column_names_and_types`, `binary_column_blocks`, `numpy`, `message_pack`, `protobuf`, `xlsx`.

## 2. HTTP SQL API (`127.0.0.1:24702`)

### Endpoints
- `GET /ping` — no auth; `200 OK`, body `Ok.\n`.
- `OPTIONS /` — no auth; `204 No Content` CORS preflight.
- `GET /` (no `query`) — requires auth when `users.xml` has users; `200 OK`, `Ok.\n`.
- `GET /?query=...` — **read-only** (non-empty body -> `400`; write/DDL -> `403 READ_ONLY`).
- `POST /` — SQL in request body, OR `?query=INSERT+INTO+t+FORMAT+<fmt>` with data streamed in body.

### Parameters & Examples
Only `query`, `database` (default `default`), and `param_<name>` (`\N` binds `NULL` for `Nullable(...)` typed placeholders like `{x:Nullable(Int64)}`; untyped/non-nullable params keep literal `\N`) are accepted; unknown/repeated params return `400`. Responses stream in 64 KiB chunks. Transactions work only when `BEGIN; ...; COMMIT;` completes inside a single `POST`. `PREPARE`, `EXECUTE`, and `DEALLOCATE` are rejected (`400`).

```bash
# Parameterized read returning JSON Lines
curl -sS -u analyst:secret --get 'http://127.0.0.1:24702/' \
  --data-urlencode 'database=analytics' \
  --data-urlencode 'param_min=100' \
  --data-urlencode 'query=SELECT id, amount FROM orders WHERE amount >= {min:Int64} ORDER BY id FORMAT json_lines'

# Streaming bulk INSERT over HTTP POST
curl -sS -u writer:secret -X POST --data-binary @orders.jsonl \
  'http://127.0.0.1:24702/?query=INSERT+INTO+orders+FORMAT+json_lines'
```

### HTTP Status Mapping
- `200` / `204`: OK / CORS preflight
- `400`: invalid params, SQL/format error, default client error
- `401`: `AUTHENTICATION_REQUIRED` / `AUTHENTICATION_FAILED` (`WWW-Authenticate: Basic realm="CoordinatorDB"`)
- `403`: `ACCESS_DENIED` / `READ_ONLY`
- `409`: `TRANSACTION_CONFLICT`
- `500`: `IO_ERROR` / `INTERNAL_ERROR`
- `503`: `TOO_MANY_CONNECTIONS` / `TOO_MANY_QUERIES`
- `504`: `TIMEOUT_EXCEEDED`

Error body (`text/plain; charset=utf-8`): `CoordinatorDB::Exception [code=<N> name=<NAME>]: <message>`.

## 3. Browser Playground (`/play`)

- Enabled by default when `<http>` is enabled (`<http><playground><enabled>true</enabled><max_upload_size>1G</max_upload_size></playground></http>`).
- Routes: `GET /play`, `POST /play/session` (reattach via `x-coordinatordb-session`), `DELETE /play/session/{id}`, WebSocket `GET /play/session/{id}/terminal` (binary frames = terminal I/O, text `resize:<cols>:<rows>`), and file upload routes `/play/files`.
- Auth uses HTTP Basic plus `HttpOnly; SameSite=Strict` cookie `coordinatordb_playground` verified on the WebSocket upgrade.
- Drag-and-drop import formats: `.csv`, `.tsv`/`.tab`, `.json`/`.jsonl`/`.ndjson`, `.parquet`, `.arrow`, `.arrowstream`, `.msgpk`/`.msgpack`, `.npy`.

## 4. Native Binary Wire Protocol (`:24700`, `PROTOCOL_VERSION = 20`)

- Frame format: `[u32 BE length][1-byte kind/status + payload]`. `HELLO` max = `64 KiB`; regular frame cap = `<native><max_message_size>` (default `16 MiB`). TLS handshake completes before `HELLO` when `<native><tls><enabled>true</enabled></tls></native>`.
- `HELLO` flags: `0x01` `HELLO_FLAG_LOCAL_ONLY` (inter-shard), `0x02` `HELLO_FLAG_REPLICATION`, `0x04` `HELLO_FLAG_METASTORE` (Raft RPC).
- Response status bytes: `0` `STATUS_OK`, `1` `STATUS_ERROR` (`u16 BE ErrorCode` + UTF-8 message), `2` `STATUS_STREAM_HEADER`, `3` `STATUS_STREAM_BATCH` (RowBinary), `4` `STATUS_STREAM_END`, `5` `STATUS_STREAM_BLOCK` (CRC32C + `lz4`/`zstd`/`none` columnar block).
