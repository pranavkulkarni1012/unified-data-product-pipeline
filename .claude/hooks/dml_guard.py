"""PreToolUse guard: blocks Write/Edit of product config YAML containing Snowflake DML/DDL.

Platform rule: pipeline SQL is read-only (single CTE-based SELECT). This hook is the last
line of defense behind /validate-sql and /validate-config. Fail-open by design: any internal
error exits 0 so a broken hook never blocks legitimate work (validation skills still catch
violations).

Exit codes: 0 = allow, 2 = block (reason on stderr).
"""
import json
import re
import sys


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
        # Strip SQL comments before matching; quoted identifiers/strings stay (patterns are
        # statement-shaped, so quoted occurrences rarely match).
        text = re.sub(r"--[^\n]*", "", text)
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
        for pattern, label in FORBIDDEN:
            if re.search(pattern, text, re.IGNORECASE):
                sys.stderr.write(
                    f"BLOCKED by dml_guard: config '{path}' contains forbidden statement "
                    f"pattern [{label}]. Pipeline SQL must be a single read-only CTE-based "
                    f"SELECT (see CLAUDE.md hard constraints and /validate-sql). If this hit "
                    f"a false positive (e.g. inside a string), restructure the SQL or raise "
                    f"it with the platform team.\n"
                )
                return 2
        return 0
    except Exception:
        return 0  # fail-open: never block on hook malfunction


if __name__ == "__main__":
    sys.exit(main())
