# Cloud Storage: AWS S3, Cloudflare R2, Local NVMe Cache & `<connections>`

## 1. Object-Storage Disks (`<storage><disks>/<volumes>/<policies>`)

The main `<data_dir>` is implicitly disk `default` (`<type>local</type>`). Object disks store write-once `MergeColumns` blobs at `<prefix>/blobs/<2hex>/<uuid>.blob` backed by a local metadata index (`<metadata_path>`: `meta.ckpt` + CRC32C `meta.wal`) for O(1) `hard_link` and atomic `rename_dir`.

### Provider-Specific Rules (Strict XML Validation)
- **Cloudflare R2 (`<type>r2</type>`)**: requires `<account_id>` (or custom `<endpoint>`), `<bucket>`, `<metadata_path>`. Optional `<jurisdiction>` (`default` | `eu` | `fedramp`) builds the endpoint automatically with `region="auto"` and path-style addressing. **Rejects** `<region>` and `<force_path_style>`. Env vars when `<credentials_from_env>true</credentials_from_env>`: `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` (falls back to `AWS_*`, plus `AWS_SESSION_TOKEN` if present).
- **AWS S3 / MinIO / Ceph (`<type>s3</type>`)**: requires `<bucket>`, `<metadata_path>`. Optional `<region>` (default `us-east-1`), `<endpoint>`, `<force_path_style>` (`false`), `<allow_http>` (`false`). **Rejects** `<account_id>` and `<jurisdiction>`. Env vars: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`.

### Tiering, Caching & Zero-Copy Shared-Bucket Replication
- **16-sharded local NVMe `<cache>`**: persistent LRU with Range GET coalescing, single-flight dedup, `<write_through>true</write_through>`, `<verify_checksums>true</verify_checksums>`, `<block_size>` (power of two `64K`..`16M`, default `1M`), `<max_size>` (default `10G`, must be `> 0`; omit `<cache>` to disable — `<max_size>0</max_size>` fails startup with `5002`).
- **Automatic hot → cold spillover**: put `<max_disk_usage_percent>` (`1..=100`, default `85`) on a local `<volume>` followed by a cold `<volume>` in a `<policy>`. Crossing the threshold routes new inserts to cold storage and drains oldest parts in the background.
- **Cold-start sync (`<remote_metadata_sync>true</remote_metadata_sync>`, default `true`)**: publishes compressed CRC32C snapshots to `<prefix>/_meta/latest.json` for instant zero-copy cold starts and read-only compute nodes (`SYSTEM SYNC STORAGE METADATA ['disk']`).
- **Zero-copy shared-bucket replication (`<shared_bucket>true</shared_bucket>`)**: primary and replicas sharing the same bucket/prefix replicate tiny `RemoteBlobRef` pointers instead of copying blobs. Replicas never run remote GC; primary runs batched GC after `<gc_grace_period_sec>` (auto `3600` when `shared_bucket=true`).

```xml
<coordinator>
  <storage>
    <data_dir>/mnt/nvme/coordinatordb</data_dir>
    <max_segment_size>1G</max_segment_size>
    <default_policy>tiered_r2</default_policy>
    <disks>
      <disk>
        <name>r2_cold</name>
        <type>r2</type>
        <account_id>0123456789abcdef0123456789abcdef</account_id>
        <jurisdiction>default</jurisdiction>
        <bucket>coordinatordb-prod</bucket>
        <prefix>cluster-a/shard-1</prefix>
        <credentials_from_env>true</credentials_from_env>
        <metadata_path>meta-r2-cold</metadata_path>
        <remote_metadata_sync>true</remote_metadata_sync>
        <shared_bucket>true</shared_bucket>
        <gc_grace_period_sec>3600</gc_grace_period_sec>
        <multipart_chunk_size>8M</multipart_chunk_size>
        <max_concurrency>8</max_concurrency>
        <request_timeout_ms>30000</request_timeout_ms>
        <max_retries>3</max_retries>
        <cache>
          <path>/mnt/nvme/cache-r2-cold</path>
          <max_size>50G</max_size>
          <block_size>1M</block_size>
          <write_through>true</write_through>
          <verify_checksums>true</verify_checksums>
        </cache>
      </disk>
      <disk>
        <name>s3_minio</name>
        <type>s3</type>
        <region>us-east-1</region>
        <endpoint>http://127.0.0.1:9000</endpoint>
        <force_path_style>true</force_path_style>
        <allow_http>true</allow_http>
        <bucket>coordinatordb-dev</bucket>
        <prefix>local</prefix>
        <credentials_from_env>true</credentials_from_env>
        <metadata_path>meta-s3-minio</metadata_path>
      </disk>
    </disks>
    <volumes>
      <volume>
        <name>hot_nvme</name>
        <disk>default</disk>
        <max_disk_usage_percent>85</max_disk_usage_percent>
      </volume>
      <volume>
        <name>cold_r2</name>
        <disk>r2_cold</disk>
      </volume>
    </volumes>
    <policies>
      <policy>
        <name>tiered_r2</name>
        <volume>hot_nvme</volume>
        <volume>cold_r2</volume>
      </policy>
      <policy>
        <name>r2_only</name>
        <volume>cold_r2</volume>
      </policy>
    </policies>
  </storage>
</coordinator>
```

```sql
-- Assign storage policy + TTL moves + manual partition move
CREATE TABLE logs (ts DateTime, service LowCardinality(String), msg String)
ENGINE = MergeColumns
PARTITION BY to_yyyymm(ts)
ORDER BY (service, ts)
TTL ts + INTERVAL 30 DAY TO DISK 'r2_cold', ts + INTERVAL 365 DAY DELETE
SETTINGS storage_policy = 'tiered_r2';

CHANGE TABLE logs MOVE PARTITION 202604 TO DISK 'r2_cold';
SYSTEM DROP FILESYSTEM CACHE 'r2_cold';
SYSTEM SYNC STORAGE METADATA 'r2_cold';

SELECT * FROM system.storage_targets;
SELECT * FROM system.placement_policies;
SELECT disk_name, used_bytes, max_bytes, hits, misses, remote_get_requests, single_flight_dedups
FROM system.storage_cache;
```

## 2. Named External `<connections>` (for `s3()`, `r2()`, `s3Cluster()`, `r2Cluster()`)

Declare external lakehouse buckets separately from table `<storage><disks>` so SQL queries never embed credentials:

```xml
<connections>
  <connection>
    <name>r2_lake</name>
    <type>r2</type>
    <account_id>0123456789abcdef0123456789abcdef</account_id>
    <jurisdiction>default</jurisdiction>
    <bucket>analytics-lake</bucket>
    <prefix>warehouse</prefix>
    <credentials_from_env>true</credentials_from_env>
    <read_only>false</read_only>
    <multipart_chunk_size>8M</multipart_chunk_size>
    <max_concurrency>8</max_concurrency>
    <request_timeout_ms>60000</request_timeout_ms>
    <max_retries>3</max_retries>
  </connection>
</connections>
```

Inspect non-secret connection metadata via `SELECT * FROM system.storage_connections;`.
Error codes: `OBJECT_STORAGE_ERROR` (`3003`), `OBJECT_STORAGE_READ_ONLY` (`3004`), `UNKNOWN_STORAGE_CONNECTION` (`3005`).
