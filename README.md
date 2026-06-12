# Unified Data Product Pipeline Factory

An AI-driven SDLC for building **Analytical / Unified Data Products** on a data mesh
(AWS + Snowflake + Apache Iceberg), powered by Claude Code skills and subagents.

## How it works

1. **You write a spec** — copy `templates/spec-template.md`, fill it in (sources, transformation
   logic, target, refresh, DQ expectations). See `templates/examples/customer_order_360-spec.md`.
2. **You run the factory** — in Claude Code:
   ```
   /run-sdlc specs/my_product-spec.md --env dev
   ```
3. **The orchestrator chains 7 subagents** — requirement parsing → technical spec → config
   generation → Iceberg DDL → pipeline/Step Function generation → Terraform → QA validation.
4. **The durable output is a config file** (`configs/{product}.yaml`) containing the full
   transformation SQL. Pipeline code is generic and shared — only the config differs per product.

## Architecture in one paragraph

Core Data Products live as Iceberg tables on S3, registered in Snowflake as unmanaged Iceberg
tables. A UDP pipeline reads from Snowflake — the config's CTE-based SQL is pushed down so all
joins/aggregations execute in Snowflake — and writes the result as an Iceberg v2 table on S3 via
the Glue Catalog. The new table is then registered back into Snowflake so it is consumable like
any other product. Pipelines accept three inputs: a config path, an environment, and optional
runtime parameters (`${param}` placeholders in the SQL).

## Key components

| Component | Where | Purpose |
|---|---|---|
| Orchestrator | `.claude/skills/run-sdlc/` | `/run-sdlc` entry point; chains all stages |
| Subagents (7) | `.claude/agents/` | One per SDLC stage |
| Config schema | `.claude/skills/validate-config/references/config.schema.json` | Single source of truth for config structure |
| SQL standards | `.claude/skills/validate-sql/` | CTE-only, read-only, parameterized SQL rules |
| Engine references | `.claude/skills/generate-pipeline/references/` | Glue (default), EMR, Lambda, ECS |
| Iceberg DDL | `.claude/skills/generate-iceberg-ddl/` | Glue-catalog DDL + Snowflake registration |
| Guardrail hook | `.claude/hooks/dml_guard.py` | Blocks config writes containing Snowflake DML/DDL |

## Guardrails

Enforced at four layers: `CLAUDE.md` instructions, a PreToolUse hook (DML/DDL guard on config
writes), validation skills (`/validate-config`, `/validate-sql`, `/validate-connection`), and
agent logic (e.g. infra-agent never auto-applies Terraform to prod).

## What is intentionally NOT here yet

Actual pipeline code, Terraform, and Step Function definitions are **generated on demand** by
the skills/agents — this repo currently contains only the factory (skills, agents, schemas,
templates). Run `/run-sdlc` against a spec to produce the first product.
