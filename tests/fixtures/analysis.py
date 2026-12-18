"""从 pytest 临时目录调用 A 的采集入口，避免覆盖项目的正式数据。"""

import json
import os
from pathlib import Path
import subprocess
import sys


def analyze_sample(repo, work: Path, *, limit=50):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[2])
    env["PYTHONUTF8"] = "1"
    result = subprocess.run(
        [sys.executable, "-m", "analyze", "--repo", str(repo.path),
         "--rev", "main", "--limit", str(limit), "--out", "out", "--collect-only"],
        cwd=work, env=env, capture_output=True, encoding="utf-8", timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    commits = work / "data" / "commits.jsonl"
    with commits.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream], commits
