# Security (`users.xml` RBAC), TLS, Reverse Proxy, Disk Layout & Backup/PITR

## 1. `users.xml` RBAC & Authentication

- Shared across Native TCP, HTTP, and Playground; read once at startup (restart server after edits).
- Without defined users, anonymous `default` has full access. Once any user is defined, all TCP and HTTP routes (except `/ping` and `OPTIONS /`) require auth.
- Passwords are **64-character lowercase SHA-256 hex** (`printf '%s' 'your-password' | shasum -a 256`).
- **Fail-closed**: a user without `<admin>true</admin>` or `<roles>` has zero object grants. `<admin>true</admin>` and `<roles>` are **mutually exclusive** (`CONFIGURATION_ERROR` `5002`).
- **10 Privilege Tags**: `<select>` (`<table>`, `<dictionary>`), `<insert>`, `<update>`, `<delete>` (includes `TRUNCATE`), `<create>` (includes `RENAME` target), `<drop>`, `<change>` (`CHANGE TABLE`, `CHANGE SEQUENCE`, `RENAME` source), `<optimize>`, `<execute>` (`<procedure>db.name|db.*|*.*</procedure>`, `<table>...</table>`, or `true`/`false`, plus `DO` blocks), `<system>` (`true`/`false` inside `<role>`: `SYSTEM`, `KILL MUTATION`, `file()`, `url()`, `filesystem()`, `s3()`, `r2()`, `s3Cluster()`, `r2Cluster()`).
- Wildcards: `db.table`, `db.*`, `*.*` (`*.table` is rejected).
- `system.running_queries`, `system.transactions`, and `system.client_connections` filter to the caller unless `<system>true</system>`. `system.client_history` requires `<system>true</system>` or explicit `<select><table>system.client_history</table></select>`.

```xml
<coordinator>
  <roles>
    <role>
      <name>analyst</name>
      <select>
        <table>default.events</table>
        <table>analytics.*</table>
        <dictionary>default.countries</dictionary>
      </select>
    </role>
    <role>
      <name>operator</name>
      <optimize><table>*.*</table></optimize>
      <system>true</system>
    </role>
  </roles>
  <users>
    <user>
      <name>default</name>
      <password_sha256>9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08</password_sha256>
      <admin>true</admin>
    </user>
    <user>
      <name>alice@corp.com</name>
      <password_sha256>9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08</password_sha256>
      <roles>
        <role>analyst</role>
      </roles>
    </user>
  </users>
</coordinator>
```

Enable JSON Lines audit logging (records auth/query metadata without passwords or SQL text) in `config.xml`:
```xml
<security>
  <users_file>users.xml</users_file>
  <audit_log>/var/log/coordinatordb/audit.jsonl</audit_log>
</security>
```

## 2. Native TCP TLS & nginx Reverse Proxy for HTTP / Playground

### Native TCP TLS (`config.xml`)
```xml
<native>
  <host>0.0.0.0</host>
  <port>24700</port>
  <max_message_size>16M</max_message_size>
  <tls>
    <enabled>true</enabled>
    <certificate>/etc/coordinatordb/certs/server-cert.pem</certificate>
    <private_key>/etc/coordinatordb/certs/server-key.pem</private_key>
  </tls>
</native>
```

### nginx HTTPS Reverse Proxy for Loopback HTTP `:24702` + Playground WebSocket
```nginx
server {
    listen 443 ssl http2;
    server_name db.example.com;

    ssl_certificate     /etc/letsencrypt/live/db.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/db.example.com/privkey.pem;

    client_max_body_size 1g;
    proxy_buffering off;
    proxy_request_buffering off;
    proxy_http_version 1.1;
    proxy_read_timeout 3600s;

    location ~ ^/play/session/[^/]+/terminal$ {
        proxy_pass http://127.0.0.1:24702;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

    location / {
        proxy_pass http://127.0.0.1:24702;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

## 3. On-Disk Files, Offline Backups & Point-in-Time Recovery (PITR)

- **Container layout** under `<data_dir>`:
  - `<db>-head.cdb`: A/B CRC32C superblocks, checkpoint index, WAL, SQL catalog metadata. `system-head.cdb` holds an exclusive OS `flock` (`DATABASE_IN_USE` `3002` if a second process opens the directory — **never delete `system-head.cdb`**).
  - `<db>-data-N.cdb`: lazy data segments rolling at `<storage><max_segment_size>` (default `1G`).
  - `metastore/`, `replication/`, `user_files/` (root for `file()` and Protobuf schemas).
  - `$TMPDIR/coordinatordb-tmp-<hash>/`: automatic `ORDER BY` / `GROUP BY` disk spills (`$TMPDIR/cdb-shuffle-*.spill` for distributed cluster shuffle spills).

- **Enable PITR Recovery Journal** in `config.xml` (writes under `<recovery_journal>/recovery/groups/`):
  ```xml
  <storage>
    <data_dir>/var/lib/coordinatordb/data</data_dir>
    <recovery_journal>/var/lib/coordinatordb/recovery_journal</recovery_journal>
  </storage>
  ```

- **Offline Backup & Restore** (stop `coordinator-db serve` cleanly first; `--to` must not exist; symlinks rejected; restore auto-verifies by opening the restored DB once):
  ```bash
  # Backup single-disk or multi-disk config
  coordinator-db backup --path /var/lib/coordinatordb/data --to /backups/2026-12-14
  coordinator-db backup --config /etc/coordinatordb/config.xml --to /backups/2026-12-14

  # Plain restore
  coordinator-db restore --from /backups/2026-12-14 --path /var/lib/coordinatordb/restored

  # Point-in-Time Recovery (--at accepts RFC 3339 timestamp or Unix nanoseconds; omit --at to replay to latest)
  coordinator-db restore \
    --from /backups/2026-12-14 \
    --path /var/lib/coordinatordb/restored \
    --journal /var/lib/coordinatordb/recovery_journal/recovery \
    --at 2026-12-14T10:15:00Z
  ```
