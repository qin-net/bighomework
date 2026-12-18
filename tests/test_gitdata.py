import json
import subprocess

import pytest

from analyze.gitdata import collect_commits, resolve_repo, resolve_revision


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


def test_changes_and_empty_commit(repo, tmp_path):
    git(repo, "mv", "click/main.py", "click/改名 后.py")
    git(repo, "commit", "-m", "rename")
    git(repo, "commit", "--allow-empty", "-m", "empty")
    git(repo, "rm", "click/改名 后.py")
    git(repo, "commit", "-m", "delete")
    (repo / "conftest.py").write_text("untracked")
    output = tmp_path / "data/commits.jsonl"
    rows = collect_commits(repo, "main", destination=output)
    assert rows == [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    deleted, empty, renamed, root = rows
    assert root["date"] == "2025-02-01" and root["subject"] == "初始 | main"
    assert root["parents"] == [] and root["files"][0]["status"] == "A"
    assert renamed["files"] == [{"status": "R", "path": "click/改名 后.py", "kind": "source"}]
    assert empty["files"] == [] and empty["category"] == "other"
    assert deleted["files"][0]["status"] == "D" and deleted["parents"] == [empty["sha"]]
    assert [r["sha"] for r in collect_commits(repo, "HEAD", 2, destination=output)] == [
        deleted["sha"], empty["sha"]
    ]
    before = output.read_bytes()
    with pytest.raises(RuntimeError):
        collect_commits(repo, "missing", destination=output)
    assert output.read_bytes() == before


def test_included_branch_and_excluded_merge(repo, tmp_path):
    # A 的自建回归样例，独立于课程提供的 populate.sh。
    git(repo, "switch", "-c", "test-branch")
    (repo / "conftest.py").write_bytes(b"# tests\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "test")
    branch_sha = git(repo, "rev-parse", "HEAD")
    git(repo, "switch", "main")
    for name, title in [("README.md", "doc"), ("click/main.py", "source"), ("ci.yml", "ci")]:
        (repo / name).write_bytes(b"# update\n")
        git(repo, "add", ".")
        git(repo, "commit", "-m", title)
    git(repo, "merge", "--no-ff", "test-branch", "-m", "merge")
    rows = collect_commits(repo, "main", destination=tmp_path / "commits.jsonl")
    assert [r["sha"] for r in rows] == git(repo, "rev-list", "--no-merges", "main").splitlines()
    assert len(rows) == 5 and all(len(r["parents"]) <= 1 for r in rows)
    assert {r["subject"]: r["category"] for r in rows} == {
        "初始 | main": "source_only", "source": "source_only", "test": "test_only",
        "doc": "other", "ci": "other",
    }
    assert next(r for r in rows if r["subject"] == "test")["sha"] == branch_sha
    assert next(r for r in rows if r["subject"] == "source")["files"][0]["status"] == "M"


def test_remote_cache(repo, tmp_path):
    cache = tmp_path / "cache"
    git(repo, "tag", "v1")
    assert resolve_repo(str(repo), cache) == repo.resolve()
    assert not cache.exists()
    clone = resolve_repo(repo.as_uri(), cache)
    original = git(repo, "rev-parse", "HEAD")
    git(repo, "commit", "--allow-empty", "-m", "new")
    assert resolve_repo(repo.as_uri(), cache) == clone
    assert resolve_revision(clone, "v1", remote=True) == original
    assert resolve_revision(clone, "main", remote=True) == git(repo, "rev-parse", "main")
    git(clone, "remote", "set-url", "origin", "changed")
    with pytest.raises(ValueError, match="来源"):
        resolve_repo(repo.as_uri(), cache)
