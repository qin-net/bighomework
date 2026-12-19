"""扩展研究以提交为单位，保留核验所需的完整路径与 SHA。"""

import csv
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import PurePosixPath

from .metrics import change_flags


def paths(commit, kind):
    return {f["path"] for f in commit.get("files", []) if f["kind"] == kind}


def groups(commits, changes):
    flags = defaultdict(set)
    for row in changes:
        flags[row["sha"]].update(change_flags(row))
    result = Counter()
    for c in commits:
        if c["category"] == "both":
            f = flags[c["sha"]]
            result[
                ("functions" in f, bool(f & {"asserts_added", "asserts_removed"}), "helpers" in f)
            ] += 1
    return result


def file_pairs(commits):
    """同一 SHA 下每对路径只计一次。边际频次包括仅源码和仅测试提交。"""
    src, test = defaultdict(set), defaultdict(set)
    pairs = defaultdict(list)
    for c in commits:
        s, t = paths(c, "source"), paths(c, "test")
        for a in s:
            src[a].add(c["sha"])
        for b in t:
            test[b].add(c["sha"])
        for a in s:
            for b in t:
                pairs[a, b].append(c["sha"])
    for (a, b), shas in sorted(pairs.items(), key=lambda item: (-len(item[1]), item[0])):
        yield (
            a,
            b,
            len(shas),
            len(src[a]),
            len(test[b]),
            len(shas) / len(src[a] | test[b]),
            " ".join(shas),
        )


def sizes(commits):
    counts = [Counter() for _ in range(3)]
    for c in commits:
        n = len(paths(c, "source"))
        if n:
            counts[0 if n == 1 else 1 if n <= 5 else 2][c["category"]] += 1
    for label, count in zip(("1", "2–5", "6+"), counts):
        n, b = count.total(), count["both"]
        yield label, n, b, b / n if n else None


def followups(commits, changes):
    """只沿样本内直接父子边搜索，绝不把日志相邻当成先后关系。"""
    parents = {c["sha"]: c for c in commits if c["category"] == "source_only"}
    additions = defaultdict(set)
    for r in changes:
        if not r["parse_error"] and (r["functions_added"] or r["asserts_added"]):
            additions[r["sha"]].add(r["file"])
    for child in commits:
        if child["category"] != "test_only":
            continue
        for sha in child.get("parents", []):
            if sha not in parents:
                continue
            parent = parents[sha]
            days = (date.fromisoformat(child["date"]) - date.fromisoformat(parent["date"])).days
            if not 0 <= days <= 7:
                continue
            source = {PurePosixPath(p).stem for p in paths(parent, "source")}
            tests = {
                PurePosixPath(p).stem.removeprefix("test_").removesuffix("_test")
                for p in additions[child["sha"]]
            }
            issues = set(re.findall(r"#\d+", parent.get("subject", "")))
            shared = issues.intersection(re.findall(r"#\d+", child.get("subject", "")))
            matched = source & tests
            added = bool(additions[child["sha"]])
            yield (
                sha,
                child["sha"],
                days,
                added,
                " ".join(sorted(shared)),
                " ".join(sorted(matched)),
                added and bool(shared or matched),
            )


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns.split())
        for row in rows:
            # 路径来自外部仓库，防止表格软件将名称当作公式。
            writer.writerow(
                [
                    "'" + x if isinstance(x, str) and x.startswith(("=", "+", "-", "@")) else x
                    for x in row
                ]
            )


def analyze(commits, changes, folder):
    folder.mkdir(parents=True, exist_ok=True)
    pairs = list(file_pairs(commits))
    scale = list(sizes(commits))
    links = list(followups(commits, changes))
    combinations = groups(commits, changes)
    write_csv(
        folder / "file_pairs.csv", "source test both_count source_count test_count jaccard shas", pairs
    )
    write_csv(folder / "source_size.csv", "files total both ratio", scale)
    write_csv(
        folder / "followups.csv",
        "source_sha test_sha days added shared_issue matched_stem candidate",
        links,
    )
    write_csv(
        folder / "overlap.csv",
        "functions assertions helpers commits",
        [(*key, n) for key, n in combinations.most_common()],
    )
    return pairs, scale, links, combinations
