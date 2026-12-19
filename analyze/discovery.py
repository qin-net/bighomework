"""只读 Git 树，绝不导入被分析仓库的代码。"""

import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

from .classify import ATTRS, classify_path
from .gitdata import _git

EXCLUDED = {"docs", "doc", "docs_src", "doc_src", "docs_examples", "examples", "example", "benchmarks", "benchmark",
            "tools", "scripts", "build", "dist", "venv", "vendor", "third_party"}
CONFIG = {"setup.py", "noxfile.py", "fabfile.py", "tasks.py"}


def normalize_address(address):
    """接受 GitHub 分支页面、SSH 简写、标准克隆地址和本地路径。"""
    match = re.fullmatch(r"git@([\w.-]+):(.+)", address)
    if match:
        return f"ssh://git@{match[1]}/{match[2]}", None
    if "://" in address:
        url = urlsplit(address)
        parts = url.path.strip("/").split("/")
        if url.hostname == "github.com" and len(parts) >= 4 and parts[2] == "tree":
            return url._replace(path="/" + "/".join(parts[:2]), query="", fragment="").geturl(), "/".join(parts[3:])
    return address, None


def project_name(address, repo):
    if "://" not in address:
        return repo.name.removesuffix(".git")
    path = PurePosixPath(urlsplit(address).path)
    name = unquote(path.name).removesuffix(".git").rstrip(" .")
    return name if name and '/' not in name and not any(c in name for c in ':\\*?"<>|') else repo.name


def infer_sources(paths, name):
    """识别普通包、src 布局、嵌套子项目、独立模块，以及迁移前的同名包。"""
    files = [PurePosixPath(p) for p in paths
             if p.endswith(".py") and classify_path(p, ()) != "test"]
    candidates = [p for p in files if p.name not in CONFIG
                  and not any(d.startswith(".") or d.lower() in EXCLUDED for d in p.parts[:-1])]
    if not candidates:
        # 纯教程仓库不应把文档示例误报为产品代码。保留脚本型项目。
        candidates = [p for p in files if p.parts[0] in {"scripts", "tools"}
                      and p.name not in CONFIG]
    roots = set()
    for p in candidates:
        parts = p.parts
        if "src" in parts[:-1]:
            i = parts.index("src")
            roots.add("/".join(parts[:i + 2]))
            if i == 0 and len(parts) > 2:
                roots.add(parts[1])  # 兼容从根目录迁入 src 的旧提交
        else:
            roots.add(parts[0])
    # 保留课程固定样本的历史口径，attrs 同时包含两个入口包。
    if name == "attrs" and {"src/attr", "src/attrs"} <= roots:
        return ATTRS
    return tuple(sorted(r if r.endswith(".py") else r + "/" for r in roots))


def detect_sources(repo, sha, name):
    paths = _git(repo, "ls-tree", "-r", "-z", "--name-only", sha).split("\0")
    return infer_sources(paths, name)
