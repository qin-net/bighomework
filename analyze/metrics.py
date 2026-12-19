"""按提交汇总 A 的分类和 B 的文件级 AST 差异。"""

import csv
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

CATEGORIES = ("source_only", "test_only", "both", "other")
MONTHLY = ("month", "total", *CATEGORIES, "both_ratio_all", "both_ratio_touch")
BREAKDOWN = ("month", "both", "functions", "assertions", "helpers", "parse_error",
             "assertions_added_only", "helpers_only", "unclassified")
DELTAS = ("month", "functions_added", "asserts_added", "asserts_removed", "asserts_net")


def read_jsonl(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def summary(counts):
    total = sum(counts[key] for key in CATEGORIES)
    touch = total - counts["other"]
    both = counts["both"]
    return dict(total=total, **{key: counts[key] for key in CATEGORIES},
                both_ratio_all=both / total if total else 0,
                both_ratio_touch=both / touch if touch else 0)


def months(keys):
    if not keys:
        return
    year, month = map(int, min(keys).split("-"))
    last = max(keys)
    while (key := f"{year:04}-{month:02}") <= last:
        yield key
        year, month = year + month // 12, month % 12 + 1


def change_flags(row):
    if row["parse_error"]:
        return {"parse_error"}
    flags = {k for k in ("asserts_added", "asserts_removed") if row[k]}
    if any(row["functions_" + op] for op in ("added", "removed", "modified")):
        flags.add("functions")
    if row["helpers_changed"]:
        flags.add("helpers")
    return flags


def aggregate(commits, changes):
    counts = defaultdict(Counter)
    details = defaultdict(Counter)
    deltas = defaultdict(Counter)
    index = {}
    both_flags = {}
    for commit in commits:
        sha, category = commit["sha"], commit["category"]
        if sha in index or category not in CATEGORIES:
            raise ValueError(f"重复提交或未知分类 {sha} {category}")
        month = date.fromisoformat(commit["date"]).strftime("%Y-%m")
        index[sha] = month
        counts[month][category] += 1
        if category == "both":
            both_flags[sha] = set()

    for row in changes:
        sha = row["sha"]
        if sha not in index:
            raise ValueError(f"测试变更找不到对应提交 {sha}")
        flags = both_flags.get(sha)
        if row["parse_error"]:
            if flags is not None:
                flags.add("parse_error")
            continue
        delta = deltas[index[sha]]
        delta["functions_added"] += len(row["functions_added"])
        for field in ("asserts_added", "asserts_removed"):
            delta[field] += row[field]
        if flags is not None:
            flags.update(change_flags(row))

    # 先合并同一 SHA 的所有文件，再判断“仅”类，防止跨文件重复或误判。
    for sha, flags in both_flags.items():
        detail = details[index[sha]]
        for field in ("functions", "helpers", "parse_error"):
            detail[field] += field in flags
        detail["assertions"] += bool(flags & {"asserts_added", "asserts_removed"})
        detail["assertions_added_only"] += flags == {"asserts_added"}
        detail["helpers_only"] += flags == {"helpers"}
        detail["unclassified"] += not flags

    for month in months(counts.keys()):
        stats = summary(counts[month])
        delta = deltas[month]
        delta["asserts_net"] = delta["asserts_added"] - delta["asserts_removed"]
        yield (dict(month=month, **stats),
               dict(month=month, both=stats["both"], **details[month]),
               dict(month=month, **delta))


def run(commits: Path, changes: Path, out_dir: Path):
    records = list(read_jsonl(commits))
    rows = list(aggregate(records, read_jsonl(changes)))
    out_dir.mkdir(parents=True, exist_ok=True)
    tables = [("monthly", MONTHLY), ("both_breakdown", BREAKDOWN), ("monthly_deltas", DELTAS)]
    for i, (name, fields) in enumerate(tables):
        with (out_dir / f"{name}.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, restval=0)
            writer.writeheader()
            writer.writerows(row[i] for row in rows)

    # 按作者日期列出月表中的每一条记录，便于从 CSV 回查 Git。
    with (out_dir / "monthly_commits.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["month", "date", "category", "sha"])
        for item in sorted(records, key=lambda c: (c["date"], c["sha"])):
            writer.writerow([item["date"][:7], item["date"], item["category"], item["sha"]])
