"""从两份项目样本生成报告插图。运行 python -m analyze.plots。"""

import argparse
from collections import Counter
from datetime import date
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator, PercentFormatter

from .metrics import CATEGORIES, aggregate, read_jsonl, summary

COLORS = ["#32689B", "#E6A044", "#128476", "#BDC9D5"]


def chart(title, xlabel, ylabel):
    fig = Figure(figsize=(10, 5.4), dpi=180)
    fig.subplots_adjust(left=.10, right=.97, top=.80, bottom=.27)
    fig.text(.10, .91, title, fontsize=17, weight="bold", color="#173349")
    ax = fig.subplots()
    ax.set(xlabel=xlabel, ylabel=ylabel)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#E1E7ED")
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    return fig, ax


def save(fig, path, source):
    fig.text(.10, .045, f"Source: {source}\nNon-merge commits  |  Generated {date.today()}",
             fontsize=9, color="#43596B")
    fig.savefig(path)


def render(data, attrs, out, click_rev, attrs_rev):
    commits = list(read_jsonl(data / "commits.jsonl"))
    rows = list(aggregate(commits, read_jsonl(data / "test_changes.jsonl")))
    other = Counter(c["category"] for c in read_jsonl(attrs / "commits.jsonl"))
    if not rows or not other:
        raise ValueError("跨项目绘图需要两份非空样本")
    out.mkdir(parents=True, exist_ok=True)
    source = f"pallets/click @ {click_rev} (n={len(commits)})"
    monthly = [row[0] for row in rows]
    x = range(len(rows))

    def label_months(ax):
        ticks = x[::max(1, (len(rows) + 15) // 16)]
        ax.set_xticks(ticks, [monthly[i]["month"] for i in ticks],
                      rotation=35, ha="right", fontsize=9)

    fig, ax = chart("Click   /   Monthly co-change rate (source or test commits)", "Author month (UTC+8)",
                    "Co-change rate among touched commits (%)")
    ax.plot(x, [m["both_ratio_touch"] if m["total"] > m["other"] else None
                for m in monthly], "o-", color=COLORS[2])
    ax.set_ylim(0, 1.05)
    ax.yaxis.set_major_locator(MaxNLocator(6))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    label_months(ax)
    save(fig, out / "01_trend.png", source)

    fig, ax = chart("Click   /   Monthly commit composition", "Author month (UTC+8)", "Commits")
    bottom = [0] * len(rows)
    for key, color in zip(CATEGORIES, COLORS):
        values = [m[key] for m in monthly]
        ax.bar(x, values, bottom=bottom, label=key.replace("_", " ").title(), color=color)
        bottom = [a + b for a, b in zip(bottom, values)]
    ax.legend(ncol=4, loc="lower left", bbox_to_anchor=(0, 1), frameon=False)
    label_months(ax)
    save(fig, out / "02_composition.png", source)

    totals = Counter(c["category"] for c in commits)
    fig, ax = chart(f"Click   /   Test changes in {totals['both']} co-change commits",
                    "Change type (a commit may appear in multiple bars)", "Commits")
    values = [sum(detail.get(k, 0) for _, detail, _ in rows)
              for k in ("functions", "assertions", "helpers", "parse_error")]
    bars = ax.bar(["Test functions", "Assertions", "Helpers / imports", "Parse errors"],
                  values, color=COLORS, width=.58)
    ax.bar_label(bars, padding=4)
    ax.set_ylim(0, max(1, max(values) * 1.16))
    save(fig, out / "03_breakdown.png", source)

    fig, ax = chart("Click and attrs   /   Overall co-change rates", "Project", "Co-change rate (%)")
    stats = [summary(totals), summary(other)]
    for i, (key, label) in enumerate([("both_ratio_all", "All commits"),
                                      ("both_ratio_touch", "Source or test commits")]):
        values = [s[key] for s in stats]
        bars = ax.bar([i * .34 - .17, i * .34 + .83], values, width=.32,
                      label=label, color=COLORS[i * 2])
        ax.bar_label(bars, labels=[f"{v:.2%}" for v in values], padding=4)
    ax.set_xticks([0, 1], ["Click", "attrs"])
    ax.set_ylim(0, max(.1, max(s["both_ratio_touch"] for s in stats) * 1.2))
    ax.yaxis.set_major_locator(MaxNLocator(6))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.legend(ncol=2, loc="lower left", bbox_to_anchor=(0, 1), frameon=False)
    save(fig, out / "04_comparison.png",
         f"{source}  |  python-attrs/attrs @ {attrs_rev} (n={other.total()})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--attrs", type=Path, default=Path("data/attrs"))
    parser.add_argument("--out", type=Path, default=Path("out/plots"))
    parser.add_argument("--click-rev", default="8.5.1")
    parser.add_argument("--attrs-rev", default="26.1.0")
    render(**vars(parser.parse_args()))
