# Engine Reference: AWS Glue (PySpark) — DEFAULT, production-enabled

Implements pipeline-contract v1.0.0 on AWS Glue 5.0 (Spark 3.5, Python 3.11).

## File manifest → `pipelines/generic/glue/`

| File | Notes |
|---|---|
| `glue_job.py` | Entrypoint: `getResolvedOptions(sys.argv, ["JOB_NAME","config_path","ENV"])` + optional `--parameters` (probe `sys.argv` before resolving — getResolvedOptions throws on missing optional args). GlueContext + Job init/commit. Job bookmarks disabled (runs are config/parameter-scoped, not bookmark-scoped). |
| `config_loader.py` | boto3 S3 get for `s3://` paths, open() otherwise; `yaml.safe_load`; dotted-path overlay merge; runtime invariants (contract R5) |
| `parameter_utils.py` | Contract R6–R10 exactly |
| `snowflake_reader_spark.py` | See "Snowflake read" below |
| `iceberg_writer_spark.py` | See "Iceberg write" below |
| `reconciliation.py` | Spark variant: target side via Spark SQL on the Iceberg table; source side returns the rendered SQL for execution through the same Snowflake reader |
| `data_quality.py` | Checks compiled to Spark SQL aggregations against the target table |
| `run_result.py` | print() JSON lines (Glue → CloudWatch); optional S3 result put |
| `CONTRACT.md` | Version stamp + manifest |

## Job configuration (Terraform sets these; document them in CONTRACT.md)

- `--datalake-formats iceberg` (Glue-native Iceberg jars)
- `--conf` chained spark conf (single `--conf` arg, `--conf`-separated continuation):
  ```
  spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions
  spark.sql.catalog.glue_catalog=org.apache.iceberg.spark.SparkCatalog
  spark.sql.catalog.glue_catalog.catalog-impl=org.apache.iceberg.aws.glue.GlueCatalog
  spark.sql.catalog.glue_catalog.io-impl=org.apache.iceberg.aws.s3.S3FileIO
  spark.sql.catalog.glue_catalog.warehouse=<s3 warehouse root for the env>
  ```
- Snowflake connectivity: prefer a **Glue Connection** of type Snowflake (or marketplace
  connector) attached to the job; alternatively `--extra-jars` with `spark-snowflake` +
  `snowflake-jdbc`. PIN versions at generation time — verify the current compatible pair for
  Glue 5.0/Spark 3.5 from Snowflake's compatibility matrix and record the chosen versions in
  CONTRACT.md. Do not hardcode stale versions from memory.
- `--ENV` and `--config_path` set in `default_arguments` by Terraform per environment;
  `--parameters` passed per-run by Step Function.

## Snowflake read (contract R11–R14)

```python
sfOptions = {
    "sfURL": f"{account}.snowflakecomputing.com",
    "sfWarehouse": warehouse, "sfRole": role,
    "sfDatabase": database, "sfSchema": schema,
    "sfAuthenticator": "oauth", "sfToken": token,        # token from Secrets Manager, runtime only
    # proxy when configured:
    "use_proxy": "true", "proxy_host": host, "proxy_port": str(port),
}
df = (spark.read.format("net.snowflake.spark.snowflake")
      .options(**sfOptions)
      .option("query", substituted_sql)      # <-- entire transformation runs IN Snowflake
      .load())
```
- `autopushdown` stays default; the `query` option ships the full statement regardless.
- Set `QUERY_TAG` via `sfOptions["sfQueryTag"]`-equivalent session parameter when configured.
- Column-name caution: Snowflake returns quoted-identifier case verbatim; align DataFrame
  column names to `target.schema.columns` names case-sensitively before writing.

## Iceberg write (contract R15–R19)

- Identifier: `glue_catalog.{database}.{table}`.
- Create-if-absent: build DDL from config schema (delegate semantics to
  `generate-iceberg-ddl` reference; code path uses `CREATE TABLE IF NOT EXISTS ... USING iceberg`).
- `overwrite` → `df.writeTo(ident).overwritePartitions()` only when partition-scoped overwrite
  is explicitly configured (future); default full refresh: `spark.sql(f"DELETE FROM {ident}")`
  is forbidden — use `df.createOrReplaceTempView("src"); spark.sql(f"INSERT OVERWRITE {ident} SELECT * FROM src")`
  or `.writeTo(ident).replace()` semantics. One atomic snapshot.
- `append` → `df.writeTo(ident).append()`.
- `merge` → temp **view** + `MERGE INTO {ident} t USING src s ON <merge_keys equality>
  WHEN MATCHED THEN UPDATE SET <non-key cols incl. audit> WHEN NOT MATCHED THEN INSERT *`.
- Cast to declared schema with explicit `cast()` per column; audit columns appended last.

## Sizing defaults

`G.2X` × 10 workers, timeout 120 min, max_retries 1 — overridden by config `compute.glue`.

## Glue-specific gotchas to encode in generated code

- `getResolvedOptions` requires args present; optional args need a `sys.argv` membership check.
- Reserved job arg names start with `--`; `--parameters` JSON must be passed as one string.
- Spark↔Snowflake decimal: NUMBER(38,0) arrives as decimal(38,0) — never autocast to long.
- Iceberg `MERGE INTO` requires the SparkSessionExtensions conf (silently absent otherwise).
- CloudWatch logging: plain `print()` of JSON lines is the reliable path in Glue.
