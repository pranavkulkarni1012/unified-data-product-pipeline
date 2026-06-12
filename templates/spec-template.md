# Data Product Specification: <product_name>

<!--
INSTRUCTIONS
- Copy this file to specs/<product_name>-spec.md and fill every section.
- <product_name> must be snake_case (it becomes the Iceberg table name).
- Sections marked OPTIONAL may be deleted; the factory applies sensible defaults.
- Free-form prose is fine inside sections — the requirement-parser agent extracts structure —
  but keeping the tables intact gives the most accurate results.
-->

## 1. Product Overview

| Field | Value |
|---|---|
| Product name | `<product_name>` |
| Domain | `<business domain, e.g. customer>` |
| Owner | `<team-or-email>` |
| Version | `1.0.0` |
| Jira ticket (OPTIONAL) | `<KEY-123>` |

**Description:** <2–5 sentences: what business question does this product answer, for whom?>

## 2. Source Datasets

All sources are Core Data Products registered in Snowflake as unmanaged Iceberg tables.
Use fully-qualified names: `DATABASE.SCHEMA.TABLE`.

| # | Snowflake table (FQN) | Alias | Grain | Columns needed (or "all") | Row filters |
|---|---|---|---|---|---|
| 1 | `DB.SCHEMA.TABLE_A` | `a` | one row per ... | col1, col2, ... | e.g. active records only |
| 2 | `DB.SCHEMA.TABLE_B` | `b` | one row per ... | ... | ... |

## 3. Transformation Logic

Describe the business logic. Plain English is fine; include draft SQL if you have it.

**Joins:**
- `<a.key = b.key>` — <join type and why>

**Aggregations:**
- `<metric>` = `<SUM/COUNT/MAX...(expression)>` grouped by `<dimensions>`

**Business rules / derived columns:**
- `<rule or derived column and its logic>`

**Draft SQL (OPTIONAL):**
```sql
-- If provided, the factory refines this to standards (CTEs: staging_* -> curated -> SELECT)
```

## 4. Target Data Product

| Field | Value |
|---|---|
| Target table name | `<product_name>` (must match product name) |
| Write mode | `overwrite` \| `append` \| `merge` |
| Merge keys (if merge) | `<key1, key2>` |
| Partition columns | `<column(s)>; or "none". Iceberg transforms allowed: days(col), months(col), bucket(N,col), truncate(N,col)` |
| Expected grain | one row per `<...>` |

**Output columns (OPTIONAL — otherwise derived from SQL projection):**

| Column | Type (Snowflake) | Description | Nullable? |
|---|---|---|---|
| | | | |

## 5. Refresh Strategy & Runtime Parameters

| Field | Value |
|---|---|
| Refresh type | `full` \| `incremental` |
| Schedule | `<cron expression or "on-demand">` |
| Expected data volume per run | `<rows / GB estimate>` |

**Runtime parameters** (values supplied at execution time; referenced in SQL as `${name}`):

| Name | Type (`string`\|`date`\|`integer`\|`number`\|`boolean`) | Required | Default | Description |
|---|---|---|---|---|
| `load_date` | `date` | no | current date | Business date to process |

## 6. Data Quality & Reconciliation

**Reconciliation expectations** (source vs target after each run):

| Check | Type (`row_count`\|`sum`\|`distinct_count`\|`custom`) | Column / expression | Tolerance |
|---|---|---|---|
| Row counts match | `row_count` | — | 0 |

**Data quality checks** (on the target table):

| Check | Type (`not_null`\|`unique`\|`range`\|`regex`\|`custom`) | Column(s) | Detail | Severity (`error`\|`warn`) |
|---|---|---|---|---|
| | | | | |

## 7. Non-Functional (OPTIONAL)

| Field | Value |
|---|---|
| Compute engine hint | `glue` (default) \| `emr` \| `lambda` \| `ecs` — leave blank to let the factory decide |
| SLA / max runtime | `<minutes>` |
| Environments | `dev, test, prod` |
| Alerting | `<SNS topic / email / default>` |

## 8. Consumers & Access (OPTIONAL)

| Field | Value |
|---|---|
| Register in Snowflake? | `yes` (default) / `no` |
| Snowflake target schema | `<DB.SCHEMA where the UDP is registered>` |
| Known consumers | `<teams / dashboards / models>` |
