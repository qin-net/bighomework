"""E 负责的报告生成：读取 out/ 下的 CSV，输出 Markdown 表格与关键数字摘要。"""

import argparse
import csv
import sys
from pathlib import Path

CATEGORIES = ("source_only", "test_only", "both", "other")
MONTHLY = ("month", "total", *CATEGORIES, "both_ratio_all", "both_ratio_touch")
BREAKDOWN = ("month", "both", "functions", "assertions", "helpers", "parse_error",
             "assertions_added_only", "helpers_only", "unclassified")
DELTAS = ("month", "functions_added", "asserts_added", "asserts_removed", "asserts_net")


def read_table(path, required):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"找不到表格 {path}")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = [field for field in required if field not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path} 缺少列：{', '.join(missing)}")
        return list(reader)


def number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def ratio(numerator, denominator):
    return numerator / denominator if denominator else 0.0


def percent(value):
    return f"{value * 100:.2f}%"


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def summarize(monthly):
    totals = {key: sum(number(row[key]) for row in monthly) for key in ("total", *CATEGORIES)}
    touch = totals["total"] - totals["other"]
    source_touch = totals["source_only"] + totals["both"]
    return dict(totals, touch=touch,
                ratio_all=ratio(totals["both"], totals["total"]),
                ratio_touch=ratio(totals["both"], touch),
                ratio_source=ratio(totals["both"], source_touch))


def generate(monthly_path, breakdown_path=None, deltas_path=None):
    monthly = read_table(monthly_path, MONTHLY)
    stats = summarize(monthly)
    parts = ["# 报告用表格", ""]

    if monthly:
        parts += [
            f"样本共 {stats['total']} 条非合并提交，其中同改 {stats['both']} 条。",
            "",
            f"- 全部提交中的同改比例（both_ratio_all）：{stats['both']}/{stats['total']} = "
            f"{percent(stats['ratio_all'])}。",
            f"- 触及源码或测试的提交中的同改比例（both_ratio_touch）：{stats['both']}/{stats['touch']} = "
            f"{percent(stats['ratio_touch'])}。",
            f"- 触及源码的提交中的同改比例：{stats['both']}/{stats['source_only'] + stats['both']} = "
            f"{percent(stats['ratio_source'])}。",
        ]
    else:
        parts.append("无数据：月表只有表头。")
    parts += ["", "## 月度汇总", ""]

    rows = [[row["month"], *(str(number(row[key])) for key in ("total", *CATEGORIES)),
             percent(float(row["both_ratio_all"] or 0)), percent(float(row["both_ratio_touch"] or 0))]
            for row in monthly]
    rows.append(["合计", *(str(stats[key]) for key in ("total", *CATEGORIES)),
                 percent(stats["ratio_all"]), percent(stats["ratio_touch"])])
    parts.append(table(["月份", "提交数", "仅源码", "仅测试", "同改", "其他",
                        "both_ratio_all", "both_ratio_touch"], rows))

    if breakdown_path is not None:
        breakdown = read_table(breakdown_path, BREAKDOWN)
        keys = BREAKDOWN[1:]
        sums = {key: sum(number(row[key]) for row in breakdown) for key in keys}
        parts += ["", "## 同改提交中的测试侧变化", "",
                  "一个提交可同时计入测试函数、断言和辅助配置三类；“仅”类互斥，口径见 docs/cases.md。", ""]
        rows = [[row["month"], *(str(number(row[key])) for key in keys)] for row in breakdown]
        rows.append(["合计", *(str(sums[key]) for key in keys)])
        parts.append(table(["月份", "同改", "测试函数", "断言", "辅助配置", "解析失败",
                            "仅新增断言", "仅辅助配置", "未分类"], rows))

    if deltas_path is not None:
        deltas = read_table(deltas_path, DELTAS)
        keys = DELTAS[1:]
        sums = {key: sum(number(row[key]) for row in deltas) for key in keys}
        parts += ["", "## 测试函数与断言增量", "",
                  "统计仅测试和同改提交中解析成功的测试文件，按文件累加。", ""]
        rows = [[row["month"], *(str(number(row[key])) for key in keys)] for row in deltas]
        rows.append(["合计", *(str(sums[key]) for key in keys)])
        parts.append(table(["月份", "新增测试函数", "新增断言", "删除断言", "断言净增"], rows))

    return "\n".join(parts) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="把 out/ 下的 CSV 转成 Markdown 表格")
    parser.add_argument("monthly", type=Path, help="monthly.csv 路径")
    parser.add_argument("--breakdown", type=Path, help="both_breakdown.csv 路径")
    parser.add_argument("--deltas", type=Path, help="monthly_deltas.csv 路径")
    parser.add_argument("--out", type=Path, help="输出文件，默认与 monthly.csv 同目录的 report_tables.md")
    args = parser.parse_args(argv)
    target = args.out or args.monthly.parent / "report_tables.md"
    try:
        text = generate(args.monthly, args.breakdown, args.deltas)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    except (ValueError, OSError) as error:
        print(f"报告生成失败，{error}", file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
