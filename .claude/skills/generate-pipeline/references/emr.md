# Engine Reference: AWS EMR (PySpark) — ROADMAP (generate on explicit request only)

Implements pipeline-contract v1.0.0 on EMR Serverless (preferred) or EMR on EC2.
Use case: > 100 GB per run, custom Spark configuration, GPU workloads.

## Differences from Glue (everything else follows glue.md patterns)

| Aspect | EMR |
|---|---|
| Entrypoint | `emr_job.py` — plain `SparkSession.builder` (NO GlueContext), `argparse` for `--config_path`, `--ENV`, `--parameters` (flag name `--ENV`, matching the runtime contract on every engine) |
| Iceberg jars | `--packages`/`--jars` org.apache.iceberg `iceberg-spark-runtime-3.5_2.12` + `iceberg-aws-bundle`; same `glue_catalog` SparkCatalog conf as Glue (GlueCatalog + S3FileIO) so identifiers stay identical |
| Snowflake connector | `spark-snowflake` + `snowflake-jdbc` via `--packages`; pin verified-compatible versions at generation time and record in CONTRACT.md |
| Submission | Step Function `emr-serverless:startJobRun.sync` with `entryPointArguments` carrying the three contract args |
| Logging | spark log4j JSON + CloudWatch via EMR serverless log config |
| ENV propagation | `--ENV` argparse argument (Step Function passes `$.env`) |

## File manifest → `pipelines/generic/emr/`

`emr_job.py`, `config_loader.py`, `parameter_utils.py`, `snowflake_reader_spark.py`,
`iceberg_writer_spark.py`, `reconciliation.py`, `data_quality.py`, `run_result.py`,
`CONTRACT.md` — the six shared modules must be byte-identical to the Glue versions wherever
GlueContext is not involved (they are engine-agnostic by design; divergence is a bug).

## EMR-specific requirements

- Serverless application sizing from config `compute.emr` (driver/executor size, max capacity).
- IAM: job execution role mirrors the Glue job role scope (see generate-terraform skill).
- Mark CONTRACT.md with `status: roadmap` until the platform team enables EMR for production.
