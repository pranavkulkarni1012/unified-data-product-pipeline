---
name: run-sdlc
description: >-
  End-to-end orchestrator for building a Unified/Analytical Data Product from a markdown spec
  file: chains requirement parsing, technical spec, config generation, Iceberg DDL, pipeline +
  Step Function generation, Terraform, and QA validation. Use this whenever the user wants to
  build, generate, onboard, or update a data product / UDP / ADP from a spec — including
  requests phrased as "create the pipeline for <spec>", "onboard this dataset", or "run the
  SDLC". Also use it to resume or re-run individual stages of a previous run.
---

# /run-sdlc — Unified Data Product SDLC Orchestrator

Turn a markdown specification into a complete, validated, config-driven data product. You are
the orchestrator: you initialize the run, spawn one subagent per stage **in sequence** (each
stage consumes the previous artifact), enforce stop policy, and write the final summary. You do
not do the stages' work yourself.

## Arguments

```
/run-sdlc <spec-path.md> [--env dev] [--engine glue|emr|lambda|ecs] [--stages 1-7]
          [--resume <run_id>] [--apply-infra] [--qa-mode live|dry-run] [--publish-confluence]
```

- `spec-path` (required unless `--resume`): the markdown spec. If the user gave a Jira key
  instead, pass it through — stage 1 handles both.
- `--env` (default `dev`): primary environment for plan/QA. Configs always cover all declared envs.
- `--engine`: override the spec's engine hint (record the override in the manifest).
- `--stages`: subset, e.g. `3-7` (requires `--resume` or existing artifacts for prior stages).
- `--resume <run_id>`: continue an existing run from its first incomplete stage (read the manifest).
- `--apply-infra`: allow stage 6 to apply in dev (still subject to its no-destroy policy).
- `--qa-mode` (default `dry-run`): stage 7 execution mode.

## Stage 0 — Initialize

1. Generate `run_id`: `udp-<UTC yyyyMMdd-HHmmss>-<4 hex chars>` (use whichever shell the host provides):
   - PowerShell: `"udp-" + (Get-Date -AsUTC -Format yyyyMMdd-HHmmss) + "-" + (-join ((48..57)+(97..102) | Get-Random -Count 4 | % {[char]$_}))`
   - Bash: `echo "udp-$(date -u +%Y%m%d-%H%M%S)-$(head -c2 /dev/urandom | xxd -p)"`
2. Create `artifacts/{run_id}/` and write `00-run-manifest.json`:
   ```json
   {"run_id": "...", "spec_path": "...", "env": "dev", "engine_override": null,
    "options": {...}, "started_at": "<UTC ISO>",
    "stages": {"1": {"status": "pending"}, "2": {"status": "pending"}, "3": {"status": "pending"},
               "4": {"status": "pending"}, "5": {"status": "pending"}, "6": {"status": "pending"},
               "7": {"status": "pending"}}}
   ```
3. Verify the spec file exists and is readable. If not, stop here with a clear message.

## Stages 1–7 — Spawn subagents sequentially

Spawn each via the Agent tool with `subagent_type` set to the agent name. **Wait for each stage
and apply stop policy before the next.** After each stage: set its manifest entry to
`passed`/`failed` with a one-line summary and the artifact path, then persist the manifest.
Update the user with a brief progress line per stage.

| # | subagent_type | Prompt must include | Stop policy |
|---|---|---|---|
| 1 | `requirement-parser` | spec_path, run_id, artifacts_dir | **hard stop** |
| 2 | `spec-generator` | path to 01-requirements.json, run_id, env, `publish_confluence` flag | **hard stop** |
| 3 | `config-generator` | path to 02-spec.json, run_id, env | **hard stop** |
| 4 | `iceberg-ddl-generator` | path to 03-config.yaml, run_id | **hard stop** |
| 5 | `pipeline-generator` | path to 03-config.yaml, run_id, env | continue on fail |
| 6 | `infra-agent` | path to 03-config.yaml, run_id, env, `apply: <bool from --apply-infra>` | continue on fail |
| 7 | `qa-agent` | path to 03-config.yaml, run_id, env, mode from --qa-mode, parameters if user supplied | continue on fail |

Prompt template (adapt per row):

```
Stage <N> of UDP SDLC run <run_id>.
Input: <input artifact path(s)>
artifacts_dir: artifacts/<run_id>/
env: <env>   [stage-specific extras]
Follow your agent instructions exactly. Return your final report.
```

**Why this stop policy:** stages 1–4 produce the product *definition* — downstream work on a
broken definition is worthless, so abort. Stages 5–7 produce *machinery and evidence* — partial
results still have value, so collect failures and keep going.

A hard-stop failure: mark the stage `failed` in the manifest, mark later stages `skipped`,
and report what failed, the agent's failure details, and exactly how to resume
(`/run-sdlc --resume <run_id>` after fixing the spec/issue).

If an engine override or a non-`glue` engine is in play, pass it explicitly in the stage 2
prompt ("engine pinned by user: X") so selection logic doesn't override it.

## Resume logic

`--resume <run_id>`: read the manifest; re-verify the artifacts of `passed` stages exist; run
from the first stage that is not `passed`. With `--stages N-M`, run only that range but verify
inputs for stage N exist first.

## Final summary (always produce, even on hard stop)

```
## UDP SDLC Run <run_id> — <PASSED | PASSED WITH ISSUES | FAILED AT STAGE N>
Product: <name>   Engine: <engine>   Env: <env>   Write mode: <mode>
| Stage | Status | Key output |
|---|---|---|
... one row per stage ...
Durable outputs: configs/<product>.yaml, ddl/<product>/, pipelines/..., terraform/...
Issues to address: <numbered list from continue-on-fail stages + open_questions from stage 1/2>
Next steps: <deploy instructions / resume command / nothing>
```

## Ground rules

- Never run stages in parallel — every stage consumes its predecessor's artifact.
- Never edit a stage's artifact yourself to "help it along"; re-run the stage instead.
- The platform's hard constraints (CLAUDE.md) bind you too: if the user asks for something that
  violates them (e.g. "skip validation", "write back to Snowflake"), decline that part and say why.
