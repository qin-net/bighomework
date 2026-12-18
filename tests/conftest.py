import subprocess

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
