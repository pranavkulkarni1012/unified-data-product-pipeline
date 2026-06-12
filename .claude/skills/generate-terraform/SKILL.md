---
name: generate-terraform
description: >-
  Generates Terraform for Unified Data Product infrastructure: reusable modules (Glue job /
  engine resources, Step Function, least-privilege IAM, monitoring/alerting, EventBridge
  scheduling) and per-environment roots (dev/test/prod, S3 backend + DynamoDB locking) wired
  from a product's config YAML. Use whenever infrastructure, IAM roles, schedules, or alarms
  are needed for a data product, or when modules must be extended. Terraform is this
  platform's only IaC tool.
---

# /generate-terraform — UDP Infrastructure as Code

Generate/extend the shared module library and instantiate products per environment. Modules
are shared assets: extend capabilities, never fork per product.

## Layout (normative)

```
terraform/
├── modules/
│   ├── glue_job/        # job def, default_arguments (--ENV, --config_path, iceberg confs,
│   │                    # connector wiring per generate-pipeline glue reference), connection
│   ├── step_function/   # state machine from ASL template + definition variables,
│   │                    # EventBridge schedule rule (from runtime.schedule), execution role
│   ├── iam/             # job role + sfn role factories (see IAM matrix below)
│   ├── monitoring/      # CloudWatch alarms (job failure, sfn execution failure, duration>SLA),
│   │                    # SNS topic/subscription wiring
│   └── (emr_serverless/ | lambda_pipeline/ | ecs_pipeline/ — only when those engines activate)
└── environments/
    └── {dev|test|prod}/
        ├── backend.tf       # S3 state bucket + DynamoDB lock table (per-env account)
        ├── providers.tf     # pinned AWS provider, default_tags (product, domain, env, managed-by)
        ├── main.tf          # shared/platform lookups (config bucket, alert topic)
        ├── variables.tf / terraform.tfvars
        └── products/{product}.tf   # one file per product: module instantiations
```

## Wiring a product (`products/{product}.tf`)

Read the product config; resolve the env overlay for THIS environment; instantiate:
1. `module "{product}_iam"` — roles per the matrix.
2. `module "{product}_glue_job"` (or engine equivalent) — sizing from `compute.*`,
   `--config_path` pointing at the deployed config object (convention:
   `s3://udp-configs-{env}/configs/{product}.yaml` — CI uploads `configs/{product}.yaml`),
   `--ENV {env}`.
3. `module "{product}_sfn"` — ASL template path, definition variables, schedule from
   `runtime.schedule` (EventBridge rule disabled by default in dev — explicit opt-in).
4. `module "{product}_monitoring"` — alarms bound to the job + state machine, SNS topic from
   `runtime.alerting` overlay.

## IAM matrix (least privilege — scope every statement to ARNs)

| Principal | Allow | On |
|---|---|---|
| Job role | s3:GetObject | config object only |
| | secretsmanager:GetSecretValue | the product's `auth.secret_name` only |
| | s3 Get/Put/Delete/List | the product's `target.s3_location` prefix only |
| | glue catalog (Get*/Create Table/UpdateTable) | the target database + table only |
| | logs/cloudwatch metrics | job log groups |
| Sfn role | glue:StartJobRun/GetJobRun (or engine equivalent), sns:Publish, lambda:InvokeFunction (refresh hook) | the specific resources |
| EventBridge role | states:StartExecution | the product state machine |

`*` resources only where AWS forces it (e.g. some Glue/logs actions) — comment each occurrence
with the reason.

## Rules

- Pin provider + module versions; `required_version` for Terraform.
- No secret VALUES in tf/tfvars — only names/ARN references. No real account IDs in committed
  files; per-env tfvars carry them and are listed in README as deployment-time inputs.
- Tags on everything: `product`, `domain`, `env`, `managed_by = "udp-factory"`, `owner`.
- Validation sequence after generating: `terraform fmt -recursive` → `terraform validate`
  (use `terraform init -backend=false` for validate when no backend access) → `terraform plan`
  only with real credentials. Report exactly which steps ran.
- Deployment policy is the infra-agent's to enforce (dev-only conditional apply, prod = PR);
  this skill only generates and validates.
