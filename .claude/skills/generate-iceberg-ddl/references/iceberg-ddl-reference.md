# Iceberg DDL Reference (AWS side — Spark SQL on Glue Catalog)

## Database

```sql
CREATE DATABASE IF NOT EXISTS glue_catalog.udp_customer
COMMENT 'UDP domain database: customer'
LOCATION 's3://udp-data-prod/customer/';
```

## Table (the canonical pattern)

```sql
CREATE TABLE IF NOT EXISTS glue_catalog.udp_customer.customer_order_360 (
    customer_id          decimal(38,0) NOT NULL COMMENT 'Customer surrogate key',
    customer_segment_cd  string                 COMMENT 'Segment code',
    order_month          date          NOT NULL COMMENT 'Month of order activity',
    gross_revenue        decimal(38,2)          COMMENT 'Sum of order line amounts',
    -- audit columns appended by the pipeline writer (always include in DDL):
    _udp_run_id          string                 COMMENT 'Factory run id',
    _udp_processed_ts    timestamptz            COMMENT 'Write timestamp UTC',
    _udp_env             string                 COMMENT 'Environment that wrote the row'
)
USING iceberg
PARTITIONED BY (order_month)
LOCATION 's3://udp-data-prod/customer/customer_order_360/'
TBLPROPERTIES (
    'format-version'                 = '2',
    'write.parquet.compression-codec'= 'zstd',
    'write.target-file-size-bytes'   = '536870912',
    'write.metadata.delete-after-commit.enabled' = 'true',
    'write.metadata.previous-versions-max'       = '50'
);
```

## Type mapping — Snowflake → Iceberg (NORMATIVE)

| Snowflake | Iceberg | Notes |
|---|---|---|
| NUMBER(p,s), DECIMAL(p,s) | decimal(p,s) | Keep precision/scale exactly. NUMBER(38,0) stays decimal(38,0) — exceeds long range; never downcast |
| INT/BIGINT-declared sources known to fit | long | Only when the producer documents the range; otherwise decimal |
| FLOAT, FLOAT8, DOUBLE | double | |
| VARCHAR(n), STRING, TEXT, CHAR | string | Iceberg has no length; record n in COMMENT if it matters |
| BOOLEAN | boolean | |
| DATE | date | |
| TIME | time | |
| TIMESTAMP_NTZ, DATETIME | timestamp | no zone |
| TIMESTAMP_TZ, TIMESTAMP_LTZ | timestamptz | normalize to UTC in SQL if mixing |
| BINARY, VARBINARY | binary | |
| VARIANT, OBJECT, ARRAY | string | **Lossy** — JSON-serialized in SQL via TO_JSON(); flag a warning; prefer flattening upstream in the config SQL |
| GEOGRAPHY/GEOMETRY | string (WKT) | Lossy — flag |

## Partition transforms

| Transform | Use for | Example |
|---|---|---|
| identity | low-cardinality codes; pre-truncated dates (e.g. order_month) | `PARTITIONED BY (country_cd)` |
| years/months/days/hours | raw timestamps/dates | `PARTITIONED BY (days(event_ts))` |
| bucket(N, col) | high-cardinality join/merge keys | `PARTITIONED BY (bucket(16, customer_id))` |
| truncate(N, col) | string prefixes / numeric ranges | `PARTITIONED BY (truncate(2, country_region_cd))` |

Guidance: target partition sizes ≥ 100 MB; warn on identity over high-cardinality columns and
on > 2 partition fields. Partition evolution is metadata-only: `ALTER TABLE ... ADD/DROP
PARTITION FIELD` — old data keeps the old spec.

## Schema evolution (safe, in-place — never recreate)

```sql
ALTER TABLE glue_catalog.db.t ADD COLUMN new_col decimal(38,2) COMMENT '...';
ALTER TABLE glue_catalog.db.t RENAME COLUMN old TO new;       -- safe: Iceberg uses field IDs
ALTER TABLE glue_catalog.db.t ALTER COLUMN c TYPE decimal(38,4); -- widen-only (int->long, decimal scale up, float->double)
ALTER TABLE glue_catalog.db.t DROP COLUMN c;                  -- breaking for consumers: require sign-off comment
```
After ANY schema change: Snowflake unmanaged tables need a refresh (see registration reference).

## Maintenance (04_maintenance.sql content)

```sql
-- Compaction: weekly, or after high-frequency merge products exceed ~100 small files
CALL glue_catalog.system.rewrite_data_files(table => 'udp_customer.customer_order_360',
     options => map('min-input-files','5','target-file-size-bytes','536870912'));
-- Snapshot expiry: daily; keep 7 days / >= 10 snapshots for time-travel + recon audit
CALL glue_catalog.system.expire_snapshots(table => 'udp_customer.customer_order_360',
     older_than => TIMESTAMP '<now - 7 days>', retain_last => 10);
-- Orphan files: monthly, with prefix scoped to the table location
CALL glue_catalog.system.remove_orphan_files(table => 'udp_customer.customer_order_360');
-- Manifests: monthly for merge-mode products
CALL glue_catalog.system.rewrite_manifests('udp_customer.customer_order_360');
```
Comment each CALL with cadence + which scheduled job owns it. Snapshot expiry trades off
time-travel depth vs S3 cost — surface the choice in the README.
