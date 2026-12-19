import json
from pathlib import Path

import pytest

from analyze import cli
from analyze.discovery import infer_sources, normalize_address, project_name
from analyze.plots import describe, trend_values


@pytest.mark.parametrize("files,expected", [
    (["src/engine/main.py", "docs/conf.py", "tests/test_engine.py", "setup.py"],
     {"src/engine/", "engine/"}),
    (["lib/core.py", "lib2/core.py", "tools/build.py"], {"lib/", "lib2/"}),
    (["app.py", "test_app.py", "conftest.py"], {"app.py"}),
    (["packages/x/src/foo/bar.py", "packages/y/src/bar/a.py"],
     {"packages/x/src/foo/", "packages/y/src/bar/"}),
    (["README.md", "tests/test_only.py"], set()),
])
def test_layouts(files, expected):
    assert set(infer_sources(files, "unrelated")) == expected


def test_address_and_name():
    url, branch = normalize_address("https://github.com/org/repo/tree/dev/next")
    assert (url, branch) == ("https://github.com/org/repo", "dev/next")
    assert project_name(url + ".git/", Path("hashed-cache")) == "repo"
    assert normalize_address("git@github.com:org/pkg.git") == (
        "ssh://git@github.com/org/pkg.git", None)


def test_url_only(tmp_path, repo, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["--repo", repo.as_uri()]) == 0
    data = Path("data") / repo.name
    meta = json.loads((data / "project.json").read_text(encoding="utf8"))
    assert meta["prefixes"] == ["click/"]
    assert describe(data, None) == (repo.name, f"{repo.name} @ {meta['sha'][:10]}")
    out = Path("out") / repo.name
    assert (out / "monthly.csv").is_file()
    assert len(list((out / "plots").glob("*.png"))) == 3


def test_missing_month_is_not_zero():
    rows = [dict(total=n, other=o, both_ratio_touch=r)
            for n, o, r in [(0, 0, 0), (1, 0, 1), (1, 1, 0), (2, 0, 0)]]
    assert trend_values(rows) == [None, 1, None, 0]
