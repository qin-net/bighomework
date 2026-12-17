"""验证用命令行夹具。所有输入输出都留在 pytest 临时目录。"""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args]).decode().strip()


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "sample repo"
    path.mkdir()
    git(path, "init", "-b", "main")
    git(path, "config", "user.name", "Test Author")
    git(path, "config", "user.email", "test@example.invalid")
    git(path, "config", "commit.gpgSign", "false")
    (path / "click").mkdir()
    (path / "click/main.py").write_bytes(b"x = 1\n")
    git(path, "add", ".")
    git(path, "commit", "--date=2025-01-31T16:30:00Z", "-m", "初始 | main")
    return path


@pytest.fixture
def merged_repo(repo):
    # A 的自建回归样例，独立于课程提供的 populate.sh。
    git(repo, "switch", "-c", "test-branch")
    (repo / "conftest.py").write_bytes(b"# tests\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "test")
    git(repo, "switch", "main")
    for name, title in [("README.md", "doc"), ("click/main.py", "source"), ("ci.yml", "ci")]:
        (repo / name).write_bytes(b"# update\n")
        git(repo, "add", ".")
        git(repo, "commit", "-m", title)
    git(repo, "merge", "--no-ff", "test-branch", "-m", "merge")
    return repo


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def analyze_sample(tmp_path_factory):
    if not (ROOT / "analyze" / "__main__.py").is_file():
        pytest.skip("等待 A 提供 python -m analyze 入口")

    def run(repo, *, limit=50):
        work = tmp_path_factory.mktemp("analysis")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env["PYTHONPATH"] = str(ROOT)
        env["PYTHONUTF8"] = "1"
        result = subprocess.run(
            [sys.executable, "-m", "analyze", "--repo", str(repo.path),
             "--rev", "main", "--limit", str(limit), "--out", str(work / "out")],
            cwd=work, env=env, capture_output=True, encoding="utf-8", timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        data = work / "data"
        with (data / "commits.jsonl").open(encoding="utf-8") as stream:
            commits = [json.loads(line) for line in stream]
        return commits, data

    return run
