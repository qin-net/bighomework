"""用真实 Git 历史验证 11 类边界。以 SHA 定位提交，不依赖输出行号。"""

import json

import pytest

from analyze import astdiff
from fixtures.analysis import analyze_sample
from fixtures.make_small_repo import SampleRepo


@pytest.fixture(scope="module")
def history(tmp_path_factory):
    repo = SampleRepo(tmp_path_factory.mktemp("edges") / "repo")
    sha = {}
    sha["root"] = repo.commit("Initial code", {"src/click/old.py": "VALUE = 1\n"})
    repo.git("mv", "src/click/old.py", "src/click/new.py")
    sha["rename"] = repo.commit("Rename source")
    sha["empty"] = repo.commit("Empty commit")
    sha["config"] = repo.commit("Configure tests", {"conftest.py": "# settings\n"})
    sha["docs"] = repo.commit("Write docs", {"docs/guide.md": "# Guide\n"})
    sha["binary"] = repo.commit("Add binary", {"assets/data.bin": b"\x00\xff\x01"})
    repo.git("rm", "-q", "src/click/new.py")
    sha["delete"] = repo.commit("Delete source")
    repo.git("checkout", "-q", "-b", "side")
    sha["side"] = repo.commit("Add side test", {"tests/test_side.py": "def test_a(): pass\n"})
    repo.git("checkout", "-q", "main")
    sha["both"] = repo.commit("Add code and test", {
        "src/click/core.py": "VALUE = 2\n",
        "tests/test_core.py": "def test_core():\n    assert 2 > 0\n",
    })
    sha["merge"] = repo.commit("Merge side", merge="side")
    sha["broken"] = repo.commit("Bad syntax", {"tests/test_bad.py": "def test_bad(:\n"})
    return repo, sha


def test_edge_history(history):
    """在接入程序之前，先独立确认样例确实触发了预定的 Git 行为。"""
    repo, sha = history
    assert len(set(sha.values())) == 11
    assert repo.git("show", "--format=", "--name-status", "-M", sha["rename"]) == (
        "R100\tsrc/click/old.py\tsrc/click/new.py"
    )
    assert repo.git("show", "--format=", "--name-only", sha["empty"]) == ""
    assert repo.git("show", "--format=", "--numstat", sha["binary"]) == "-\t-\tassets/data.bin"
    assert repo.git("show", "--format=", "--name-status", sha["delete"]) == "D\tsrc/click/new.py"
    assert repo.git("rev-parse", sha["merge"] + "^2") == sha["side"]
    assert repo.git("rev-list", "--no-merges", "-3", "main").splitlines() == [
        sha["broken"], sha["both"], sha["side"],
    ]
    with pytest.raises(SyntaxError):
        compile(repo.git("show", "main:tests/test_bad.py"), "tests/test_bad.py", "exec")


@pytest.fixture(scope="module")
def results(history, tmp_path_factory):
    repo, sha = history
    rows, commits = analyze_sample(repo, tmp_path_factory.mktemp("analysis"))
    by_sha = {row["sha"]: row for row in rows}
    assert len(by_sha) == len(rows), "同一提交被重复统计"
    assert by_sha.keys() <= set(sha.values()), "出现样例仓库以外的提交"
    assert by_sha[sha["root"]]["category"] == "source_only"
    return {key: by_sha[value] for key, value in sha.items() if value in by_sha}, commits


def test_excludes_merge(results):
    rows, _ = results
    assert "merge" not in rows


def test_includes_merged_branch(results):
    rows, _ = results
    assert rows["side"]["category"] == "test_only"


@pytest.mark.parametrize("key, category, path, status, kind", [
    ("rename", "source_only", "src/click/new.py", "R", "source"),
    ("config", "test_only", "conftest.py", "A", "test"),
    ("docs", "other", "docs/guide.md", "A", "other"),
    ("delete", "source_only", "src/click/new.py", "D", "source"),
    ("binary", "other", "assets/data.bin", "A", "other"),
])
def test_file_changes(results, key, category, path, status, kind):
    rows, _ = results
    row = rows[key]
    assert row["category"] == category
    change, = row["files"]
    assert (change["path"], change["status"], change["kind"]) == (path, status, kind)


def test_empty_commit(results):
    rows, _ = results
    assert rows["empty"]["category"] == "other"
    assert rows["empty"]["files"] == []


def test_source_and_test_together(results):
    rows, _ = results
    assert rows["both"]["category"] == "both"
    assert {file["kind"] for file in rows["both"]["files"]} == {"test", "source"}


def test_syntax_error(history, results, tmp_path):
    repo, _ = history
    rows, commits = results
    assert rows["broken"]["category"] == "test_only"
    # 直接把 A 的采集结果交给 B，不依赖 D 的月度统计。
    output = tmp_path / "test_changes.jsonl"
    astdiff.run(repo.path, commits, output)
    with output.open(encoding="utf-8") as stream:
        changes = [json.loads(line) for line in stream]
    error, = [row for row in changes if row["sha"] == rows["broken"]["sha"]]
    assert error["file"] == "tests/test_bad.py"
    assert error["parse_error"] == "SyntaxError"
    for field in ("functions_added", "functions_removed", "functions_modified", "helpers_changed"):
        assert error[field] == []
    assert error["asserts_added"] == error["asserts_removed"] == 0
    # 语法错误在输入的首条，后面的有效文件必须继续正常处理。
    valid, = [row for row in changes if row["sha"] == rows["both"]["sha"]]
    assert valid["parse_error"] is None
    assert valid["functions_added"] == ["test_core"]
    assert valid["asserts_added"] == 1


def test_limit_counts_only_recent_non_merges(history, tmp_path):
    repo, sha = history
    rows, _ = analyze_sample(repo, tmp_path, limit=3)
    assert [row["sha"] for row in rows] == [sha["broken"], sha["both"], sha["side"]]
