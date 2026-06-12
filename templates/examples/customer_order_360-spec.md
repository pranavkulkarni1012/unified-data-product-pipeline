# Data Product Specification: customer_order_360

## 1. Product Overview

| Field | Value |
|---|---|
| Product name | `customer_order_360` |
| Domain | customer |
| Owner | data-products-customer@example.com |
| Version | `1.0.0` |
| Jira ticket | DATA-512 |

**Description:** Monthly unified view of customer order activity combining the Customer core
data product with Orders and Returns. Gives marketing and finance one row per customer per
month with order counts, gross/net revenue, and return rate. Replaces three ad-hoc dashboards
that compute these numbers inconsistently.

## 2. Source Datasets

| # | Snowflake table (FQN) | Alias | Grain | Columns needed (or "all") | Row filters |
|---|---|---|---|---|---|
| 1 | `DATAMESH.CRM_CORE.CUSTOMER` | `c` | one row per customer | customer_id, customer_segment_cd, country_cd, is_active_flg, load_dt | active customers only (`is_active_flg = 'Y'`) |
| 2 | `DATAMESH.SALES_CORE.ORDERS` | `o` | one row per order line | order_id, customer_id, order_dt, order_status_cd, line_amount, currency_cd, load_dt | exclude cancelled orders (`order_status_cd <> 'CAN'`) |
| 3 | `DATAMESH.SALES_CORE.RETURNS` | `r` | one row per returned line | return_id, order_id, return_dt, return_amount, load_dt | none |

## 3. Transformation Logic

**Joins:**
- `o.customer_id = c.customer_id` — inner join; orders without a known customer are excluded.
- `r.order_id = o.order_id` — left join; most orders have no return.

**Aggregations** (grouped by `customer_id`, `customer_segment_cd`, `country_cd`, `order_month`):
- `order_count` = `COUNT(DISTINCT o.order_id)`
- `gross_revenue` = `SUM(o.line_amount)`
- `return_amount` = `SUM(COALESCE(r.return_amount, 0))`
- `net_revenue` = `gross_revenue - return_amount`

**Business rules / derived columns:**
- `order_month` = `DATE_TRUNC('MONTH', o.order_dt)` cast to DATE.
- `return_rate` = `return_amount / NULLIF(gross_revenue, 0)`, rounded to 4 decimals.
- Only process the business date supplied at runtime: all three sources filtered on
  `load_dt = ${load_date}`.

## 4. Target Data Product

| Field | Value |
|---|---|
| Target table name | `customer_order_360` |
| Write mode | `merge` |
| Merge keys (if merge) | `customer_id, order_month` |
| Partition columns | `order_month` |
| Expected grain | one row per customer per month |

## 5. Refresh Strategy & Runtime Parameters

| Field | Value |
|---|---|
| Refresh type | incremental |
| Schedule | `cron(0 6 * * ? *)` (daily 06:00 UTC) |
| Expected data volume per run | ~4M order lines / ~1.5 GB |

**Runtime parameters:**

| Name | Type | Required | Default | Description |
|---|---|---|---|---|
| `load_date` | `date` | no | current date | Business date to process |
| `country_cd` | `string` | no | (all) | Optional single-country reprocessing filter |

## 6. Data Quality & Reconciliation

**Reconciliation expectations:**

| Check | Type | Column / expression | Tolerance |
|---|---|---|---|
| Row counts match | `row_count` | — | 0 |
| Gross revenue matches | `sum` | `gross_revenue` | 0.1% |
| Customer counts match | `distinct_count` | `customer_id` | 0 |

**Data quality checks:**

| Check | Type | Column(s) | Detail | Severity |
|---|---|---|---|---|
| Key not null | `not_null` | customer_id, order_month | — | error |
| Grain unique | `unique` | customer_id, order_month | composite | error |
| Return rate sane | `range` | return_rate | between 0 and 1 | warn |

## 7. Non-Functional

| Field | Value |
|---|---|
| Compute engine hint | glue |
| SLA / max runtime | 60 minutes |
| Environments | dev, test, prod |
| Alerting | default SNS topic |

## 8. Consumers & Access

| Field | Value |
|---|---|
| Register in Snowflake? | yes |
| Snowflake target schema | `DATAMESH.UDP_CUSTOMER` |
| Known consumers | Marketing CLV dashboard, Finance monthly close |
