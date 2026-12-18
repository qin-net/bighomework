"""A 负责的入口。B 和 D 通过文件接口接入，不要求采集时安装下游模块。"""

import argparse
import sys
from collections import Counter
from importlib.util import find_spec
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from .classify import ATTRS, CLICK
from .gitdata import collect_commits, resolve_repo, resolve_revision


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="采集并分类 Git 历史中的非合并提交")
    parser.add_argument("--repo", required=True, help="本地 Git 仓库目录或 URL")
    parser.add_argument("--rev", required=True, help="标签、分支或完整提交哈希")
    parser.add_argument("--limit", type=int, default=500, help="采样上限，默认 500")
    parser.add_argument("--out", type=Path, default=Path("out"), help="统计表目录")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="JSONL 目录")
    parser.add_argument("--source-prefix", action="append", help="替换默认源码目录，可重复指定")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--collect-only", action="store_true", help="只执行 A 的提交采集")
    modes.add_argument("--full", action="store_true", help="要求 B、D 模块均可用")
    args = parser.parse_args(argv)
    if args.limit <= 0:
        parser.error("--limit 必须为正整数")
    for prefix in args.source_prefix or []:
        if not prefix.strip() or prefix.startswith("/") or ".." in PurePosixPath(prefix).parts or "\\" in prefix:
            parser.error("--source-prefix 请使用仓库相对路径，以 / 分隔")
    return args


def _downstream(repo: Path, commits: Path, out: Path) -> None:
    from . import astdiff, metrics

    # 在空目录中验证这一次的输出，防止上次留下的文件掩盖本次失败。
    with TemporaryDirectory(dir=commits.parent) as data_tmp, TemporaryDirectory(dir=out) as out_tmp:
        changes = Path(data_tmp) / "test_changes.jsonl"
        astdiff.run(repo, commits, changes)
        if not changes.is_file():
            raise RuntimeError("B 未生成 test_changes.jsonl")
        metrics.run(commits, changes, Path(out_tmp))
        if not (Path(out_tmp) / "monthly.csv").is_file():
            raise RuntimeError("D 未生成 monthly.csv")
        changes.replace(commits.parent / changes.name)
        for table in Path(out_tmp).glob("*.csv"):
            table.replace(out / table.name)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        run_full = not args.collect_only and all(
            find_spec(f"analyze.{module}") is not None for module in ("astdiff", "metrics")
        )
        if args.full and not run_full:
            raise RuntimeError("完整分析需要 B 的 analyze.astdiff 和 D 的 analyze.metrics")
        repo = resolve_repo(args.repo)
        remote = "://" in args.repo
        name = Path(args.repo.rstrip("/")).name if remote else repo.name
        default = ATTRS if name.removesuffix(".git") == "attrs" else CLICK
        prefixes = tuple(args.source_prefix or default)
        sha = resolve_revision(repo, args.rev, remote=remote)
        commits = args.data_dir / "commits.jsonl"
        args.out.mkdir(parents=True, exist_ok=True)
        rows = collect_commits(repo, sha, args.limit, prefixes, commits)
        counts = Counter(row["category"] for row in rows)
        print(f"repo={repo} rev={sha} prefixes={','.join(prefixes)}")
        kinds = ("source_only", "test_only", "both", "other")
        print(f"{commits} total={len(rows)}", *(f"{k}={counts[k]}" for k in kinds))
        if run_full:
            _downstream(repo, commits, args.out)
            print(args.out / "monthly.csv")
        else:
            print("仅完成 A 的采集，本次未生成测试差异和月表。")
    except (ValueError, OSError, RuntimeError, ImportError, AttributeError) as error:
        print(f"分析失败，{error}", file=sys.stderr)
        return 1
    return 0
