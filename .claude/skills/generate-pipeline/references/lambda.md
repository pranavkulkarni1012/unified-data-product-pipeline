# Engine Reference: AWS Lambda (Python + Pandas + PyIceberg) — ROADMAP (generate on explicit request only)

Implements pipeline-contract v1.0.0 for small/fast products: result set < 1 GB, runtime < 15 min.

## File manifest → `pipelines/generic/lambda/`

| File | Notes |
|---|---|
| `lambda_handler.py` | `handler(event, context)`: contract inputs from `event["config_path"]`, `event["env"]` (fallback `ENV` env var, default dev), `event["parameters"]` (native dict — no JSON-string parsing needed) |
| `config_loader.py` / `parameter_utils.py` | Identical logic to Spark engines (engine-agnostic) |
| `snowflake_reader_pandas.py` | `snowflake-connector-python` DBAPI: connect (authenticator="oauth", token from Secrets Manager, proxy via `proxy_host`/`proxy_port` connector args), `cursor.execute(substituted_sql)`, `fetch_pandas_all()` |
| `iceberg_writer_pyiceberg.py` | PyIceberg `GlueCatalog`: `catalog.load_table()` / `create_table()` from config schema; `overwrite` → `table.overwrite(arrow_table)`, `append` → `table.append(arrow_table)`, `merge` → PyIceberg upsert if available in the pinned version — VERIFY at generation time; if not available, fail config validation for merge-mode products on lambda (do not hand-roll merge in pandas) |
| `reconciliation.py` / `data_quality.py` | Pandas/PyIceberg variants; target-side scans via PyIceberg `table.scan(...)` to Arrow |
| `run_result.py` | structured JSON via `print` → CloudWatch; result doc returned as handler response |
| `requirements.txt` | pinned: snowflake-connector-python, pyiceberg[glue], pyarrow, pyyaml, boto3 — verify current compatible pins at generation time |
| `CONTRACT.md` | `status: roadmap` |

## Constraints to enforce in generated code

- Memory guard: refuse configs whose `compute.lambda.memory_mb` < 2× estimated result size when
  an estimate exists; stream fetches in batches (`fetch_pandas_batches()`) and fail gracefully
  at 80% memory rather than OOM-killing.
- 15-minute ceiling: emit elapsed warnings at 10 min; the Step Function owns retry.
- Packaging: container image or layer — decided by generate-terraform, not here.
- Arrow is the interchange: pandas only where the connector returns it; convert once.
