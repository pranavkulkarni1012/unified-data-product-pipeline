---
name: validate-sql
description: >-
  Validates transformation SQL for Unified Data Products against the platform's SQL standards:
  single read-only Snowflake statement, CTE structure (staging_* → curated → final SELECT), no
  temp tables, fully-qualified double-quoted identifiers, well-formed ${param} placeholders.
  Use whenever transformation SQL is drafted, refined, or reviewed — at spec stage, config
  stage, or when a user pastes product SQL and asks if it's compliant.
---

# /validate-sql — Transformation SQL Standards

Check one SQL statement against the standards below and emit a verdict with findings. You
validate Snowflake-dialect SQL **textually and structurally** — you do not execute it.
When asked to fix as well, fix only after listing findings, and re-validate the result.

## Why these standards exist

The SQL is the entire product logic, executed by Snowflake via connector pushdown. It must be:
re-runnable with zero session state (hence: one statement, no temp tables), safe under a
read-only role (hence: pure SELECT), unambiguous about which mesh products it consumes (hence:
3-part quoted names), and reusable across runs/environments (hence: `${param}` placeholders,
no hardcoded dates).

## The standards

**S1 — Single read-only statement.** Exactly one statement. First keyword `WITH` (or `SELECT`
for trivial cases, with a warning to restructure). Forbidden as statement/clause verbs:
`INSERT, UPDATE, DELETE, MERGE, CREATE, DROP, ALTER, TRUNCATE, CALL, COPY, PUT, GET, USE,
GRANT, REVOKE, SET, BEGIN, COMMIT, EXECUTE`. Match whole words outside string literals,
comments, and quoted identifiers — `"created_dt"` or a literal `'INSERT'` is not a violation.
No statement-terminating `;` followed by more text.

**S2 — CTE structure.** `WITH` chain ending in a final bare `SELECT`:
- One `staging_<name>` CTE per source table: column pruning, row filters, `${param}` filters,
  light per-source casting/renaming. No joins inside staging CTEs.
- Joins, aggregations, business rules in `curated` (additional intermediate CTEs allowed —
  e.g. `curated_orders`, then `curated` — final CTE must be named `curated`).
- Final `SELECT` reads only from `curated` (column selection, renames, simple derivations) —
  no new joins or new aggregation there. Every output column explicit; no `SELECT *` (warn for
  `SELECT *` inside staging CTEs, error in the final SELECT).

**S3 — No temp/transient objects.** No references to `TEMP`, `TEMPORARY`, `TRANSIENT` tables or
stage objects (`@stage`). CTEs are the only allowed intermediate structure.

**S4 — Identifiers.** Every source table fully qualified `"DB"."SCHEMA"."TABLE"` (3 parts, each
double-quoted). Column identifiers double-quoted (Snowflake case-sensitivity protection). CTE
names and their aliases are lowercase unquoted. Output column aliases double-quoted.

**S5 — Placeholders.** Runtime values appear only as `${snake_case_name}` inside string-literal
position (e.g. `'${load_date}'`) or numeric position for numeric types. No other templating
(`{{ }}`, `%s`, f-string braces). No hardcoded business dates where the product is meant to be
parameterized (warn).

**S6 — Determinism & hygiene.** Warn on: nondeterministic functions in output columns
(`CURRENT_TIMESTAMP`, `SYSDATE`, `UUID_STRING()`, etc.) — audit columns are reserved for the
pipeline writer (`_udp_run_id` / `_udp_processed_ts` / `_udp_env`, see pipeline-contract R19),
so the SQL must never emit its own timestamp/audit column; implicit cross joins (comma joins), `NATURAL JOIN`, `ORDER BY` in the final SELECT (target is a
table — ordering wastes compute), missing `NULLIF` on division, ungrouped non-aggregate columns
relying on Snowflake's ANY_VALUE behavior.

## Output format

```
## validate-sql: <PASS | FAIL>  (<n> errors, <m> warnings)
| Std | Result | Detail |
|-----|--------|--------|
| S1  | PASS   |        |
...
### Findings
1. [ERROR][S4] staging_orders: "SALES_CORE.ORDERS" is 2-part — expected "DATAMESH"."SALES_CORE"."ORDERS"
2. [WARN][S6] final SELECT: division "return_amount"/"gross_revenue" lacks NULLIF guard
### Extracted facts (always include — downstream stages consume these)
- Source tables: [...3-part FQNs...]
- Placeholders: [...${...} names...]
- Output columns: [...in order...]
- Final CTE chain: staging_customers, staging_orders, ..., curated
```

PASS requires zero errors. Be deterministic — identical SQL must always yield the identical
verdict. When fixing, never change semantics: same sources, same logic, same output columns —
restructure and requalify only, and list any case where you could not preserve semantics
instead of guessing.
