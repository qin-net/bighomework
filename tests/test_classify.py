import pytest

from analyze.classify import ATTRS, CLICK, classify_commit, classify_path


@pytest.mark.parametrize("path,prefixes,expected", [
    ("src/click/core.py", CLICK, "source"), ("click/utils.py", CLICK, "source"),
    ("src/attr/_make.py", ATTRS, "source"), ("attr/a.py", ATTRS, "source"),
    ("src/attr/a.py", CLICK, "other"), ("src/clicker/a.py", CLICK, "other"),
    ("src/click/a.txt", CLICK, "other"), ("tests/data.json", CLICK, "test"),
    ("testing/a.py", CLICK, "test"), ("src/click/test_a.py", CLICK, "test"),
    ("tools/a_test.py", CLICK, "test"), ("conftest.py", CLICK, "test"),
    ("src/click/conftest.py", CLICK, "test"), ("pkg/tests/abc.py", CLICK, "test"),
    ("docs/index.md", CLICK, "other"), ("pyproject.toml", CLICK, "other"),
    ("mytests/a.py", CLICK, "other"), ("pkg/a_test.js", CLICK, "other"),
    (".github/workflows/ci.yml", CLICK, "other"), ("lib/a.py", ("lib",), "source"),
])
def test_path(path, prefixes, expected):
    assert classify_path(path, prefixes) == expected


@pytest.mark.parametrize("kinds,expected", [
    ([], "other"), (["other"], "other"), (["test", "other"], "test_only"),
    (["source", "other"], "source_only"), (["test", "source", "other"], "both"),
    (["source", "source"], "source_only"), (["source", "test"], "both"),
])
def test_commit(kinds, expected):
    assert classify_commit(iter(kinds)) == expected
