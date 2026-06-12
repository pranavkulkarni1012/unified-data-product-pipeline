# Engine Reference: AWS ECS Fargate (Python + Pandas + PyIceberg) — ROADMAP (generate on explicit request only)

Implements pipeline-contract v1.0.0 for long-running pure-Python products (no Spark, no Lambda
timeout). Identical data path to the Lambda engine — DBAPI read, PyIceberg write — different
packaging and invocation.

## File manifest → `pipelines/generic/ecs/`

| File | Notes |
|---|---|
| `ecs_entrypoint.py` | `argparse`: `--config_path`, `--env` (fallback `ENV` env var), `--parameters` (JSON string). Exit code 0/1 per contract R22 |
| `config_loader.py`, `parameter_utils.py`, `snowflake_reader_pandas.py`, `iceberg_writer_pyiceberg.py`, `reconciliation.py`, `data_quality.py`, `run_result.py` | Byte-identical to the Lambda engine modules (shared library by design — divergence is a bug) |
| `Dockerfile` | `python:3.12-slim` base, non-root user, `requirements.txt` install, `ENTRYPOINT ["python","ecs_entrypoint.py"]` |
| `requirements.txt` | Same pins as Lambda reference |
| `CONTRACT.md` | `status: roadmap` |

## ECS-specific requirements

- Invocation: Step Function `ecs:runTask.sync` with `containerOverrides.command` carrying the
  contract args and `environment: [{name: ENV, value: $.env}]`.
- Task role = data-path permissions (secret, S3 prefix, Glue catalog); execution role = ECR
  pull + logs only. Keep them separate.
- Fargate sizing from config `compute.ecs` (validate cpu/memory is a legal Fargate combination).
- Logs: awslogs driver → CloudWatch; same structured JSON lines as all engines.
- Batch fetches like Lambda, but memory ceiling comes from task memory; same 80% guard.
