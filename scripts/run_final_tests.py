#!/usr/bin/env python3
"""运行完整单元测试并保存原始日志与结构化回执。"""
import json
import platform
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"


def main():
    OUT.mkdir(exist_ok=True)
    command = [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", str(ROOT), "-v"]
    started = datetime.now().astimezone()
    completed = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    finished = datetime.now().astimezone()
    log = completed.stdout + completed.stderr
    (OUT / "unittest-final.log").write_text(log, encoding="utf-8")
    match = re.search(r"Ran (\d+) tests in ([0-9.]+)s", log)
    summary = {"command": ["python", *command[1:-2], ".", "-v"], "cwd": ".", "exit_code": completed.returncode,
               "started_at": started.isoformat(timespec="seconds"), "finished_at": finished.isoformat(timespec="seconds"),
               "tests": int(match.group(1)) if match else None,
               "seconds_reported": float(match.group(2)) if match else None,
               "ok": completed.returncode == 0 and "OK" in log,
               "environment": {"python": sys.version.split()[0], "os": platform.platform()},
               "raw_log": "results/unittest-final.log"}
    (OUT / "unittest-final.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(log)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
