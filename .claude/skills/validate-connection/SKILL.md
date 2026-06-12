---
name: validate-connection
description: >-
  Validates the Snowflake source-connection block of a UDP pipeline config: OAuth-only
  authentication, Secrets Manager token reference, read-only role conventions, proxy settings,
  account format, and per-environment overlay completeness. Optionally performs a live
  connectivity probe when credentials are genuinely available. Use whenever a config's source
  block is created or changed, or when a user reports Snowflake connectivity/auth issues with
  a pipeline.
---

# /validate-connection — Snowflake Connection Validation

Two modes: **static** (always) and **live probe** (only when explicitly requested AND
credentials/network are actually available — never block a run on missing connectivity).

**Input:** path to the config YAML (validates `source.connection` + its env overlays).

## Static checks

| # | Check | Severity |
|---|---|---|
| C1 | `auth.method == oauth`. Anything else (password, key-pair, externalbrowser) is a platform violation | ERROR |
| C2 | `auth.secret_name` present; looks like a Secrets Manager name/path (e.g. `udp/snowflake/oauth-token`), NOT a token value. Any string in the connection block that looks like a credential (JWT pattern, `ey...`, 40+ char base64, `password=`) | ERROR |
| C3 | `role` follows the read-only convention (`*_READ` suffix or platform-documented read-only role). A role named like `*_ADMIN`, `*_WRITE`, `SYSADMIN`, `ACCOUNTADMIN` | ERROR |
| C4 | `account` format: Snowflake account identifier (`orgname-accountname`), no `.snowflakecomputing.com` suffix, no protocol | ERROR |
| C5 | `proxy`: if present → host non-empty + port 1-65535; if the platform requires a proxy (corporate default: yes) and it's absent → flag | WARN (ERROR if platform mandates) |
| C6 | `warehouse` present and looks like a read/analytics warehouse (warn on names suggesting loading warehouses, e.g. `*_LOAD`, `*_ETL_WRITE`) | WARN |
| C7 | Env overlays: for each declared environment, connection-affecting overlay keys
(`source.connection.account`, `...database` etc.) resolve to real base paths; no env left
pointing at another env's account (e.g. dev overlay containing `-prod`) | ERROR |
| C8 | `session_parameters` contains only read-safe parameters (QUERY_TAG, TIMEZONE, etc.) — no `AUTOCOMMIT`, no write-affecting settings | WARN |

## Live probe (optional)

Run only when the caller asks AND `aws` CLI credentials + network are present. Never print the
token or any secret value.

1. `aws secretsmanager describe-secret --secret-id <resolved secret_name>` — existence +
   access only (`describe`, never `get-secret-value` unless a real connection test is requested).
2. Real connection test (requires `snowflake-connector-python`): retrieve token, connect with
   `authenticator='oauth'`, run `SELECT CURRENT_ROLE(), CURRENT_WAREHOUSE(), CURRENT_VERSION()`,
   then for each source table in the config SQL: `SELECT 1 FROM <table> LIMIT 1` to prove read
   access. Report grants missing per table. Close the connection. Route via proxy settings when
   configured.
3. Verify the effective role cannot write: `SHOW GRANTS TO ROLE <role>` and flag any
   INSERT/UPDATE/DELETE/OWNERSHIP privilege on mesh schemas.

## Output format

```
## validate-connection: <PASS | FAIL>  (static: n errors/m warnings; probe: run|skipped <why>)
| # | Check | Result | Detail |
...
### Findings
1. [ERROR][C3] source.connection.role "ROLE_DATAMESH_ADMIN" is not a read-only role — use the *_READ role for this domain
```

PASS requires zero static ERRORs; a skipped probe never causes failure (report it as skipped
with the reason). Findings cite exact YAML paths for mechanical auto-fix.
