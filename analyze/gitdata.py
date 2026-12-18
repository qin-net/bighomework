"""从 Git 对象库批量读取普通提交，不切换目标仓库的工作区。"""

import hashlib
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from .classify import CLICK, classify_commit, classify_path

UTC8 = timezone(timedelta(hours=8))


def _git(repo: Path, *args: str, stdin: bytes = b"") -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args], input=stdin, capture_output=True,
    )
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git {args[0]} 失败，{detail}")
    return result.stdout.decode("utf-8", errors="replace")


def resolve_repo(repo: str, cache_dir: Path = Path(".cache")) -> Path:
    """本地仓库直接使用。相同 URL 复用克隆，不同来源按 URL 哈希隔离。"""
    if "://" not in repo:
        path = Path(repo).expanduser().resolve()
        if not path.is_dir():
            raise ValueError(f"仓库目录不存在，{path}")
        _git(path, "rev-parse", "--git-dir")
        return path

    url = urlsplit(repo)
    if url.scheme not in {"https", "http", "ssh", "git", "file"}:
        raise ValueError("不支持的 Git URL")
    cache_dir = cache_dir.resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(repo.encode()).hexdigest()[:16]
    path = cache_dir / key
    if not path.exists():
        _git(cache_dir, "clone", "--filter=blob:none", "--no-checkout", "--", repo, key)
    elif _git(path, "config", "--get", "remote.origin.url").strip() != repo:
        raise ValueError(f"缓存来源与请求不一致，请检查 {path}")
    return path


def resolve_revision(repo: Path, rev: str, *, remote: bool = False) -> str:
    """固定本次采样终点。远端 tag 优先读缓存，分支从 origin 更新。"""
    if not rev or rev.startswith("-"):
        raise ValueError("版本不能为空或以 - 开头")
    ref = rev
    if remote and not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", rev):
        tag = "refs/tags/" + rev.removeprefix("refs/tags/")
        if tag in _git(repo, "for-each-ref", "--format=%(refname)", tag).splitlines():
            ref = tag
        else:
            _git(repo, "fetch", "--prune", "--tags", "origin")
            branch = "refs/remotes/origin/" + rev.removeprefix("refs/heads/")
            refs = _git(repo, "for-each-ref", "--format=%(refname)", tag, branch).splitlines()
            if tag in refs:
                ref = tag
            elif branch in refs:
                ref = branch
            elif rev == "HEAD":
                ref = "origin/HEAD"
            else:
                raise ValueError(f"远程仓库没有该标签或分支 {rev}")
    return _git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()


def _read_changes(repo: Path, commits: dict, prefixes: tuple[str, ...]) -> None:
    # --stdin 一次处理整批 SHA。每次有改动时 Git 先输出 SHA，再输出状态和路径。
    batch = "".join(sha + "\n" for sha in commits).encode("ascii")
    raw = _git(repo, "diff-tree", "--stdin", "--root", "-r", "-M", "--name-status", "-z",
               stdin=batch)
    fields = iter(raw.split("\0")[:-1])
    files = None
    for token in fields:
        if token in commits:
            files = commits[token]["files"]
            continue
        if files is None:
            raise ValueError("Git 变更缺少提交哈希")
        status = token[0]
        if status == "R":
            next(fields)  # 旧路径，冻结接口只记录新路径
        elif status == "T":
            status = "M"  # 文件类型变化归入修改
        elif status not in {"A", "M", "D"}:
            raise ValueError(f"未知 Git 文件状态 {token}")
        path = next(fields)
        files.append({"path": path, "status": status, "kind": classify_path(path, prefixes)})


def collect_commits(repo: Path, rev: str, limit: int = 500, prefixes: tuple[str, ...] = CLICK,
                    destination: Path = Path("data/commits.jsonl")) -> list[dict]:
    """按 git rev-list --no-merges 的顺序采样，保留无文件变化的提交。"""
    if limit < 1:
        raise ValueError("limit 必须是正整数")
    sha = resolve_revision(repo, rev)
    # git log 批量获取元数据，避免逐条启动 git show。NUL 分隔符保留空父列表和标题。
    raw = _git(repo, "log", "--no-merges", f"--max-count={limit}", "-z", "--no-show-signature",
               "--format=%H%x00%at%x00%P%x00%s", sha, "--")
    values = iter(raw.split("\0")[:-1])
    commits = {}
    for sha, timestamp, parents, subject in zip(values, values, values, values, strict=True):
        commits[sha] = {
            "sha": sha, "date": datetime.fromtimestamp(int(timestamp), UTC8).date().isoformat(),
            "subject": subject, "parents": parents.split(), "files": [],
        }
    _read_changes(repo, commits, prefixes)
    records = list(commits.values())
    for record in records:
        record["category"] = classify_commit(f["kind"] for f in record["files"])

    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = NamedTemporaryFile("w", dir=destination.parent, encoding="utf-8", newline="\n", delete=False)
    try:
        with tmp:
            for record in records:
                tmp.write(json.dumps(record, ensure_ascii=False) + "\n")
        Path(tmp.name).replace(destination)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return records
