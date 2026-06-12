# Unified Data Product (UDP) Pipeline Factory

This repository is an AI-driven SDLC factory that turns a **markdown specification** into a
fully validated, config-driven **Analytical / Unified Data Product** pipeline on AWS.

## Platform context

- Producers on the data mesh publish **Core Data Products** as Apache **Iceberg** tables on S3,
  registered in **Snowflake** as *unmanaged* (externally managed) Iceberg tables.
- UDPs are built by **reading from Snowflake** (joins/aggregations execute in Snowflake via
  query pushdown) and **writing Iceberg tables on S3** via the AWS Glue Catalog.
- Every new UDP is registered back into Snowflake (unmanaged Iceberg) so consumers can query it
  like any other data product.

## The Iron Rule

**Zero transformation logic in pipeline code.** All joins, aggregations, filters, and business
rules live in the SQL inside the product's config YAML (`configs/{product}.yaml`). Pipeline code
is generic, shared across ALL products, and parameterized only by: config path, environment, and
runtime parameters. If a task seems to require product-specific code, the answer is always:
put it in the config SQL instead.

## Hard constraints (non-negotiable)

| Area | Rule |
|---|---|
| Snowflake | **Read-only.** No INSERT/UPDATE/DELETE/MERGE/DDL ever executed against Snowflake by pipelines. |
| Auth | Snowflake **OAuth only** — token from AWS Secrets Manager. No passwords, no key-pair, no inline credentials anywhere. |
| Proxy | Corporate proxy settings honored whenever `source.connection.proxy` is present in config. |
| Target | Apache **Iceberg format-version 2** on S3 via **Glue Catalog** only. No Hive/Delta/Hudi. |
| SQL | Single statement, CTE-based (`staging_* → curated → final SELECT`), no temp/transient tables, fully-qualified double-quoted identifiers, `${param}` placeholders for runtime values. |
| IaC | **Terraform only** (no CDK/CloudFormation/Pulumi). Remote state S3 + DynamoDB lock. Prod is **never** auto-applied — PR with plan output. |
| Secrets | Never hardcode or print credentials, tokens, account IDs in generated artifacts. |
| Environments | `dev`, `test`, `prod` (lowercase canonical; `--ENV` arg accepts any case). Separate AWS accounts per env; env-specific values come from the config's `runtime.environments` overlay, never from code. |

## SDLC stage flow

Entry point: `/run-sdlc <spec.md> [--env dev] [--engine glue]`. Stages 1–4 are **hard stops**
(abort run on failure); stages 5–7 **continue on fail** (collect issues, report at the end).

| # | Stage | Subagent | Output artifact |
|---|---|---|---|
| 0 | Initialize run | (orchestrator skill) | `artifacts/{run_id}/00-run-manifest.json` |
| 1 | Parse requirements | `requirement-parser` | `01-requirements.json` |
| 2 | Technical spec | `spec-generator` | `02-spec.json` |
| 3 | Pipeline config | `config-generator` | `03-config.yaml` → `configs/{product}.yaml` |
| 4 | Iceberg DDL | `iceberg-ddl-generator` | `04-ddl/` → `ddl/{product}/` |
| 5 | Pipeline code | `pipeline-generator` | `05-code/` → `pipelines/` |
| 6 | Infrastructure | `infra-agent` | `06-infra/` → `terraform/` |
| 7 | Validation (QA) | `qa-agent` | `07-validation-report.json` |

## Directory layout

```
templates/            Spec template + worked example (input format)
artifacts/{run_id}/   Per-run numbered artifacts (01..07)
configs/              Durable product configs (YAML + SQL) — THE product definition
ddl/{product}/        Iceberg + Snowflake-registration DDL per product
pipelines/generic/{engine}/      Shared pipeline code (one per engine, all products)
pipelines/{product}/  step_functions/, tests/, recon/
terraform/            modules/ + environments/{dev,test,prod}/
.claude/agents/       7 subagents (see stage table)
.claude/skills/       Skills: run-sdlc, validate-config, validate-sql, validate-connection,
                      generate-iceberg-ddl, generate-pipeline, generate-step-function,
                      generate-terraform, run-recon
.claude/hooks/        Guardrail scripts (DML guard on config writes)
```

## Conventions

- Product names: `snake_case`; target table name == product name.
- Default compute engine: **glue** (Glue 5.0, PySpark). `emr`, `lambda`, `ecs` are defined in the
  framework but roadmap-gated — see `.claude/skills/generate-pipeline/references/`.
- Runtime contract for every pipeline: `--config_path <s3|local> --ENV <env> --parameters '<json>'`.
- The canonical config schema lives at
  `.claude/skills/validate-config/references/config.schema.json` — every generator and validator
  must conform to it. Do not invent config fields outside the schema.
