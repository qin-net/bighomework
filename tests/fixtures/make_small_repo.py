"""生成自建的黄金样例。只接受尚不存在的目录，避免修改已有仓库。"""

import argparse
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path


class SampleRepo:
    """在独立目录里建立时间顺序固定的 Git 历史。"""

    def __init__(self, path: Path):
        self.path = path.resolve()
        self.path.mkdir()
        self.time = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
        # 即使从另一个仓库的 Git hook 中执行，也只操作这个新仓库。
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_AUTHOR_NAME="Sample",
            GIT_COMMITTER_NAME="Sample",
            GIT_AUTHOR_EMAIL="sample@example.invalid",
            GIT_COMMITTER_EMAIL="sample@example.invalid",
        )
        self.git("init", "-q", "-b", "main")

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.path, env=self.env,
            check=True, stdout=subprocess.PIPE, encoding="utf-8",
        ).stdout.strip()

    def commit(self, subject, files=None, *, merge=None):
        for name, content in (files or {}).items():
            target = self.path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content if isinstance(content, bytes) else content.encode())

        # 不依赖机器时钟或 sleep，保证 --limit 的预期顺序唯一。
        stamp = self.time.isoformat()
        self.env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        self.time += timedelta(minutes=1)
        if merge:
            self.git("merge", "--no-ff", "-m", subject, merge)
        else:
            self.git("add", "-A")
            self.git("commit", "--allow-empty", "-m", subject)
        return self.git("rev-parse", "HEAD")


def make_small_repo(path: Path) -> SampleRepo:
    repo = SampleRepo(path)
    repo.commit("Add readme", {"README.md": "# Demo\n"})
    repo.commit("Add core", {"src/click/core.py": "VALUE = 1\n"})
    repo.git("checkout", "-q", "-b", "feature-tests")
    repo.commit("Add test", {"tests/test_core.py": "def test_value():\n    assert 2 > 0\n"})
    repo.git("checkout", "-q", "main")
    repo.commit("Update core", {"src/click/core.py": "VALUE = 2\n"})
    repo.commit("Merge tests", merge="feature-tests")
    repo.commit("Add usage", {"docs/usage.md": "# Usage\n"})
    return repo


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="样例仓库的新目录")
    args = parser.parse_args()
    if args.directory.exists():
        parser.error(f"目录已存在，拒绝覆盖 {args.directory}")
    print(make_small_repo(args.directory).path)
