import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

import analyze
from analyze import cli


def invoke(cwd, *args):
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]), PYTHONUTF8="1")
    return subprocess.run([sys.executable, "-m", "analyze", *args], env=env, cwd=cwd,
                          capture_output=True, encoding="utf-8")


def test_module_cli(tmp_path, repo):
    assert "--repo" in invoke(tmp_path, "--help").stdout
    args = ["--repo", str(repo), "--rev", "main", "--out", "tables"]
    result = invoke(tmp_path, *args, "--collect-only")
    assert result.returncode == 0, result.stderr
    data = tmp_path / "data/commits.jsonl"
    assert json.loads(data.read_text(encoding="utf-8"))["category"] == "source_only"
    assert (tmp_path / "tables").is_dir()
    assert not (tmp_path / "tables/monthly.csv").exists()
    result = invoke(tmp_path, *args, "--data-dir", "data/second", "--source-prefix", "lib/",
                    "--source-prefix", "src/", "--collect-only")
    assert result.returncode == 0, result.stderr
    assert json.loads((tmp_path / "data/second/commits.jsonl").read_text(encoding="utf-8"))["category"] == "other"
    assert json.loads(data.read_text(encoding="utf-8"))["category"] == "source_only"


@pytest.mark.parametrize("option,value", [("--limit", "0"), ("--limit", "-1"),
                                         ("--source-prefix", "../foo")])
def test_bad_argument(tmp_path, option, value):
    result = invoke(tmp_path, "--repo", ".", "--rev", "main", option, value)
    assert result.returncode == 2 and option in result.stderr
    assert not (tmp_path / "data").exists()


def test_missing_module(tmp_path, repo, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "find_spec", lambda name: None)
    args = ["--repo", str(repo), "--rev", "main"]
    assert cli.main(args + ["--full"]) == 1
    assert not Path("data/commits.jsonl").exists()
    assert cli.main(args) == 0
    assert Path("data/commits.jsonl").is_file()


def test_pipeline_contract(tmp_path, repo, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "find_spec", lambda name: True)

    def run_ast(local, commits, changes):
        assert local == repo.resolve()
        assert json.loads(commits.read_text(encoding="utf-8"))["subject"] == "初始 | main"
        changes.write_text("", encoding="utf-8")

    def run_metrics(commits, changes, out):
        assert commits.is_file() and changes.is_file()
        (out / "monthly.csv").write_text("month,total\n2025-02,1\n")

    monkeypatch.setattr(analyze, "astdiff", SimpleNamespace(run=run_ast), raising=False)
    monkeypatch.setattr(analyze, "metrics", SimpleNamespace(run=run_metrics), raising=False)
    args = ["--repo", str(repo), "--rev", "main"]
    assert cli.main(args) == 0
    assert Path("data/test_changes.jsonl").exists()
    assert "2025-02,1" in Path("out/monthly.csv").read_text()
    # 上次的表仍在，D 本次没有写表时必须报错。
    monkeypatch.setattr(analyze.metrics, "run", lambda *args: None)
    assert cli.main(args + ["--full"]) == 1
    assert "D 未生成 monthly.csv" in capsys.readouterr().err


def test_five_commit_sample_cli(tmp_path, merged_repo):
    result = invoke(tmp_path, "--repo", str(merged_repo), "--rev", "main", "--out", "out/",
                    "--collect-only")
    assert result.returncode == 0, result.stderr
    assert "total=5 source_only=2 test_only=1 both=0 other=2" in result.stdout
    lines = (tmp_path / "data/commits.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 5
    assert {json.loads(line)["subject"] for line in lines} == {"初始 | main", "source", "test", "doc", "ci"}
