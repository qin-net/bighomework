"""从单项目或两份项目样本生成中文报告插图。运行 python -m analyze.plots。"""

import argparse
import json
import warnings
from matplotlib import font_manager, rc_context
from collections import Counter
from datetime import date
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator, PercentFormatter

from .metrics import CATEGORIES, aggregate, read_jsonl, summary

COLORS = ["#32689B", "#E6A044", "#128476", "#BDC9D5"]


def chinese_font():
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for font in ("Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Source Han Sans SC",
                 "SimHei", "WenQuanYi Zen Hei", "Arial Unicode MS"):
        if font in installed:
            return font
    warnings.warn("未找到中文字体，请安装 Noto Sans CJK SC 后重新绘图")
    return "DejaVu Sans"


def describe(folder, revision):
    meta = folder / "project.json"
    info = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
    name = info.get("name", folder.resolve().name)
    if not info:
        # 旧数据未记录项目名。只对已知的课程采样终点恢复原图注。
        first = next(read_jsonl(folder / "commits.jsonl"), {})
        legacy = {
            "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1": ("click", "8.5.1"),
            "7bfc49e9b22d5ba25b6e429524c3d49fee27cb36": ("attrs", "26.1.0"),
        }
        if first.get("sha") in legacy:
            name, info["rev"] = legacy[first["sha"]]
    name = {"fastapi": "FastAPI", "flask": "Flask", "click": "Click",
            "requests": "Requests"}.get(name, name)
    version = revision or info.get("rev", "")
    if len(version) in (40, 64) and version == info.get("sha"):
        version = version[:10]
    if version == "HEAD":
        version = info.get("sha", "")[:10]
    return name, f"{name} @ {version}" if version else name


def trend_values(monthly):
    # 无有效分母时留空，真实的零同改率仍画在基线上。
    return [m["both_ratio_touch"] if m["total"] > m["other"] else None for m in monthly]


def chart(title, xlabel, ylabel):
    fig = Figure(figsize=(10, 5.4), dpi=180)
    fig.subplots_adjust(left=.10, right=.97, top=.80, bottom=.27)
    fig.text(.10, .91, title, fontsize=min(17, 610 / max(1, len(title))), weight="bold", color="#173349")
    ax = fig.subplots()
    ax.set(xlabel=xlabel, ylabel=ylabel)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#E1E7ED")
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    return fig, ax


def save(fig, path, source):
    fig.text(.10, .045, f"数据来源： {source}\n非合并提交  |  生成日期 {date.today()}",
             fontsize=9, color="#43596B")
    fig.savefig(path)


def render(data, attrs, out, click_rev=None, attrs_rev=None):
    with rc_context({"font.family": chinese_font(), "text.parse_math": False}):
        _render(data, attrs, out, click_rev, attrs_rev)


def _render(data, attrs, out, click_rev, attrs_rev):
    commits = list(read_jsonl(data / "commits.jsonl"))
    rows = list(aggregate(commits, read_jsonl(data / "test_changes.jsonl")))
    if not rows:
        raise ValueError("没有可绘制的提交")
    out.mkdir(parents=True, exist_ok=True)
    name, label = describe(data, click_rev)
    source = f"{label}（{len(commits)} 条）"
    monthly = [row[0] for row in rows]
    x = range(len(rows))

    def label_months(ax):
        ticks = x[::max(1, (len(rows) + 12) // 13)]
        ax.set_xticks(ticks, [monthly[i]["month"] for i in ticks],
                      rotation=35, ha="right", fontsize=9)

    fig, ax = chart(f"{name}   /   每月涉及源码或测试的提交中，有多少同时改了两者？", "作者月份（UTC+8）",
                    "同改比例")
    ax.plot(x, trend_values(monthly), "o-", color=COLORS[2], markersize=4)
    ax.text(0, 1.05, "仅连接相邻且有数据的月份。空白表示没有相关提交，0% 表示有相关提交但没有同改。",
            transform=ax.transAxes, fontsize=10, color="#43596B")
    ax.set_ylim(-.035, 1.05)
    ax.yaxis.set_major_locator(MaxNLocator(6))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    label_months(ax)
    save(fig, out / "01_trend.png", source)

    fig, ax = chart(f"{name}   /   每个月都改了什么？", "作者月份（UTC+8）", "提交次数")
    bottom = [0] * len(rows)
    labels = ("仅源码", "仅测试", "源码和测试同改", "其他")
    for key, color, label in zip(CATEGORIES, COLORS, labels):
        values = [m[key] for m in monthly]
        ax.bar(x, values, bottom=bottom, label=label, color=color)
        bottom = [a + b for a, b in zip(bottom, values)]
    ax.legend(ncol=4, loc="lower left", bbox_to_anchor=(0, 1), frameon=False)
    label_months(ax)
    save(fig, out / "02_composition.png", source)

    totals = Counter(c["category"] for c in commits)
    fig, ax = chart(f"{name}   /   {totals['both']} 次同改中，测试改了什么？",
                    "一次提交可以同时计入多类", "提交次数")
    values = [sum(detail.get(k, 0) for _, detail, _ in rows)
              for k in ("functions", "assertions", "helpers", "parse_error")]
    bars = ax.bar(["测试函数", "断言", "辅助代码或导入", "解析失败"],
                  values, color=COLORS, width=.58)
    ax.bar_label(bars, padding=4)
    ax.set_ylim(0, max(1, max(values) * 1.16))
    save(fig, out / "03_breakdown.png", source)

    if attrs is None:
        return
    other = Counter(c["category"] for c in read_jsonl(attrs / "commits.jsonl"))
    if not other:
        raise ValueError("对比样本为空")
    other_name, other_label = describe(attrs, attrs_rev)
    fig, ax = chart("两个项目的源码与测试同改比例", "项目", "同改比例")
    stats = [summary(totals), summary(other)]
    for i, (key, label) in enumerate([("both_ratio_all", "全部提交中"),
                                      ("both_ratio_touch", "涉及源码或测试的提交中")]):
        values = [s[key] for s in stats]
        bars = ax.bar([i * .34 - .17, i * .34 + .83], values, width=.32,
                      label=label, color=COLORS[i * 2])
        ax.bar_label(bars, labels=[f"{v:.2%}" for v in values], padding=4)
    ax.set_xticks([0, 1], [name, other_name])
    ax.set_ylim(0, max(.1, max(s["both_ratio_touch"] for s in stats) * 1.2))
    ax.yaxis.set_major_locator(MaxNLocator(6))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.legend(ncol=2, loc="lower left", bbox_to_anchor=(0, 1), frameon=False)
    save(fig, out / "04_comparison.png",
         f"{source}  |  {other_label}（{other.total()} 条）")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--attrs", "--compare-data", type=Path)
    parser.add_argument("--out", type=Path, default=Path("out/plots"))
    parser.add_argument("--click-rev", default=None)
    parser.add_argument("--attrs-rev", default=None)
    args = parser.parse_args()
    if args.attrs is None and args.data == Path("data") and Path("data/attrs/commits.jsonl").exists():
        args.attrs = Path("data/attrs")
    render(**vars(args))
