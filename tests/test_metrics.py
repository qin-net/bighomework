import csv
import json

import pytest

from analyze import metrics, plots


def commit(sha, category="both", date="2025-01-01"):
    return dict(sha=sha, category=category, date=date)


def change(sha, **fields):
    row = dict(sha=sha, file="test_a.py", functions_added=[], functions_modified=[],
               functions_removed=[], asserts_added=0, asserts_removed=0,
               helpers_changed=[], parse_error=None)
    return {**row, **fields}


def tables(tmp_path, commits, changes):
    for name, rows in [("commits", commits), ("test_changes", changes)]:
        (tmp_path / f"{name}.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    out = tmp_path / "results"
    metrics.run(tmp_path / "commits.jsonl", tmp_path / "test_changes.jsonl", out)
    result = {}
    for path in out.glob("*.csv"):
        with path.open(encoding="utf-8", newline="") as stream:
            result[path.stem] = list(csv.DictReader(stream))
    return result


def test_months_and_denominators(tmp_path):
    commits = [commit("z", "other", "2025-02-02")]
    commits += [commit(str(i), cat, "2024-12-31")
                for i, cat in enumerate(["source_only", "both", "test_only", "other", "both"])]
    dec, jan, feb = tables(tmp_path, commits, [])["monthly"]
    assert list(dec) == ("month total source_only test_only both other "
                         "both_ratio_all both_ratio_touch").split()
    assert list(dec.values()) == ["2024-12", "5", "1", "1", "2", "1", "0.4", "0.5"]
    assert jan["month"] == "2025-01" and jan["total"] == "0"
    assert feb["total"] == feb["other"] == "1"
    for row in [jan, feb]:
        assert float(row["both_ratio_touch"]) == float(row["both_ratio_all"]) == 0


def test_group_files_before_counting_commits(tmp_path):
    commits = [commit(s) for s in "abcdef"] + [commit("g", "test_only")]
    changes = [
        change("a", functions_added=["test_one"], asserts_added=3),
        change("a", file="test_b.py", functions_modified=["test_two"],
               asserts_added=1, helpers_changed=["import"]),
        change("b", asserts_added=2),
        change("c", helpers_changed=["fixture:x"]),
        change("d", parse_error="SyntaxError", functions_added=None),
        change("d", file="test_b.py", helpers_changed=["import"]),
        change("e", functions_removed=["test_old"], asserts_removed=5),
        change("g", functions_added=["test_three"], asserts_removed=4),
    ]
    result = tables(tmp_path, commits, changes)
    assert result["both_breakdown"] == [dict(
        month="2025-01", both="6", functions="2", assertions="3", helpers="3",
        parse_error="1", assertions_added_only="1", helpers_only="1", unclassified="1")]
    assert result["monthly_deltas"] == [dict(
        month="2025-01", functions_added="2", asserts_added="6",
        asserts_removed="9", asserts_net="-3")]


def test_empty_sample(tmp_path):
    assert tables(tmp_path, [], []) == dict(monthly=[], both_breakdown=[], monthly_deltas=[], monthly_commits=[])


@pytest.mark.parametrize("commits,changes", [
    ([commit("a"), commit("a")], []), ([commit("a", "unknown")], []), ([], [change("a")]),
])
def test_inconsistent_input(commits, changes):
    with pytest.raises(ValueError):
        list(metrics.aggregate(commits, changes))


def test_four_pngs(tmp_path):
    tables(tmp_path, [commit("a")], [change("a", asserts_added=1)])
    out = tmp_path / "figures"
    plots.render(tmp_path, tmp_path, out, "v1", "v2")
    files = list(out.glob("*.png"))
    assert len(files) == 4
    for path in files:
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

def test_commit_list_matches_monthly_counts(tmp_path):
    commits = [commit("b", "other", "2025-03-01"), commit("a"), commit("c", "test_only")]
    result = tables(tmp_path, commits, [])
    items = result["monthly_commits"]
    assert [r["sha"] for r in items] == ["a", "c", "b"]
    for month in result["monthly"]:
        group = [r for r in items if r["month"] == month["month"]]
        assert len(group) == int(month["total"])
        for category in metrics.CATEGORIES:
            assert sum(r["category"] == category for r in group) == int(month[category])
