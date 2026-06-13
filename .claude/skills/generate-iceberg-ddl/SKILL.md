---
name: generate-iceberg-ddl
description: >-
  Generates Apache Iceberg DDL for AWS (Glue database + Iceberg v2 table with partition
  transforms and table properties) and the matching Snowflake registration DDL (catalog
  integration / external volume + unmanaged Iceberg table + grants) for a Unified Data
  Product. Use whenever Iceberg tables need creating/altering, when a UDP must be registered
  or refreshed in Snowflake, for Snowflake→Iceberg type-mapping questions, or for Iceberg
  maintenance (compaction, snapshot expiry) DDL.
---

# /generate-iceberg-ddl — Iceberg & Snowflake Registration DDL

Produce executable DDL files from a validated product config. DDL is executed by platform
engineers/CI — pipelines never run DDL against Snowflake, and the privileged Snowflake
statements (integrations, volumes) belong to the platform team.

**Inputs:** product config YAML (post-validation). **Outputs:** the 5-file package described in
the `iceberg-ddl-generator` agent (01_glue_database, 02_create_table, 03_snowflake_registration,
04_maintenance, README).

## Procedure

1. Read the config; resolve the `runtime.environments` overlay per environment yourself
   (dotted-path merge) — DDL is emitted per env with resolved names/locations.
2. Read `references/iceberg-ddl-reference.md` for AWS-side statement patterns, the
   **Snowflake→Iceberg type mapping** (normative), partition transform guidance, and
   maintenance procedures.
3. Read `references/snowflake-registration.md` for the Snowflake-side registration pattern
   (Glue catalog integration vs object-store external volume, refresh, grants).
4. Generate the package. Order matters: database → table → registration → maintenance.
5. Cross-checks before finishing (fail loudly, don't emit broken DDL):
   - product column set == config `target.schema.columns` (names, order, types via the mapping);
     the three reserved `_udp_*` audit columns appended by the writer (per the reference DDL and
     pipeline-contract R19) are exempt from this equality check;
   - every partition column in the schema; transforms legal for the column type;
   - `'format-version'='2'` present; `LOCATION` matches the env's `s3_location`;
   - Glue table name == Snowflake `CATALOG_TABLE_NAME` == `product.name`.

## Conventions

- Idempotency: `CREATE ... IF NOT EXISTS` everywhere it is supported; where Snowflake lacks
  IF NOT EXISTS for a statement, wrap with a clearly-commented existence note instead of
  `CREATE OR REPLACE` (which would drop consumer grants).
- Never `DROP` anything in generated DDL. Destructive changes are a human decision; emit a
  commented-out block with a warning when a change requires recreation.
- Schema evolution requests (add/rename/widen column) → `ALTER TABLE` per the reference's
  evolution section, never recreate.
- Placeholders for account-specific values: `<AWS_ACCOUNT_ID_DEV>`, `<GLUE_ROLE_ARN_PROD>`,
  etc., with a substitution table in the README — generated files must be safe to commit.
