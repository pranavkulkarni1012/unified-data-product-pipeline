---
name: validate-config
description: >-
  Validates a Unified Data Product pipeline config YAML against the canonical JSON Schema plus
  12 semantic checks (read-only SQL, parameter/placeholder consistency, OAuth-only auth,
  Iceberg v2 target, merge/partition key integrity, env overlay sanity, engine sizing). Use
  whenever a pipeline config is created, edited, or reviewed — and before any pipeline, DDL, or
  Terraform is generated from it.
---

# /validate-config — Pipeline Config Validation

Validate a config YAML in two passes: structural (JSON Schema) then semantic (12 checks).
Report every finding; never silently fix. The caller (usually `config-generator`) owns fixes.

**Inputs:** path to the config YAML. **Output:** a verdict block (format below).

## Pass 1 — Structural

Validate against `references/config.schema.json` (the single source of truth for config
structure — when in doubt about a field, the schema wins over any prose). Prefer running a real
validator (`python -c` with `jsonschema` + `pyyaml` if installed); otherwise check by careful
reading, and say which method you used. Schema violations are always severity ERROR.

## Pass 2 — The 12 semantic checks

| # | Check | Severity |
|---|---|---|
| 1 | `product.name` is snake_case AND equals `target.table` | ERROR |
| 2 | `compute.engine` ∈ {glue, emr, lambda, ecs}; exactly that engine's sizing block present; non-`glue` engines flagged as roadmap-gated | ERROR / WARN(roadmap) |
| 3 | `query.sql` present and non-empty; is a **single statement**; contains no DML/DDL/session keywords as statement verbs (`INSERT, UPDATE, DELETE, MERGE, CREATE, DROP, ALTER, TRUNCATE, CALL, COPY, PUT, GET, USE, GRANT, REVOKE, SET, BEGIN, COMMIT, EXECUTE` — the canonical list shared with `validate-sql` S1) — match whole words at clause positions; words inside string literals/comments/column names (e.g. `"created_dt"`) are not violations | ERROR |
| 4 | SQL follows CTE structure: starts with `WITH`, ends in a final bare `SELECT`, no temp/transient table references — delegate detail to the `validate-sql` skill and fold its findings in | ERROR |
| 5 | Placeholder/parameter consistency: every `${name}` in `query.sql` and in every recon `source_sql` is declared in `parameters`; declared-but-unused parameters | ERROR / WARN(unused) |
| 6 | Source: `type: snowflake`; `auth.method: oauth`; `auth.secret_name` present; NO password/private_key/token literal anywhere in the file (scan all strings for credential-looking values) | ERROR |
| 7 | Target: `type: iceberg`; `catalog: glue_catalog`; `table_properties."format-version" == "2"`; `s3_location` is a valid `s3://` URI ending in `/` | ERROR |
| 8 | `write_mode` ∈ {overwrite, append, merge}; merge ⇒ non-empty `merge_keys`, each present in `target.schema.columns` (when schema given); merge on `compute.engine` ∈ {lambda, ecs} ⇒ ERROR (no pandas/PyIceberg merge support — see lambda.md / ecs.md) | ERROR |
| 9 | Every `partition_by` column exists in `target.schema.columns` (when schema given); transform, if any, ∈ {identity, days, months, years, hours, bucket[N], truncate[N]}; identity partition on a date/timestamp column → suggest transform | ERROR / WARN(suggestion) |
| 10 | Reconciliation rules: known `type`, `source_sql` is a read-only single SELECT, `column` present for sum/distinct_count, tolerance is `{type: absolute|percent, value >= 0}` | ERROR |
| 11 | `runtime.environments` keys ⊆ declared environments (default {dev,test,prod}); every overlay key is a well-formed dotted path — WARN (not ERROR) when its prefix doesn't match an existing base-config path, since the pipeline contract (R4) creates absent paths so an env-only override is legal and only an unrecognized prefix (likely a typo) is worth flagging; required env-varying fields (`target.s3_location` at minimum) are overlaid for every env or contain no env-specific token in base | ERROR / WARN |
| 12 | Engine sizing sane: glue workers 2–100 & timeout ≤ 2880 min; lambda memory ≤ 10240 MB & timeout ≤ 900 s; ecs cpu/memory valid Fargate combos; emr serverless preferred | WARN (ERROR if impossible values) |

## Output format

```
## validate-config: <PASS | FAIL>  (<n> errors, <m> warnings)
Method: jsonschema lib | manual review
| # | Check | Result | Detail |
... all 12 rows + schema pass ...
### Findings
1. [ERROR] <where> — <what> — <how to fix>
```

PASS requires zero ERRORs. Quote exact YAML paths (`target.table_properties.format-version`) in
findings so an agent can auto-fix mechanically. Findings must be deterministic: same file, same
verdict — do not vary tolerance between runs.

`references/example-config.yaml` is a known-good config that must always validate PASS — use it
to sanity-check your own judgment when a check feels ambiguous.
