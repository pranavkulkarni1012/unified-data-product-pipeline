# Snowflake Registration Reference (unmanaged Iceberg tables)

How a UDP's Iceberg table (written by AWS, cataloged in Glue) becomes queryable in Snowflake —
the same pattern producers use for Core Data Products. "Unmanaged" = Snowflake reads metadata
and data from S3; it never writes. All statements here are run by the platform team / CI, NOT
by pipelines.

## One-time platform prerequisites (per account/domain — usually already exist)

```sql
-- REQUIRES: ACCOUNTADMIN. Reuse the platform's existing objects when present — check first.
CREATE EXTERNAL VOLUME IF NOT EXISTS UDP_CUSTOMER_VOL
  STORAGE_LOCATIONS = ((
    NAME = 'udp-customer-prod',
    STORAGE_PROVIDER = 'S3',
    STORAGE_BASE_URL = 's3://udp-data-prod/customer/',
    STORAGE_AWS_ROLE_ARN = '<SNOWFLAKE_READER_ROLE_ARN_PROD>',
    STORAGE_AWS_EXTERNAL_ID = '<EXTERNAL_ID>'
  ));

CREATE CATALOG INTEGRATION IF NOT EXISTS GLUE_CATALOG_INT
  CATALOG_SOURCE = GLUE
  CATALOG_NAMESPACE = 'udp_customer'          -- Glue database
  TABLE_FORMAT = ICEBERG
  GLUE_AWS_ROLE_ARN = '<GLUE_READER_ROLE_ARN_PROD>'
  GLUE_CATALOG_ID = '<AWS_ACCOUNT_ID_PROD>'
  GLUE_REGION = '<AWS_REGION>'
  ENABLED = TRUE;
```
The IAM roles need a trust policy for Snowflake's AWS principal + external ID (document in the
README; values come from `DESC EXTERNAL VOLUME` / `DESC CATALOG INTEGRATION` after creation —
a two-step handshake the README must spell out).

## Per-product registration (the part generated for each UDP)

```sql
-- Run as the domain's data-product admin role.
CREATE ICEBERG TABLE IF NOT EXISTS DATAMESH.UDP_CUSTOMER.CUSTOMER_ORDER_360
  EXTERNAL_VOLUME   = 'UDP_CUSTOMER_VOL'
  CATALOG           = 'GLUE_CATALOG_INT'
  CATALOG_TABLE_NAME = 'customer_order_360';   -- Glue table name

-- Refresh metadata after pipeline writes:
ALTER ICEBERG TABLE DATAMESH.UDP_CUSTOMER.CUSTOMER_ORDER_360 REFRESH;
```

**Refresh strategy — document explicitly per product:**
- Glue-catalog integrations: verify in the current Snowflake docs whether AUTO_REFRESH is
  supported for the account's edition/region at generation time. If yes, prefer it; if not,
  schedule `ALTER ... REFRESH` (Snowflake TASK owned by the platform team, or a post-write
  hook in the orchestration) and note the staleness window.
- A REFRESH after every pipeline run is the safe default for merge/overwrite products —
  consumers otherwise read the previous snapshot.

## Grants (consumers)

```sql
GRANT USAGE ON DATABASE DATAMESH TO ROLE ROLE_UDP_CUSTOMER_CONSUMER;
GRANT USAGE ON SCHEMA DATAMESH.UDP_CUSTOMER TO ROLE ROLE_UDP_CUSTOMER_CONSUMER;
GRANT SELECT ON ICEBERG TABLE DATAMESH.UDP_CUSTOMER.CUSTOMER_ORDER_360 TO ROLE ROLE_UDP_CUSTOMER_CONSUMER;
```
SELECT only — consumer roles never get write on UDP objects.

## Per-environment emission rules

One clearly-headed section per env (dev/test/prod) with resolved names: Snowflake account
target noted in a comment, env-suffixed Glue databases, env-specific buckets/ARNs as
`<PLACEHOLDER>` tokens. Snowflake object names (DB/SCHEMA/TABLE) typically stay constant across
Snowflake accounts — the *account* differs, not the name; call that out.

## Known caveats to surface in every generated README

- Snowflake reads Iceberg v2; new v3 features and exotic types (UUID, fixed) may not be
  readable — keep to the type-mapping table.
- A schema evolution on the AWS side requires a REFRESH before consumers see it; widening is
  transparent, drops/renames can break Snowflake views built on the table.
- Time travel in Snowflake over unmanaged tables follows Iceberg snapshots — snapshot expiry
  (maintenance DDL) shortens it.
- Row counts in Snowflake's information_schema for unmanaged tables come from metadata and lag
  until REFRESH — recon must use the AWS-side count or refresh first.
