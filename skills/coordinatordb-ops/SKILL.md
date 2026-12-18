---
name: coordinatordb-ops
description: "Configure and operate CoordinatorDB in production: config.xml, users.xml RBAC, native TCP TLS, nginx reverse proxy for HTTP/Playground, AWS S3 / Cloudflare R2 tiered storage and local LRU block cache, equal-peer clusters with embedded Raft metastore, replication, distributed 2PC transactions, offline backups, and PITR recovery. Use when editing config.xml or users.xml, setting up S3/R2 disks or connections, deploying multi-node clusters, running SYSTEM commands, or diagnosing 3002/3003/5002/5009-5012 errors."
license: Elastic-2.0
metadata:
  author: coordinatordb
  version: "0.1.0"
---

# CoordinatorDB Production Operations, Cloud Storage & Clustering

## Strict Configuration Rules

1. **`config.xml` and `users.xml` are strictly validated at startup.** Any unknown tag, repeated tag, XML attribute, DTD, or invalid value aborts startup with `CONFIGURATION_ERROR` (`5002`) showing `file:line:col`. Relative paths resolve against `config.xml`'s directory. Changes require a restart.
2. **All 12 top-level sections under `<coordinator>`**: `<storage>`, `<connections>`, `<native>`, `<http>`, `<security>`, `<limits>`, `<cache>`, `<background>`, `<metrics>`, `<client_history>`, `<cluster>`, `<logger>`.
3. **Fail-closed RBAC**: once `users.xml` defines any user, all TCP, HTTP (except `/ping` and `OPTIONS /`), and Playground requests require authentication. Passwords are 64-char **lowercase** SHA-256 hex. `<admin>true</admin>` and `<roles>` are mutually exclusive.
4. **Loopback-only HTTP**: `<http><host>` must resolve to a loopback IP (such as `127.0.0.1`, `::1`, or `localhost`). Terminate TLS with nginx or another reverse proxy for remote HTTP/Playground access; use built-in `<native><tls>` for port `24700`.
5. **Single-owner lock (`DATABASE_IN_USE` `3002`)**: `system-head.cdb` holds an exclusive OS `flock`. Stop the running server before offline `backup`/`restore`, and **never delete `system-head.cdb`**.

## Quick Reference Router

| Task | Reference |
| --- | --- |
| AWS S3 / Cloudflare R2 `<disks>`, `<volumes>`, `<policies>`, NVMe LRU `<cache>`, hot→cold spillover, `shared_bucket` zero-copy replication, external `<connections>` | [references/cloud-storage-s3-r2.md](references/cloud-storage-s3-r2.md) |
| Equal-peer `<cluster>` XML, embedded Raft `<consensus>`, primary/replica replication, distributed DAG & 2PC transactions, all `SYSTEM` commands, failover | [references/cluster-and-raft.md](references/cluster-and-raft.md) |
| `users.xml` RBAC (10 privileges), Native TLS, nginx HTTPS + Playground WebSocket proxy, `.cdb` disk layout, offline `backup` & PITR `restore --at` | [references/security-and-backups.md](references/security-and-backups.md) |
