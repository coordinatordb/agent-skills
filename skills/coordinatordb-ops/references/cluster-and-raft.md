# Clustering, Embedded Raft Metastore, Replication & 2PC Transactions

## Architecture Summary

- **Equal-peer nodes** — no separate coordinator, ZooKeeper, or etcd. Connect CLI/HTTP to any node.
- **Embedded Raft metastore** (`<data_dir>/metastore/`): shares native TCP/TLS port (`24700`), linearizes DDL with canonical UUIDs, manages dynamic node membership, drives automatic shard failover, and persists authoritative 2PC decisions. Up to `<max_voters>` (default `5`; even values are rounded down to odd, e.g., `4 -> 3`) vote; additional nodes join as non-voting learners.
- **Per-shard replication** (`<data_dir>/replication/`): checksummed WAL streams writes, updates, deletes, partition drops, truncates, and sequence advances; auto-bootstraps new or lagging replicas via snapshots. Epoch fencing (`epoch + 1` on promotion) automatically demotes returning old primaries to read-only replicas.

## Complete `<cluster>` XML Schema

```xml
<cluster>
  <self>
    <id>shard-1</id>
    <address>10.0.0.11:24700</address>
    <secret>secret-shard-1</secret>              <!-- constant-time peer auth -->
    <role>primary</role>                         <!-- primary | replica -->
    <!-- On replica nodes: <role>replica</role><replica_of>shard-1</replica_of> (no <replicas>) -->
    <weight>1</weight>
    <max_disk_usage_percent>80</max_disk_usage_percent>
    <replicas>
      <replica>
        <id>shard-1-rep-1</id>
        <address>10.0.0.21:24700</address>
        <secret>secret-shard-1-rep-1</secret>    <!-- mutually exclusive with <user>/<password> -->
        <tls>
          <enabled>true</enabled>
          <ca>certs/ca.pem</ca>
        </tls>
      </replica>
    </replicas>
  </self>

  <defaults>
    <max_disk_usage_percent>80</max_disk_usage_percent>
    <placement>most_free</placement>             <!-- most_free | fill_local_first -->
    <on_node_error>skip</on_node_error>          <!-- skip | fail (fail wraps autocommit DML in 2PC) -->
    <timeout_ms>3000</timeout_ms>
    <health_interval_ms>5000</health_interval_ms>
    <compression>lz4</compression>               <!-- lz4 | zstd | none -->
    <shuffle_broadcast_threshold_bytes>16777216</shuffle_broadcast_threshold_bytes>
    <shuffle_buffer_bytes>33554432</shuffle_buffer_bytes> <!-- spills to $TMPDIR/cdb-shuffle-*.spill -->
    <shuffle_timeout_ms>30000</shuffle_timeout_ms>
    <replication>
      <mode>semi_sync</mode>                     <!-- async (default) | semi_sync -->
      <min_sync_replicas>1</min_sync_replicas>
      <ack_level>durable</ack_level>             <!-- received | durable (default) -->
      <sync_timeout_ms>2000</sync_timeout_ms>
      <on_sync_timeout>fail</on_sync_timeout>    <!-- fail (default) | degrade_to_async -->
      <read_preference>prefer_replica</read_preference> <!-- primary_first | prefer_replica | round_robin -->
      <max_replication_lag_ms>5000</max_replication_lag_ms>
      <allow_stale_fallback>true</allow_stale_fallback>
      <max_log_bytes>2147483648</max_log_bytes>
      <log_retention_sec>86400</log_retention_sec>
      <pin_max_bytes>536870912</pin_max_bytes>
      <max_bootstrap_bytes_per_sec>104857600</max_bootstrap_bytes_per_sec>
      <max_inflight_entries>16</max_inflight_entries>
    </replication>
  </defaults>

  <consensus>
    <election_timeout_min_ms>300</election_timeout_min_ms>
    <election_timeout_max_ms>600</election_timeout_max_ms>
    <heartbeat_interval_ms>100</heartbeat_interval_ms>
    <failover_timeout_ms>5000</failover_timeout_ms>
    <max_voters>5</max_voters>
    <auto_failover>true</auto_failover>
    <snapshot_threshold_logs>1000</snapshot_threshold_logs>
    <rpc_timeout_ms>5000</rpc_timeout_ms>
  </consensus>

  <nodes>
    <node>
      <id>shard-2</id>
      <address>10.0.0.12:24700</address>
      <secret>secret-shard-2</secret>
      <tls>
        <enabled>true</enabled>
        <ca>certs/ca.pem</ca>
      </tls>
      <weight>1</weight>
      <max_disk_usage_percent>80</max_disk_usage_percent>
      <timeout_ms>3000</timeout_ms>
    </node>
  </nodes>
</cluster>
```

## Distributed Execution & Multi-Shard ACID 2PC

- **3-Tier Execution**: (1) Direct shard scatter-merge with early-cancel on `LIMIT`; (2) Multi-stage DAG (joins, `ASOF`, CTEs, views, subqueries, `ROLLUP`/`CUBE`, `COUNT(DISTINCT)`, windows+`QUALIFY`, `WITH FILL`) with `Broadcast` vs `SipHash13` `HashPartition` shuffle + disk spill; (3) Coordinator fallback (`distributed_execution_mode = 'coordinator'`). `system.*` and `TEMPORARY` tables always run locally.
- **5 Cluster Query Settings**: `distributed_execution_mode` (`'auto'`|`'dag'`|`'coordinator'`), `distributed_join_mode` (`'auto'`|`'shuffle'`|`'broadcast'`|`'coordinator'`), `distributed_group_by_mode` (`'auto'`|`'shuffle'`|`'scatter'`|`'coordinator'`), `cluster_compression` (`'lz4'`|`'zstd'`|`'none'`), `shuffle_broadcast_threshold_bytes` (`16777216`).
- **Multi-shard 2PC (`BEGIN ... COMMIT`, `SAVEPOINT`, `ROLLBACK TO`, `RELEASE`)**:
  - Lazy shard enlistment (`BEGIN` does 0 remote RPCs).
  - Fast paths: **0PC** (read-only) and **1PC** (single dirty shard) bypass Raft; 2+ dirty shards run durable prepare → Raft commit decision → idempotent commit with startup reconciliation.
  - Persistent DDL inside cluster `BEGIN` fails with `INVALID_TRANSACTION_STATE` (`1014`). Cross-shard `ON CONFLICT`, `REPLACE`, `MERGE`, and `RETURNING` fail with `UNSUPPORTED_FEATURE` (`1013`).

## Complete `SYSTEM` Commands Reference

All require `<system>true</system>` (or `<admin>true</admin>`) and cannot run inside an open transaction:

```sql
-- Dynamic cluster membership, failover & Raft leadership
SYSTEM ADD NODE 'shard-3' ADDRESS '10.0.0.13:24700' SHARD 'shard-3' ROLE PRIMARY WEIGHT 1 MAX_DISK_USAGE_PERCENT 80 TLS;
SYSTEM REMOVE NODE 'shard-3';
SYSTEM FAILOVER SHARD 'shard-1' [TO 'shard-1-rep-1'];
SYSTEM STEP DOWN METASTORE;

-- Replication
SYSTEM SYNC REPLICA;
SYSTEM PAUSE REPLICATION;
SYSTEM RESUME REPLICATION;
SYSTEM PROMOTE REPLICA; -- standalone replica without Raft

-- Merges, logs, MV refreshes, object storage cache/metadata
SYSTEM STOP MERGES [[db.]table];
SYSTEM START MERGES [[db.]table];
SYSTEM FLUSH LOGS [[db.]table];
SYSTEM PAUSE REFRESH [[db.]mv];
SYSTEM RESUME REFRESH [[db.]mv];
SYSTEM DROP FILESYSTEM CACHE ['disk_name'];
SYSTEM SYNC STORAGE METADATA ['disk_name'];
```

## Cluster Monitoring & Error Codes

```sql
SELECT * FROM system.nodes;
SELECT * FROM system.metastore;                 -- check quorum_healthy, role, leader_id
SELECT * FROM system.replication_status;
SELECT * FROM system.distributed_transactions;
```

- `1129 UNKNOWN_NODE`, `1130 NODE_ALREADY_EXISTS`
- `5009 NO_METASTORE_QUORUM` (restore majority of voting nodes)
- `5010 NOT_METASTORE_LEADER` (retry or inspect `system.metastore`)
- `5011 SHARD_FAILOVER_IN_PROGRESS` (retry write once new primary stabilizes)
- `5012 DISTRIBUTED_TX_OUTCOME_UNKNOWN` (quorum lost during Phase 2 commit; check `system.distributed_transactions` after quorum recovers)
