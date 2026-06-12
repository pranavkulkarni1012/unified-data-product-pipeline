---
name: generate-step-function
description: >-
  Generates the AWS Step Functions ASL definition that orchestrates one data product's pipeline
  run (engine-specific task, parameter/ENV propagation, retry/catch, failure alerting, optional
  post-run Snowflake-registration refresh and QA hooks). Use whenever a product needs
  orchestration/scheduling wiring, or when its retry/alerting behavior changes.
---

# /generate-step-function — Product Orchestration (ASL)

Generate `pipelines/{product}/step_functions/{product}.asl.json` from a validated config.
One state machine per product; the machine is thin — compute happens in the engine job.

## Execution input contract (what callers/EventBridge pass)

```json
{ "env": "dev", "parameters": {"load_date": "2026-06-12"}, "config_path": null }
```
- `env` defaults to `"dev"` via a Pass state when absent; `parameters` defaults to `{}`;
  `config_path` default comes from Terraform-substituted definition variables
  (`${config_s3_uri}`) — overridable per execution for testing.

## State flow (canonical)

```
ResolveDefaults (Pass)
  → RunPipeline (engine task, .sync)
  → [optional] RefreshSnowflakeRegistration (only if target.snowflake_registration.enabled
        AND the platform runs refresh via orchestration — see generate-iceberg-ddl reference;
        typically a Lambda invoking ALTER ICEBERG TABLE ... REFRESH under a platform role)
  → [optional] RunRecon (when recon executes as a separate step rather than in-job;
        default: in-job, so omit)
  → Succeed
Catch(*) → NotifyFailure (SNS publish: product, env, run/execution id, error) → Fail
```

## Engine task patterns

| Engine | Resource | Key fields |
|---|---|---|
| glue | `arn:aws:states:::glue:startJobRun.sync` | `JobName: ${glue_job_name}` (Terraform var); `Arguments: {"--ENV.$": "$.env", "--parameters.$": "States.JsonToString($.parameters)", "--config_path.$": "$.config_path"}` — pass `--config_path` only when non-null (Choice or States.JsonMerge pattern) |
| emr | `arn:aws:states:::emr-serverless:startJobRun.sync` | entryPointArguments: `["--config_path", ..., "--env.$", "$.env", "--parameters.$", "States.JsonToString($.parameters)"]` |
| lambda | `arn:aws:states:::lambda:invoke` | Payload passes `config_path`, `env`, `parameters` natively (no JsonToString) |
| ecs | `arn:aws:states:::ecs:runTask.sync` | containerOverrides command array + `environment: [{Name: "ENV", "Value.$": "$.env"}]` |

## Retry/catch policy

- RunPipeline: `Retry` on transient errors (`States.Timeout`, throttling/service exceptions
  for the engine) — MaxAttempts from config `compute.<engine>.max_retries` (default 1),
  BackoffRate 2.0, IntervalSeconds 60. NO retry on validation/config errors — the job's
  fail-fast exits must surface, not loop.
- Every state has a Catch routing to NotifyFailure with `ResultPath: $.error`.
- Timeout: `TimeoutSeconds` on RunPipeline from config sla/timeout (sla_minutes × 60 when set).

## Conventions

- Name: `sfn-udp-{product}-{env}` (Terraform interpolates env).
- Terraform definition variables (`${...}` in the ASL template) for: job name/ARN, SNS topic
  ARN, default config S3 URI, refresh-lambda ARN. The ASL file in the repo is a template —
  document each variable at the top of the file in a `Comment` field.
- ASL `Comment` fields on every state — operations reads these at 3am.
- Scheduling itself (EventBridge rule from `runtime.schedule`) belongs to Terraform, not ASL.

Validate the result: JSON parses, all states reachable, all Catch paths terminate, every
`States.` intrinsic spelled correctly. If `statelint`/`asl-validator` is available run it;
otherwise walk the state graph manually and say so.
