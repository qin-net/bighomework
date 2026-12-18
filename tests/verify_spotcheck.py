"""在本地复核 Click 抽样依据、提交清单和 AST 覆盖范围，无需联网。"""

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path


REV = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
QUOTAS = {"source_only": 8, "test_only": 7, "both": 8, "other": 7}
COLUMNS = ["sha", "date", "程序分类", "人工分类", "是否一致", "程序看到的改动文件", "原因"]


def select_sample(commits):
    selected = set()
    for category, count in QUOTAS.items():
        pool = [row["sha"] for row in commits if row["category"] == category]
        if len(pool) < count:
            raise ValueError(f"{category} 只有 {len(pool)} 条，无法抽取 {count} 条")
        selected.update(sorted(pool, key=lambda sha: hashlib.sha256(sha.encode()).digest())[:count])
    return selected


def verify(repo, data_dir, sheet):
    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(repo), *args], encoding="utf-8"
        ).splitlines()

    with (data_dir / "commits.jsonl").open(encoding="utf-8") as stream:
        commits = [json.loads(line) for line in stream]
    expected = git("rev-list", "--no-merges", "--max-count=500", REV)
    if len(expected) != 500 or [row["sha"] for row in commits] != expected:
        raise ValueError("采集结果与固定版本的 500 条非合并提交不一致")
    index = {row["sha"]: row for row in commits}
    with sheet.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != COLUMNS:
            raise ValueError("抽查表应按约定保留七列：" + "、".join(COLUMNS))
        reviews = list(reader)
    if len(reviews) != sum(QUOTAS.values()) or {r["sha"] for r in reviews} != select_sample(commits):
        raise ValueError("抽查清单存在缺失、重复或样本不符")

    matches = 0
    for row in reviews:
        sha = row["sha"]
        source = index[sha]
        # git show 同时给出作者时间和路径。重命名按约定保留新路径。
        timestamp, *lines = git("show", "--format=%at", "--name-status", "-M", sha)
        day = datetime.fromtimestamp(int(timestamp), timezone(timedelta(hours=8))).date()
        files = [(s[0], s.split("\t")[-1]) for s in lines if s]
        recorded = [(f["status"], f["path"]) for f in source["files"]]
        if row["date"] != day.isoformat() or row["date"] != source["date"]:
            raise ValueError(f"{sha} 日期不符")
        paths = " | ".join(f"{status} {path}" for status, path in recorded)
        if sorted(files) != sorted(recorded) or row["程序看到的改动文件"] != paths:
            raise ValueError(f"{sha} 变更状态或路径不符")
        if row["程序分类"] != source["category"]:
            raise ValueError(f"{sha} 分类字段不符")
        label = row["人工分类"]
        if label not in QUOTAS:
            raise ValueError(f"{sha} 人工分类为空或无效")
        agree = row["程序分类"] == label
        if row["是否一致"] != ("是" if agree else "否") or not row["原因"].strip():
            raise ValueError(f"{sha} 一致性标记或原因不完整")
        matches += agree
        if not agree:
            print(sha, row["原因"])

    with (data_dir / "test_changes.jsonl").open(encoding="utf-8") as stream:
        changes = [json.loads(line) for line in stream]
    targets = Counter((c["sha"], f["path"]) for c in commits for f in c["files"]
                      if f["kind"] == "test" and f["path"].endswith(".py"))
    if Counter((c["sha"], c["file"]) for c in changes) != targets:
        raise ValueError("AST 输出与 Python 测试文件清单不一致")
    errors = [c for c in changes if c["parse_error"]]
    print(f"样本 {len(commits)} 条，文件清单核对 {len(reviews)} 条")
    print(f"抽查表两列分类一致 {matches}/{len(reviews)}（{matches/len(reviews):.1%}）")
    print(f"Python 测试文件变更 {len(changes)} 条，解析失败 {len(errors)} 条")
    for item in errors:
        print(item["sha"], item["file"], item["parse_error"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Click 的本地 Git 仓库")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--sheet", type=Path, default=Path("docs/spotcheck.csv"))
    args = parser.parse_args()
    verify(args.repo, args.data_dir, args.sheet)
