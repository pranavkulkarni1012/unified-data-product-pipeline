---
name: run-recon
description: >-
  Executes (or dry-run renders) reconciliation between a UDP's Snowflake source and its Iceberg
  target — row_count, sum, distinct_count, custom rules with tolerances — plus data-quality
  checks (not_null, unique, range, regex, custom) on the target. Use whenever source-vs-target
  numbers must be compared, a validation report is needed, post-run verification is requested,
  or a user questions whether a data product's numbers match its sources.
---

# /run-recon — Reconciliation & Data Quality Execution

Measure both sides of every rule, evaluate tolerances, emit a machine-readable report.
Measurement only — never modify data on either side. Snowflake side is always a bare SELECT
under the read-only role.

**Inputs:** config YAML path, env, parameters (same values as the pipeline run under test),
mode (`live` | `dry-run`).

## Procedure

1. Load config; apply env overlay; substitute parameters into every rule's `source_sql` and
   `target_filter` using the contract's typed substitution (R6–R10 in
   `generate-pipeline/references/pipeline-contract.md`).
2. Build target-side queries per rule type (audit columns `_udp_*` are never compared):

| Type | Source side (Snowflake) | Target side (Iceberg via Athena, or Spark SQL when in-job) |
|---|---|---|
| row_count | `source_sql` (returns one number) | `SELECT COUNT(*) FROM {db}.{table} [WHERE target_filter]` |
| sum | `source_sql` | `SELECT SUM({column}) FROM ... [WHERE target_filter]` |
| distinct_count | `source_sql` | `SELECT COUNT(DISTINCT {column}) FROM ... [WHERE target_filter]` |
| custom | `source_sql` | rule's `target_sql` (validated read-only) |

3. DQ checks (target only), each compiled to one aggregate returning `failed_rows`:
   - `not_null` → `COUNT(*) WHERE col IS NULL` per column
   - `unique` → `COUNT(*) - COUNT(DISTINCT composite)` over the column set (composite = all
     listed columns; NULL-safe concatenation)
   - `range` → `COUNT(*) WHERE col < min OR col > max` (only the declared bounds)
   - `regex` → `COUNT(*) WHERE NOT REGEXP_LIKE(col, pattern)` (engine-appropriate function)
   - `custom` → rule SQL verbatim (must return violating-row count)
4. Execution paths, in order of preference: in-job (pipeline's `reconciliation.py` — Spark) →
   Athena via `aws athena` CLI (Glue-cataloged Iceberg is directly queryable) → Snowflake-side
   target read via the registered unmanaged table ONLY with an explicit warning that its
   metadata must be refreshed first (see snowflake-registration reference — stale counts
   otherwise). No path available → `dry-run`: render every query, validate, report
   `NOT_EXECUTED` per rule. Dry-run output is a deliverable, not an error.
5. Tolerance evaluation (show the arithmetic in the report):
   - absolute: `abs(source - target) <= value`
   - percent: `abs(source - target) <= (value/100) * abs(source)`; if `source == 0` then
     require `target == 0`
   - NULL on either side → FAIL with reason (sum over empty set: treat NULL as 0 on BOTH
     sides, consistently, and note it)
6. Report: the `07-validation-report.json` schema defined in the `qa-agent` agent file is
   normative. Always include the rendered queries for both sides — failed recon gets debugged
   from the report alone.

## Floating-point & decimal discipline

Compare sums as decimals (Snowflake NUMBER vs Iceberg decimal) — never via float coercion.
When a percent tolerance is configured, round both sides to the target column's scale before
the delta. Document any rounding applied.
