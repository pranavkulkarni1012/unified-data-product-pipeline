---
name: generate-pipeline
description: >-
  Generates the generic, shared, config-driven pipeline code for a compute engine (Glue
  PySpark default; EMR, Lambda, ECS roadmap) that reads Snowflake via SQL pushdown and writes
  Iceberg on S3 via the Glue Catalog. Use whenever pipeline/ETL/job code is needed for a data
  product, when onboarding the first product on an engine, or when the runtime contract
  changes. Never use it to write product-specific transformation code — that lives in config SQL.
---

# /generate-pipeline — Generic Engine Pipeline Generator

Generate (or upgrade) the **one shared pipeline codebase per engine** that serves every data
product. Before writing any code, read `references/pipeline-contract.md` — it is the normative
runtime contract — then the engine reference for implementation specifics.

## The two iron rules

1. **No transformation logic in pipeline code.** The config's SQL executes *in Snowflake* via
   connector pushdown; the pipeline only moves the result set to Iceberg. If you find yourself
   writing a join, filter, aggregation, or column derivation in Python — stop; that belongs in
   config SQL. (Mechanical operations required by the contract — type alignment to the target
   schema, audit columns, merge plumbing — are not transformation logic.)
2. **Generic means generic.** No product name, table name, column name, or SQL appears in the
   code. Everything product-specific arrives via the config file at runtime.

## Procedure

1. Determine engine (caller provides it, usually from a config's `compute.engine`).
2. Read `references/pipeline-contract.md` + `references/<engine>.md`.
3. Engine status: `glue` is production-enabled. `emr`, `lambda`, `ecs` are roadmap — generate
   on explicit request only, and mark the output as roadmap in CONTRACT.md.
4. Generate into `pipelines/generic/{engine}/` exactly the file manifest from the engine
   reference. Every module gets focused docstrings and type hints; no dead code.
5. Write `pipelines/generic/{engine}/CONTRACT.md` recording: contract version (from
   pipeline-contract.md), engine, generation date, file manifest with one-line purpose each.
6. Self-review against the contract checklist (bottom of pipeline-contract.md), then run
   `python -m flake8` if available.

## Upgrades

If `pipelines/generic/{engine}/` already exists: compare its CONTRACT.md version with the
current contract version. Equal → do nothing and say so. Behind → regenerate, list every
behavioral difference, and warn loudly that ALL products on that engine are affected and the
full test suite must run before deployment.

## What this skill does NOT generate

Step Functions (→ `generate-step-function`), Terraform (→ `generate-terraform`), product tests
(pipeline-generator agent), DDL (→ `generate-iceberg-ddl`).
