# Embedded Rust API (`coordinator` Crate)

The `coordinator` crate embeds the full CoordinatorDB SQL engine in-process with zero network overhead over persistent `.cdb` files or isolated in-memory databases.

## Key Re-Exports (`coordinator::*`)

- **Core**: `Connection` (`Send`), `EngineConfig`, `ClientHistoryConfig`, `ServerContext`, `QueryResult` (`columns`, `types`, `rows`), `Row`, `Value`, `DataType`, `BitmapValue`
- **Streaming**: `QueryStream`, `StreamMetadata` (`columns`, `types`, `output_format`, `format_options`), `StreamBatch` (`first_row`, `rows`), `StreamBlock` (`first_row`, `block`)
- **Parameters & Control**: `QueryParams`, `ParamValue`, `QueryId`, `QueryCancellation`, `ClientInfo`, `Privilege`, `SelectAccess`, `FormatOptions`, `ParquetCompression`, `ArrowCompression`
- **Errors**: `Error`, `ErrorCode`, `ErrorCategory`, `Result`
- *Note*: helper types `Setting` (`coordinator_sql::Setting` / `coordinator_engine::Setting`), `StorageConfig` (`coordinator_files::StorageConfig`), and `Block` (`coordinator_columns::Block`, field `StreamBlock.block`) live in their respective sub-crates rather than `coordinator::*`.

## `EngineConfig` Defaults

| Field | Default |
| --- | --- |
| `background_threads` / `background_tasks_per_thread` | `16` / `2` |
| `part_cache_bytes` / `uncompressed_cache_bytes` | `64 MiB` / `0` |
| `max_server_memory` / `max_query_time` | `0` / `0` (unlimited; `max_server_memory` is process-wide `OnceLock`) |
| `max_sort_memory` / `max_group_by_memory` | `0` / `0` (in-memory only) |
| `max_segment_size` | `1 GiB` |
| `storage` / `recovery_journal` / `client_history` / `block_private_url_networks` | `StorageConfig::default()` / `None` / `ClientHistoryConfig::default()` / `false` |

## Core `Connection` Methods

- **Open & share across threads** (never call `Connection::open` twice on the same directory; `max_server_memory` is locked once per process by the first `Connection::open*` call, so opening with a different `max_server_memory` later fails with `CONFIGURATION_ERROR` `5002`):
  - `Connection::open(&Path)`
  - `Connection::open_in_memory()` *(uses `EngineConfig::default()`, i.e. `max_server_memory = 0`)*
  - `Connection::open_with_config(&Path, EngineConfig)`
  - `conn.server_context() -> Result<ServerContext>` + `Connection::open_with_context(&ServerContext)`
  - `conn.open_sibling() -> Result<Connection>`
- **Execute & query**:
  - `execute(&str)`, `query(&str)`, `query_with_settings(&str, &[Setting])`
  - `query_with_params(&str, &[Value])`, `query_with_named_params(&str, &[(&str, Value)])`, `query_with_query_params(&str, &QueryParams, &[Setting])`
- **Prepared statements**:
  - `prepare(name, sql)`, `prepare_typed(name, &[DataType], sql)`
  - `execute_prepared(name, &[Value])`, `execute_prepared_params(name, &QueryParams)`
  - `deallocate(name)`, `deallocate_all()`
- **Streaming reads** (`Box<dyn QueryStream + '_>`):
  - `query_stream(sql)`, `query_stream_readonly(sql)`, `query_stream_with_settings(sql, &[Setting])`
  - `query_stream_with_params(sql, &[Value])`, `query_stream_with_named_params(sql, &[(&str, Value)])`, `query_stream_with_query_params(sql, &QueryParams)` *(2 args — no `&[Setting]`)*
  - Call `.metadata()`, `.next_batch()?` (rows), or `.next_block_batch()?` (columnar `Block` with `.rows()`).
- **Streaming writes**:
  - `query_batch_bytes_with_settings(prefix, format, data, settings, finish)`
  - `query_batch_records_with_settings(prefix, format, records, settings, finish)`
  - `finish_batch()`, `abort_batch()`
- **Session & cancellation**:
  - `cancel_query(QueryId) -> bool`, `current_database() -> &str`, `in_transaction() -> bool`, `is_tx_aborted() -> bool`

## Complete Idiomatic Rust Example

```rust
use std::path::Path;
use coordinator::{Connection, DataType, EngineConfig, ErrorCode, Value};

fn main() -> coordinator::Result<()> {
    // Persistent database with memory limit and disk spilling.
    // Note: max_server_memory is a process-wide OnceLock set by the first open* call,
    // so do not mix open_in_memory() (max_server_memory = 0) with a non-zero limit in the same process.
    let mut cfg = EngineConfig::default();
    cfg.max_server_memory = 2 * 1024 * 1024 * 1024;
    cfg.max_sort_memory = 256 * 1024 * 1024;
    cfg.max_group_by_memory = 256 * 1024 * 1024;

    let mut db = Connection::open_with_config(Path::new("./app-data"), cfg)?;
    db.execute(
        "CREATE TABLE IF NOT EXISTS users (id Int64, name String) ORDER BY id;
         INSERT INTO users VALUES (1, 'Ada'), (2, 'Grace');",
    )?;

    // Share one catalog/FileStore across worker threads via ServerContext
    let ctx = db.server_context()?;
    let mut worker = Connection::open_with_context(&ctx)?;

    // Positional and named bind parameters
    let r1 = worker.query_with_params("SELECT name FROM users WHERE id = $1", &[Value::Int64(1)])?;
    let r2 = worker.query_with_named_params(
        "SELECT name FROM users WHERE id = :id",
        &[("id", Value::Int64(2))],
    )?;
    assert!(!r1.rows.is_empty());
    assert!(!r2.rows.is_empty());

    // Typed prepared statement
    db.prepare_typed("get_user", &[DataType::Int64], "SELECT name FROM users WHERE id = $1")?;
    let _ = db.execute_prepared("get_user", &[Value::Int64(1)])?;
    db.deallocate("get_user")?;

    // Streaming read without buffering the full result set
    // Scope or drop `stream` before reusing `db` because QueryStream borrows `&mut db`.
    {
        let mut stream = db.query_stream("SELECT id, name FROM users ORDER BY id")?;
        while let Some(block) = stream.next_block_batch()? {
            let _rows = block.block.rows();
        }
    }

    // Match structured ErrorCode (never parse error strings)
    let err = db.query("SELECT * FROM missing_table").unwrap_err();
    assert_eq!(err.error_code(), ErrorCode::UnknownTable);
    Ok(())
}

// For isolated ephemeral tests/workloads without a custom max_server_memory:
// let mut mem = Connection::open_in_memory()?;
```
