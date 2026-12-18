"""自建黄金样例的独立核对与端到端验收。"""

from collections import Counter

import pytest

from fixtures.analysis import analyze_sample
from fixtures.make_small_repo import make_small_repo


# 先按改动的路径手工标注，不能调用被测的分类函数来生成预期。
EXPECTED = {
    "Add readme": ("README.md", "other"),
    "Add core": ("src/click/core.py", "source_only"),
    "Add test": ("tests/test_core.py", "test_only"),
    "Update core": ("src/click/core.py", "source_only"),
    "Add usage": ("docs/usage.md", "other"),
}


@pytest.fixture(scope="module")
def golden(tmp_path_factory):
    return make_small_repo(tmp_path_factory.mktemp("golden") / "repo")


def test_golden_history(golden):
    """只看 Git 历史，独立核实样例的分支、合并点、提交和实际路径。"""
    assert golden.git("rev-list", "--merges", "main") == golden.git("rev-parse", "main^")
    assert golden.git("rev-parse", "main~1^2") == golden.git("rev-parse", "feature-tests")
    commits = golden.git("rev-list", "--no-merges", "main").splitlines()
    assert len(commits) == 5
    paths = {}
    for sha in commits:
        subject = golden.git("show", "-s", "--format=%s", sha)
        paths[subject] = golden.git("show", "--format=", "--name-only", sha)
    assert paths == {subject: path for subject, (path, _) in EXPECTED.items()}


def test_golden_categories(golden, tmp_path):
    rows, _ = analyze_sample(golden, tmp_path)
    assert len(rows) == 5
    assert Counter(row["category"] for row in rows) == {
        "source_only": 2, "test_only": 1, "other": 2,
    }
    log = golden.git("log", "--no-merges", "--format=%H %s", "main")
    expected = {}
    for line in log.splitlines():
        sha, subject = line.split(" ", 1)
        expected[sha] = EXPECTED[subject][1]
    assert {row["sha"]: row["category"] for row in rows} == expected
    root = golden.git("rev-list", "--max-parents=0", "main")
    first, = [row for row in rows if row["sha"] == root]
    readme, = first["files"]
    assert (readme["path"], readme["status"], readme["kind"]) == ("README.md", "A", "other")
