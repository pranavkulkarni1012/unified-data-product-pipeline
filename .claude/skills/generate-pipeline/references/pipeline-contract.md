# UDP Generic Pipeline — Runtime Contract v1.0.0

Normative contract for every engine implementation. An implementation conforms when every
numbered requirement holds. Engine references describe *how*; this document defines *what*.

## 1. Invocation interface

```
--config_path  s3://... or local path to the product config YAML   (required)
--ENV          dev | test | prod (flag name is --ENV on every engine; value is case-insensitive, normalized to lowercase) (required, engine may default dev)
--parameters   JSON object string, e.g. '{"load_date":"2026-06-12"}' (optional)
```

- R1. The pipeline accepts exactly these product-relevant inputs (plus engine-mandated args
  like Glue's `--JOB_NAME`). Nothing about a product is baked into code or job definition
  besides the config path.
- R2. Unknown `--parameters` keys (not declared in config `parameters`) → fail fast with a
  clear error listing declared parameters.

## 2. Config loading & environment overlay

- R3. Load YAML from `config_path` (S3 via SDK, or local). Parse failures → fail fast with path
  + parser error.
- R4. Apply the overlay: for each `key: value` in `runtime.environments[ENV]` (if present),
  set the **dotted path** into the config (e.g. `target.s3_location`). Overlay wins over base;
  paths absent from base are created. ENV without an overlay entry → base config as-is.
- R5. After overlay, validate the minimum runtime invariants (don't re-run full /validate-config):
  source.type snowflake, auth.method oauth, target.type iceberg, write_mode valid,
  `format-version == "2"`, sql non-empty. Violation → fail fast (config corrupt/stale).

## 3. Parameter resolution & substitution

- R6. Effective value per declared parameter: supplied value → else `default` → else if
  `required: true` fail fast. The `default` sentinel `current_date` (type `date`) resolves to
  the current UTC date `YYYY-MM-DD`.
- R7. Type validation BEFORE substitution: `date` must parse ISO `YYYY-MM-DD`; `integer`/
  `number` must parse numerically; `boolean` ∈ {true,false} (case-insensitive); `string` max
  1000 chars. Failure → fail fast naming the parameter.
- R8. Substitution is **typed and escaping**, never naive string formatting:
  - `string` → escape embedded single quotes (`'` → `''`); replace `${name}` with the escaped
    value (placeholder normally already sits inside quotes in the SQL).
  - `date` → validated ISO string, same quoting rule.
  - `integer`/`number` → canonical numeric literal (reject anything else).
  - `boolean` → `TRUE`/`FALSE`.
  - Implement once in `parameter_utils`; used identically for `query.sql` and recon `source_sql`.
- R9. A `${name}` remaining in the SQL after substitution (undeclared placeholder) → fail fast.
- R10. An unreferenced declared parameter is a no-op (safe for products without parameters; the
  whole parameters mechanism must be a no-op when the config has no `parameters`).

## 4. Snowflake read (pushdown)

- R11. Fetch the OAuth token from AWS Secrets Manager (`auth.secret_name`) at runtime. The
  token never appears in logs, exceptions, or temp files.
- R12. Connect with: account/warehouse/role/database/schema from (overlaid) config,
  `authenticator = oauth`, proxy settings applied when `proxy` present (connector proxy options
  / JVM properties per engine reference), `session_parameters` applied (e.g. QUERY_TAG —
  default it to `udp_{product.name}_{ENV}` when not set).
- R13. Execute the substituted SQL as ONE query via the connector's query-pushdown mechanism
  (Spark: `.option("query", sql)`; DBAPI: `cursor.execute(sql)`). The pipeline never splits,
  rewrites, or "optimizes" the SQL.
- R14. Read-only enforcement (defense in depth — config validation already guarantees it):
  before execution assert the substituted SQL still starts with `WITH`/`SELECT`; refuse otherwise.

## 5. Iceberg write (Glue Catalog)

- R15. Catalog: AWS Glue via Iceberg's GlueCatalog with S3FileIO; identifier
  `glue_catalog.{target.database}.{target.table}`; warehouse/location from `target.s3_location`.
- R16. If the table does not exist: create it from the config's `target.schema.columns` (types,
  nullability, partition spec, table_properties) when schema is declared — otherwise from the
  DataFrame schema with partition spec applied, and log a warning that DDL-first is preferred
  (`ddl/{product}/` exists for a reason).
- R17. Write modes:
  - `overwrite` → atomic full replacement of table content (Spark: `INSERT OVERWRITE` /
    `replace`; partition-scoped overwrite only when explicitly configured in future versions).
  - `append` → plain append.
  - `merge` → MERGE INTO on `merge_keys` equality: matched → update all non-key columns,
    not matched → insert. (Spark: register the result as a *temporary view* — engine-internal
    views are not "temp tables" in the platform-rule sense, which governs Snowflake SQL.)
- R18. Type alignment: cast the incoming DataFrame to the declared target schema before
  writing; a cast that cannot be made safely → fail (no silent truncation).
- R19. Audit columns appended by the writer (not by SQL): `_udp_run_id` (string),
  `_udp_processed_ts` (timestamptz, UTC now), `_udp_env` (string). These are the only columns
  code may add. They are excluded from recon comparisons and from merge-key matching, and
  updated on merge.

## 6. Observability & failure

- R20. Structured JSON logs to the engine's native sink (CloudWatch), each record including
  run_id, product, env, stage (`load_config|read|write|recon`), and elapsed ms. Counts logged;
  no data values, ever.
- R21. On success, emit a result document (CloudWatch log + optional S3 put next to artifacts):
  `{run_id, product, env, parameters, rows_read, rows_written, write_mode, target_snapshot_id,
  started_at, finished_at, status}`.
- R22. Failures: fail fast, non-zero exit (engine-appropriate), error class + message in the
  result document, never partial-commit (Iceberg snapshot semantics give atomicity — one
  snapshot per run; merge/overwrite/append each commit exactly once or not at all).
- R23. Retries are the orchestrator's job (Step Function/engine retry config), not in-code
  loops — except idempotent token fetch (3 attempts, exponential backoff).

## 7. Module layout (engine-agnostic names)

| Module | Responsibility |
|---|---|
| entrypoint (engine-specific name) | arg parsing, wiring, exit codes |
| `config_loader.py` | YAML load (S3/local), env overlay (dotted-path deep-merge), runtime invariants |
| `parameter_utils.py` | typed validation + escaping substitution (R6–R10) |
| `snowflake_reader_*.py` | token fetch, connection, pushdown read (R11–R14) |
| `iceberg_writer_*.py` | catalog config, create-if-absent, modes, casts, audit cols (R15–R19) |
| `reconciliation.py` | recon rule execution (shared with /run-recon semantics) |
| `data_quality.py` | DQ check execution on target |
| `run_result.py` | structured logging + result document (R20–R22) |

## Conformance checklist (verify before declaring done)

- [ ] All R1–R23 implemented and traceable to code
- [ ] Zero product-specific literals in code
- [ ] Zero transformation logic (joins/filters/aggregations/derivations) in code
- [ ] No secret value can reach logs or exceptions
- [ ] No-parameters config runs unchanged end-to-end
- [ ] Same config + ENV + parameters → same behavior on every engine (modulo scale)

**Version history:** v1.0.0 — initial contract.
