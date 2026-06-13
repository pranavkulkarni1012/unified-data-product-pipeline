"""PreToolUse guard: blocks Write/Edit of product config YAML containing Snowflake DML/DDL.

Platform rule: pipeline SQL is read-only (single CTE-based SELECT). This hook is the last
line of defense behind /validate-sql and /validate-config. Fail-open by design: any internal
error exits 0 so a broken hook never blocks legitimate work (validation skills still catch
violations).

Scope: only the fields that actually carry pipeline SQL are scanned — `query.sql` and each
reconciliation rule's `source_sql` / `target_sql`. Scanning the whole YAML as one blob produced
false positives on legitimate prose (e.g. a `description:` mentioning a `CREATE TABLE` the product
replaces). When the payload doesn't parse as a full config (an Edit passes only a fragment, or
PyYAML is unavailable), we fall back to scanning the raw text so coverage is never silently lost.

The FORBIDDEN patterns below are a deliberately narrow, statement-shaped SUBSET of the canonical
forbidden-verb list in validate-sql S1 / validate-config check #3 (INSERT, UPDATE, DELETE, MERGE,
CREATE, DROP, ALTER, TRUNCATE, CALL, COPY, PUT, GET, USE, GRANT, REVOKE, SET, BEGIN, COMMIT,
EXECUTE). Verbs without a reliable statement shape here (PUT/GET/USE/SET/BEGIN/COMMIT/EXECUTE) are
intentionally left to the two validation skills, which are the primary enforcement; this hook only
catches the unambiguous DML/DDL shapes as defense in depth.

Exit codes: 0 = allow, 2 = block (reason on stderr).
"""
import json
import re
import sys

try:
    import yaml
except Exception:  # PyYAML not installed — degrade to raw-text scanning below
    yaml = None


# Statement-shaped patterns (verb + characteristic continuation) to avoid false positives on
# column names like "created_dt" or prose mentioning the words.
FORBIDDEN = [
    (r"\bINSERT\s+(OVERWRITE\s+)?INTO\b", "INSERT INTO"),
    (r"\bUPDATE\s+[\w\".]+\s+SET\b", "UPDATE ... SET"),
    (r"\bDELETE\s+FROM\b", "DELETE FROM"),
    (r"\bMERGE\s+INTO\b", "MERGE INTO"),
    (r"\bCREATE\s+(OR\s+REPLACE\s+)?(TEMP(ORARY)?\s+|TRANSIENT\s+)?(TABLE|VIEW|SCHEMA|DATABASE|STAGE|TASK|STREAM|PROCEDURE|FUNCTION)\b", "CREATE <object>"),
    (r"\bDROP\s+(TABLE|VIEW|SCHEMA|DATABASE|STAGE|TASK|STREAM)\b", "DROP <object>"),
    (r"\bALTER\s+(TABLE|VIEW|SCHEMA|DATABASE|SESSION|WAREHOUSE|ACCOUNT)\b", "ALTER <object>"),
    (r"\bTRUNCATE\s+TABLE\b", "TRUNCATE TABLE"),
    (r"\bCOPY\s+INTO\b", "COPY INTO"),
    (r"\bGRANT\s+\w+.*\bTO\s+ROLE\b", "GRANT ... TO ROLE"),
    (r"\bCALL\s+[\w\".]+\s*\(", "CALL procedure"),
]

GUARDED_PATH = re.compile(r"(^|[\\/])configs[\\/].+\.ya?ml$|[\\/]\d{2}-config\.ya?ml$", re.IGNORECASE)


def extract_sql_strings(doc):
    """Return the list of SQL-bearing strings from a parsed config dict.

    Covers `query.sql` and each reconciliation rule's `source_sql` / `target_sql`. Tolerant of
    reconciliation being either a `{rules: [...]}` mapping or a bare list of rules.
    """
    out = []
    if not isinstance(doc, dict):
        return out
    query = doc.get("query")
    if isinstance(query, dict) and query.get("sql"):
        out.append(str(query["sql"]))
    recon = doc.get("reconciliation")
    if isinstance(recon, dict):
        rules = recon.get("rules") or []
    elif isinstance(recon, list):
        rules = recon
    else:
        rules = []
    for rule in rules:
        if isinstance(rule, dict):
            for key in ("source_sql", "target_sql"):
                if rule.get(key):
                    out.append(str(rule[key]))
    return out


def strip_sql_comments(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", "", sql)
    sql = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    return sql


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        if payload.get("tool_name") not in ("Write", "Edit"):
            return 0
        tool_input = payload.get("tool_input", {})
        path = tool_input.get("file_path", "")
        if not GUARDED_PATH.search(path):
            return 0
        text = tool_input.get("content") or tool_input.get("new_string") or ""

        # Prefer scanning only the SQL-bearing fields of a parsed config. Fall back to scanning
        # the raw text whenever we can't isolate those fields — PyYAML unavailable, non-mapping
        # YAML, or an Edit fragment that doesn't carry the query/reconciliation structure — so
        # coverage is never silently lost. The structured path is what prevents false positives
        # on prose (a complete config's clean query.sql is found, so its description is not scanned).
        candidates = []
        if yaml is not None:
            try:
                parsed = yaml.safe_load(text)
            except Exception:
                parsed = None
            if isinstance(parsed, dict):
                candidates = extract_sql_strings(parsed)
        if not candidates:
            candidates = [text]

        for sql in candidates:
            scanned = strip_sql_comments(sql)
            for pattern, label in FORBIDDEN:
                if re.search(pattern, scanned, re.IGNORECASE):
                    sys.stderr.write(
                        f"BLOCKED by dml_guard: config '{path}' contains forbidden statement "
                        f"pattern [{label}] in pipeline SQL. Pipeline SQL must be a single "
                        f"read-only CTE-based SELECT (see CLAUDE.md hard constraints and "
                        f"/validate-sql). If this is a false positive, restructure the SQL or "
                        f"raise it with the platform team.\n"
                    )
                    return 2
        return 0
    except Exception:
        return 0  # fail-open: never block on hook malfunction


if __name__ == "__main__":
    sys.exit(main())
