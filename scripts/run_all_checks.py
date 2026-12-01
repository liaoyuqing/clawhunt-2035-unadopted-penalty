"""按顺序复跑全部检查，把原始输出写入 docs/checks，并汇总退出码。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / "docs" / "checks"
CHECKS.mkdir(parents=True, exist_ok=True)
ENV = dict(os.environ)
ENV["PYTHONIOENCODING"] = "utf-8"
ENV["PYTHONPATH"] = str(ROOT / "src")

STEPS = [
    ("pytest", [sys.executable, "-m", "pytest", "-q", "--disable-warnings", "-p", "no:asyncio"], "pytest-full.log"),
    ("generate_evidence", [sys.executable, "scripts/generate_evidence.py"], "evidence-run.log"),
    ("negative_control", [sys.executable, "scripts/negative_control.py"], "negative-control.log"),
]


def main() -> int:
    results: list[tuple[str, int]] = []
    for name, command, log_name in STEPS:
        completed = subprocess.run(
            command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=ENV,
        )
        output = completed.stdout + completed.stderr
        (CHECKS / log_name).write_text(output, encoding="utf-8")
        results.append((name, completed.returncode))
        print(f"{name} EXIT={completed.returncode} log=docs/checks/{log_name}")
    summary = CHECKS / "check-exitcodes.log"
    summary.write_text(
        "\n".join(f"{name}|{code}" for name, code in results) + "\n",
        encoding="utf-8",
    )
    failed = [name for name, code in results if code != 0]
    print("SUMMARY " + ("ALL CHECKS PASSED" if not failed else f"FAILED {failed}"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())