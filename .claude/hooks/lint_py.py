"""PostToolUse advisory hook: runs flake8 on edited .py files. Never blocks (always exit 0).

Output goes to stdout so the editing agent sees findings immediately and can fix them in the
same turn instead of waiting for the pipeline-generator lint loop.
"""
import json
import shutil
import subprocess
import sys


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        if payload.get("tool_name") not in ("Write", "Edit"):
            return 0
        path = payload.get("tool_input", {}).get("file_path", "")
        if not path.endswith(".py") or ".claude" in path:
            return 0
        if shutil.which("flake8") is None and shutil.which("python") is None:
            return 0
        result = subprocess.run(
            [sys.executable, "-m", "flake8", "--max-line-length", "120", path],
            capture_output=True, text=True, timeout=30,
        )
        if result.stdout.strip():
            print(f"[lint_py advisory] flake8 findings for {path}:\n{result.stdout.strip()}")
        return 0
    except Exception:
        return 0


if __name__ == "__main__":
    sys.exit(main())
