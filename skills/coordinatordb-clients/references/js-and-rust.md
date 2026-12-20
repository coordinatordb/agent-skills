# Official JavaScript / TypeScript & Rust Clients

## 1. JavaScript / TypeScript Client (`@coordinatordb/client`)

- **Repository**: `https://github.com/coordinatordb/coordinatordb-js`
- **Docs**: `https://coordinatordb.com/docs/clients/javascript`
- **Requirements**: Node.js 18+ (`@coordinatordb/client`) or Browser / Cloudflare Workers / Edge / Bun / Deno (`@coordinatordb/client/web`). Zero runtime dependencies, dual ESM + CommonJS builds.

### Install

```bash
npm install github:coordinatordb/coordinatordb-js
```

### Usage

```ts
import { Decimal, Format, open, openDSN } from "@coordinatordb/client";
// Browser / Edge: import { open } from "@coordinatordb/client/web";

const client = open({
  addr: "127.0.0.1:24702",
  database: "default",
  auth: { username: "analyst", password: "secret" },
  connectTimeoutMs: 5_000,
  queryTimeoutMs: 30_000,
});

// Stream batch rows in O(1) memory (Format.SQLValues default)
const batch = client.prepareBatch("INSERT INTO events (id, amount)", { batchSize: 5_000 });
await batch.append(1, Decimal.parse("19.99"));
await batch.send();

// Parameterized read-only query
const rows = await client.queryAll<{ id: bigint; amount: Decimal }>(
  "SELECT id, amount FROM events WHERE amount >= {min:Decimal(12, 2)}",
  { params: { min: Decimal.parse("10.00") }, readOnly: true }
);

// Export to Parquet
const parquet = await client.exportBytes("SELECT * FROM events", Format.Parquet, { readOnly: true });

// Stateful MVCC transaction with conflict retries
await client.tx(async (tx) => {
  await tx.exec("INSERT INTO events VALUES (?, ?)", { args: [2, Decimal.parse("49.50")] });
  await tx.savepoint("sp1");
  await tx.releaseSavepoint("sp1");
}, { maxRetries: 3 });

await client.close();
```

---

## 2. Rust Client (`coordinatordb`)

- **Repository**: `https://github.com/coordinatordb/coordinatordb-rs`
- **Docs**: `https://coordinatordb.com/docs/clients/rust`
- **Stack**: `tokio`, `hyper` 1.x, `rustls` (TLS 1.2+), `#![forbid(unsafe_code)]`.

### Install

```bash
cargo add --git https://github.com/coordinatordb/coordinatordb-rs
```

### Usage

```rust
use coordinatordb::{BatchOptions, Client, Decimal, Format, QueryOptions, TxOptions, Value};

let client = Client::open_dsn("coordinatordb://analyst:secret@127.0.0.1:24702/default")?;
let ping = client.ping().await?;
println!("Ping {}: {} ({:?})", ping.endpoint, ping.message, ping.latency);

// Stream batch rows in O(1) memory (Format::SqlValues default)
let mut batch = client.prepare_batch("INSERT INTO events (id, amount)", BatchOptions::default())?;
batch.append(&[Value::Uint(1), Value::Decimal(Decimal::parse("19.99")?)]).await?;
batch.send().await?;

// Parameterized read-only query
let mut rows = client
    .query_with(
        "SELECT id, amount FROM events WHERE amount >= {min:Decimal(12, 2)}",
        QueryOptions::default().with_param("min", Decimal::parse("10.00")?).read_only(true),
    )
    .await?;
while let Some(row) = rows.next_row().await? {
    let id: u64 = row.get_by_name("id")?;
    let amount: Decimal = row.get_by_name("amount")?;
    println!("{id}: {amount}");
}

// Export to Parquet
let parquet = client
    .export_bytes("SELECT * FROM events", Format::Parquet, QueryOptions::default().read_only(true))
    .await?;

// Stateful MVCC transaction with conflict retries
client
    .tx(TxOptions { max_retries: 3, ..TxOptions::default() }, |tx| async move {
        tx.exec_with(
            "INSERT INTO events VALUES (?, ?)",
            QueryOptions::default().with_args([Value::Uint(2), Value::Decimal(Decimal::parse("49.50")?)]),
        ).await?;
        tx.savepoint("sp1").await?;
        tx.release_savepoint("sp1").await
    })
    .await?;

client.close().await?;
```
