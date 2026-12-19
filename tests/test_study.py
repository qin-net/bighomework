import csv
import json

import pytest

from analyze import study
from analyze.plots import render


def record(sha, sources=(), tests=(), day="01", parent=None, subject=""):
    files = [{"path": p, "kind": "source"} for p in sources]
    files += [{"path": p, "kind": "test"} for p in tests]
    category = "both" if sources and tests else "source_only" if sources else "test_only"
    return {
        "sha": sha,
        "files": files,
        "category": category,
        "date": "2026-01-" + day,
        "parents": [parent] if parent else [],
        "subject": subject,
    }


def diff(sha, path="tests/test_core.py", **kw):
    defaults = {
        "sha": sha,
        "file": path,
        "functions_added": [],
        "asserts_added": 1,
        "asserts_removed": 0,
        "functions_modified": [],
        "functions_removed": [],
        "helpers_changed": [],
        "parse_error": None,
    }
    return {**defaults, **kw}


def test_pair_counts_and_jaccard():
    rows = [
        record("1", ["a", "a", "b"], ["x", "x"]),
        record("2", ["a"], ["x"]),
        record("3", ["a"]),
        record("4", tests=["x"]),
    ]
    a, b = study.file_pairs(rows)
    assert a == ("a", "x", 2, 3, 3, 0.5, "1 2")
    assert b[2:6] == (1, 1, 3, pytest.approx(1 / 3))


def test_size_boundaries_and_empty_group():
    rows = [record(str(n), [str(i) for i in range(n)], ["t"] if n % 2 else []) for n in (1, 2, 5, 6)]
    assert [r[1:] for r in study.sizes(rows)] == [(1, 1, 1), (2, 1, 0.5), (1, 0, 0)]
    assert next(iter(study.sizes([])))[-1] is None


def test_overlap_deduplicates_across_files():
    rows = [record("1", ["a"], ["x", "y"]), record("2", ["b"], ["z"])]
    changes = [
        diff("1", "x", functions_modified=["test_a"]),
        diff("1", "y", helpers_changed=["import"]),
        diff("2", "z", parse_error="SyntaxError"),
    ]
    assert study.groups(rows, changes) == {(True, True, True): 1, (False, False, False): 1}


@pytest.mark.parametrize(
    "day,parent,path,title,added,expected",
    [
        ("01", "a", "tests/test_core.py", "", 1, True),
        ("08", "a", "tests/api_test.py", "#24", 1, True),
        ("09", "a", "tests/test_core.py", "#24", 1, None),
        ("01", "z", "tests/test_core.py", "#24", 1, None),
        ("01", "a", "tests/test_api.py", "#244", 1, False),
        ("01", "a", "tests/test_core.py", "#24", 0, False),
    ],
)
def test_followup_evidence(day, parent, path, title, added, expected):
    rows = [
        record("a", ["pkg/core.py"], subject="fix #24"),
        record("b", [], [path], day, parent, title),
    ]
    links = list(study.followups(rows, [diff("b", path, asserts_added=added)]))
    assert (links[0][-1] if links else None) is expected


def test_single_project_without_both(tmp_path):
    (tmp_path / "commits.jsonl").write_text(json.dumps(record("a", ["pkg/core.py"])))
    (tmp_path / "test_changes.jsonl").write_text("")
    out = tmp_path / "plots"
    render(tmp_path, None, out)
    assert (out / "figures.pdf").read_bytes().startswith(b"%PDF")
    assert len(list((out / "research").glob("*.png"))) == 2
    with (out / "research/source_size.csv").open(encoding="utf8") as f:
        assert [r["ratio"] for r in csv.DictReader(f)] == ["0.0", "", ""]
