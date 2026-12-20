# Official Go Client & JDBC Driver

Both official language clients talk to CoordinatorDB over its HTTP SQL API (`127.0.0.1:24702` by default, or HTTPS behind a reverse proxy) and have **zero external runtime dependencies**.

## 1. Go Client (`coordinatordb-go`)

- **Repository**: `https://github.com/coordinatordb/coordinatordb-go`
- **Docs**: `https://coordinatordb.com/docs/clients/go`
- **Requirements**: Go 1.21+, zero external dependencies.

### Install

```bash
go get github.com/coordinatordb/coordinatordb-go
```

### Native Client (`coordinatordb.Client`)

Prefer the native client for typed `Options`, Go generics (`QueryAll[T]`, `QueryOne[T]`), O(1)-memory row streaming, `PrepareBatch` streaming inserts, direct 19-format `Export`/`InsertReader`, and structured `*coordinatordb.Error` matching via `errors.Is(err, coordinatordb.ErrCode*)`:

```go
package main

import (
	"context"
	"time"

	"github.com/coordinatordb/coordinatordb-go"
)

type Summary struct {
	Kind  string                `cdb:"kind"`
	Rows  uint64                `cdb:"rows"`
	Total coordinatordb.Decimal `cdb:"total"`
}

func example(ctx context.Context) error {
	client, err := coordinatordb.Open(&coordinatordb.Options{
		Addr:           "127.0.0.1:24702",
		Database:       "default",
		Auth:           coordinatordb.Auth{Username: "analyst", Password: "secret"},
		ConnectTimeout: 5 * time.Second,
		QueryTimeout:   30 * time.Second,
	})
	if err != nil {
		return err
	}
	defer client.Close()

	// Typed generic query with named bind parameter and read-only HTTP GET
	_, err = coordinatordb.QueryAll[Summary](ctx, client,
		`SELECT kind, count() AS rows, sum(amount) AS total
		 FROM events
		 WHERE amount >= {min:Decimal(12, 2)}
		 GROUP BY kind`,
		coordinatordb.WithParam("min", coordinatordb.MustDecimal("10.00")),
		coordinatordb.WithReadOnly(),
	)
	if err != nil {
		return err
	}

	// Streaming O(1)-memory batch insert (avoids TOO_MANY_PARTS on MergeColumns)
	batch, err := client.PrepareBatch(ctx,
		"INSERT INTO events (id, kind, amount)",
		coordinatordb.WithBatchSize(10_000),
	)
	if err != nil {
		return err
	}
	defer batch.Abort()

	if err := batch.Append(uint64(1), "purchase", coordinatordb.MustDecimal("19.99")); err != nil {
		return err
	}
	return batch.Send()
}
```

### DSN Format & Key Options

```text
coordinatordb://[user[:password]@]host[:port][/database][?key=value&...]
http://[user[:password]@]host[:port][/database][?key=value&...]
https://[user[:password]@]host[:port][/database][?key=value&...]
```

- `coordinatordb://` and `http://` default to port `24702` and database `default`; `https://` enables TLS on port `443`.
- Custom types: `coordinatordb.Decimal` (exact precision incl. `Decimal(38, 10)`), `coordinatordb.BigInt` (`Int128`–`UInt256`), `coordinatordb.UUID`, `coordinatordb.Date`, and `coordinatordb.Null[T]`.
- Streaming format I/O: `client.Export(ctx, sql, coordinatordb.FormatParquet, writer)` and `client.InsertReader(ctx, "INSERT INTO events", coordinatordb.FormatJSONLines, reader)`.
- Transactions: `client.Tx(ctx, func(tx *coordinatordb.Tx) error { ... })` supports `Savepoint`, `RollbackTo`, and `ReleaseSavepoint`.

### Standard `database/sql` Driver (`coordinatordb/stdlib`)

Importing `github.com/coordinatordb/coordinatordb-go` or `github.com/coordinatordb/coordinatordb-go/stdlib` registers driver `"coordinatordb"`:

```go
db, err := stdlib.OpenDB(&coordinatordb.Options{
	Addr:     "127.0.0.1:24702",
	Database: "analytics",
	Auth:     coordinatordb.Auth{Username: "analyst", Password: "secret"},
})
// Or: db, err := sql.Open("coordinatordb", "coordinatordb://analyst:secret@127.0.0.1:24702/analytics")
```

Supports positional `?` and `sql.Named` parameters, `ColumnTypes()`, `USE <database>` tracking, and `BeginTx`.

## 2. JDBC Driver (`coordinatordb-jdbc`)

- **Repository**: `https://github.com/coordinatordb/coordinatordb-jdbc`
- **Docs**: `https://coordinatordb.com/docs/clients/jdbc` and `https://coordinatordb.com/docs/clients/sql-ides`
- **Requirements**: Java 11+, single zero-dependency JAR (`coordinatordb-jdbc.jar` from GitHub Releases).
- **Driver class**: `com.coordinatordb.jdbc.CoordinatorDriver` (auto-discovered via `DriverManager`).
- **URL format**:
  - `jdbc:coordinatordb://[user[:password]@]host[:port][/database][?key=value&...]`
  - `jdbc:coordinatordb:https://host[:port][/database][?key=value&...]`
- Works with Java/Kotlin/Scala apps, **JetBrains DataGrip**, **DBeaver**, **Apache Spark**, **Metabase**, and **Tableau**.
