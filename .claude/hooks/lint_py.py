"""PostToolUse advisory hook: runs flake8 on edited .py files. Never blocks (always exit 0).

Output goes to stdout so the editing agent sees findings immediately and can fix them in the
same turn instead of waiting for the pipeline-generator lint loop.
"""
import json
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
        # Skip only if flake8 isn't importable by THIS interpreter (the one that runs -m flake8).
        if subprocess.run([sys.executable, "-c", "import flake8"],
                          capture_output=True).returncode != 0:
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
