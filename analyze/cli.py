"""A 负责的入口。B 和 D 通过文件接口接入，不要求采集时安装下游模块。"""

import argparse
import json
import sys
from collections import Counter
from importlib.util import find_spec
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from .discovery import detect_sources, normalize_address, project_name
from .gitdata import collect_commits, resolve_repo, resolve_revision


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="采集并分类 Git 历史中的非合并提交")
    parser.add_argument("--repo", required=True, help="本地 Git 仓库目录或 URL")
    parser.add_argument("--rev", help="标签、分支或完整提交哈希，默认 HEAD")
    parser.add_argument("--limit", type=int, default=500, help="采样上限，默认 500")
    parser.add_argument("--out", type=Path, help="统计表目录")
    parser.add_argument("--data-dir", type=Path, help="JSONL 目录")
    parser.add_argument("--source-prefix", action="append", help="替换默认源码目录，可重复指定")
    parser.add_argument("--compare-data", type=Path, help="已采集的对比项目数据目录")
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
        args.repo, branch = normalize_address(args.repo)
        rev = args.rev or branch or "HEAD"
        repo = resolve_repo(args.repo)
        remote = "://" in args.repo
        name = project_name(args.repo, repo)
        sha = resolve_revision(repo, rev, remote=remote)
        prefixes = tuple(args.source_prefix or detect_sources(repo, sha, name))
        if not prefixes:
            print("提示：未识别到 Python 源码，可用 --source-prefix 指定目录", file=sys.stderr)
        # 保留原有显式版本命令的路径契约。快捷模式按项目分开保存。
        folder = name if args.rev is None and name not in ("", ".", "..") else ""
        args.data_dir = args.data_dir or Path("data") / folder
        args.out = args.out or Path("out") / folder
        commits = args.data_dir / "commits.jsonl"
        args.out.mkdir(parents=True, exist_ok=True)
        rows = collect_commits(repo, sha, args.limit, prefixes, commits)
        meta = dict(name=name, rev=rev, sha=sha, prefixes=prefixes)
        (args.data_dir / "project.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        counts = Counter(row["category"] for row in rows)
        print(f"project={name} repo={repo} rev={sha} prefixes={','.join(prefixes)}")
        kinds = ("source_only", "test_only", "both", "other")
        print(f"{commits} total={len(rows)}", *(f"{k}={counts[k]}" for k in kinds))
        if run_full:
            _downstream(repo, commits, args.out)
            print(args.out / "monthly.csv")
            if rows:
                from .plots import render
                compare = args.compare_data
                if (compare is None and name.lower() == "click" and args.data_dir == Path("data")
                        and Path("data/attrs/commits.jsonl").is_file()):
                    compare = Path("data/attrs")
                render(args.data_dir, compare, args.out / "plots")
                if compare is None:
                    print("本次生成 3 张单项目图。第 4 张对比图需要 --compare-data 指定另一份数据。")
                else:
                    print(f"本次生成 4 张图，对比数据目录 {compare}")
                print(args.out / "plots")
        else:
            print("仅完成 A 的采集，本次未生成测试差异和月表。")
    except (ValueError, OSError, RuntimeError, ImportError, AttributeError) as error:
        print(f"分析失败，{error}", file=sys.stderr)
        return 1
    return 0
