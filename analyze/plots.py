"""从单项目或两份项目样本生成中文报告插图。运行 python -m analyze.plots。"""

import argparse
import json
import warnings
from collections import Counter
from datetime import date
from pathlib import Path, PurePosixPath

from matplotlib import font_manager, rc_context
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import PowerNorm
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter

from .metrics import CATEGORIES, aggregate, read_jsonl
from .study import analyze, paths


def chinese_font():
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for font in (
        "Microsoft YaHei",
        "PingFang SC",
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "SimHei",
        "WenQuanYi Zen Hei",
        "Arial Unicode MS",
    ):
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
    name = {"fastapi": "FastAPI", "flask": "Flask", "click": "Click", "requests": "Requests"}.get(
        name, name
    )
    version = revision or info.get("rev", "")
    if len(version) in (40, 64) and version == info.get("sha"):
        version = version[:10]
    if version == "HEAD":
        version = info.get("sha", "")[:10]
    return name, f"{name} @ {version}" if version else name


def trend_values(monthly):
    # 无有效分母时留空，真实的零同改率仍画在基线上。
    return [m["both_ratio_touch"] if m["total"] > m["other"] else None for m in monthly]


INK, MUTED, GRID = "#173249", "#455F72", "#DFE7EB"
BLUE, AMBER, TEAL, GREY = "#396FA1", "#E6A043", "#007F76", "#CBD5DE"
COLORS = [BLUE, AMBER, TEAL, GREY]


def pct(b, n):
    return f"{b / n:.2%}" if n else "—"


def short(value, limit):
    return value if len(value) <= limit else value[: limit - 1] + "…"


def page(number, title, subtitle, source):
    fig = Figure(figsize=(10, 6.2), dpi=110)
    fig.text(0.055, 0.928, title, fontsize=min(17, 525 / max(1, len(title))), weight="bold")
    fig.text(0.944, 0.932, f"FIG.  {number:02}", ha="right", color=TEAL, weight="bold", fontsize=12)
    fig.text(0.055, 0.872, subtitle, color=MUTED, fontsize=10.4)
    fig.add_artist(Line2D([0.055, 0.945], [0.098, 0.098], transform=fig.transFigure, color=GRID))
    fig.text(0.055, 0.045, "数据  " + short(source, 78), fontsize=8.8, color=MUTED)
    fig.text(0.945, 0.045, f"非合并提交   /   {date.today()}", ha="right", fontsize=8.8, color=MUTED)
    return fig


def axis(fig, box, grid="y"):
    ax = fig.add_axes(box)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6, labelsize=9)
    ax.set_axisbelow(True)
    if grid:
        ax.grid(axis=grid, color=GRID, linewidth=0.75)
        ax.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=5))
    return ax


def time_axis(ax, months):
    n = len(months)
    ticks = list(range(0, n, max(1, (n + 8) // 9)))
    if n > 9 and ticks[-1] != n - 1:
        ticks[-1] = n - 1
    ax.set_xticks(ticks, [months[i]["month"].replace("-", ".") for i in ticks])
    ax.set_xlim(-0.6, n - 0.4)


def trend(name, months, source):
    denominators = [m["total"] - m["other"] for m in months]
    b, n = sum(m["both"] for m in months), sum(denominators)
    fig = page(
        1,
        f"{name}  /  源码与测试的月度同改率",
        f"涉及源码或测试的 {n} 条提交中，{b} 条同改（{pct(b, n)}）。空心点对应 1–4 条相关提交，分母为零时断线。",
        source,
    )
    ax = axis(fig, [0.111, 0.427, 0.825, 0.369])
    x = range(len(months))
    if n:
        ax.axhline(b / n, ls=(0, (4, 3)), color=BLUE, lw=1.1)
    values = trend_values(months)
    ax.plot(x, values, color=TEAL, lw=1.7)
    for i, v in enumerate(values):
        if v is not None:
            ax.plot(
                i,
                v,
                "o",
                color=TEAL,
                mfc="white" if denominators[i] < 5 else TEAL,
                markersize=5,
                mew=1.4,
            )
    ax.set(ylim=(-0.055, 1.055), ylabel="同改率")
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1])
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    time_axis(ax, months)
    ax.tick_params(labelbottom=False)
    if n:
        ax.text(
            1,
            1.045,
            f"虚线为整体同改率   {pct(b, n)}",
            transform=ax.transAxes,
            ha="right",
            fontsize=9,
            color=BLUE,
        )
    low = axis(fig, [0.111, 0.217, 0.825, 0.16])
    low.bar(x, denominators, color="#B0C9DE", width=0.7)
    low.bar(x, [m["both"] for m in months], color=TEAL, width=0.7)
    low.set_ylabel("提交数")
    low.set_ylim(0, max(1, max(denominators)) * 1.18)
    low.yaxis.set_major_locator(MaxNLocator(nbins=3, integer=True))
    time_axis(low, months)
    fig.text(
        0.111,
        0.122,
        "作者月份（UTC+8）     柱高为相关提交总数，深色部分为同改次数。",
        fontsize=9,
        color=MUTED,
    )
    return fig


def composition(name, months, source):
    n = sum(m["total"] for m in months)
    peak = max(months, key=lambda m: m["total"])
    fig = page(
        2,
        f"{name}  /  每月提交构成",
        f"样本中提交最多的月份是 {peak['month']}，共 {peak['total']} 条，其中 {peak['both']} 条同改。图例列出全样本计数。",
        source,
    )
    ax = axis(fig, [0.105, 0.217, 0.837, 0.53])
    bottom = [0] * len(months)
    labels = ("仅源码", "仅测试", "同改", "其他")
    for i in (2, 0, 1, 3):
        vals = [m[CATEGORIES[i]] for m in months]
        ax.bar(
            range(len(vals)),
            vals,
            bottom=bottom,
            label=f"{labels[i]}  {sum(vals)}",
            color=COLORS[i],
            width=0.74,
            edgecolor="white",
            linewidth=0.3,
        )
        bottom = [a + b for a, b in zip(bottom, vals)]
    ax.legend(
        ncol=4,
        loc="lower left",
        bbox_to_anchor=(-0.015, 1.015),
        frameon=False,
        handlelength=1.3,
        columnspacing=2.5,
    )
    ax.set_ylabel("提交数")
    time_axis(ax, months)
    fig.text(
        0.105,
        0.122,
        f"作者月份（UTC+8）     四类互斥，合计 {n} 条。首尾月份可能不完整。",
        fontsize=9,
        color=MUTED,
    )
    return fig


def breakdown(name, rows, combos, source):
    total = sum(combos.values())
    fig = page(
        3,
        f"{name}  /  同改提交中，哪些测试变化一起出现？",
        f"共 {total} 条同改。左图按类型分别计数，右图按三类变化的实际组合计数，每条提交只归入一列。",
        source,
    )
    labels = ["测试函数", "断言", "辅助代码"]
    vals = [sum(row[1].get(k, 0) for row in rows) for k in ("functions", "assertions", "helpers")]
    errors = sum(row[1].get("parse_error", 0) for row in rows)
    fig.text(0.06, 0.78, "a    各类型涉及的提交", weight="bold", fontsize=11)
    fig.text(0.46, 0.78, "b    互斥组合的提交数", weight="bold", fontsize=11)
    left = axis(fig, [0.063, 0.28, 0.292, 0.43], None)
    left.set(xlim=(0, max(total, 1)), ylim=(-0.6, 2.65), xticks=[], yticks=[])
    for y, label, v in zip([2, 1, 0], labels, vals):
        left.barh(y, max(1, total), height=0.19, color="#E8EDF0")
        left.barh(y, v, height=0.19, color=BLUE)
        left.text(0, y + 0.22, label, fontsize=10)
        left.text(
            max(1, total), y + 0.22, f"{v}   ·   {pct(v, total)}", ha="right", fontsize=9.5, color=BLUE
        )
    top = axis(fig, [0.55, 0.417, 0.39, 0.286])
    mat = axis(fig, [0.55, 0.219, 0.39, 0.16], None)
    keys = sorted(combos, key=lambda k: (-combos[k], k))
    counts = [combos[k] for k in keys]
    bars = top.bar(
        range(len(keys)), counts, color=[TEAL if any(k) else GREY for k in keys], width=0.58
    )
    top.bar_label(bars, padding=3, fontsize=10)
    top.set(xticks=[], ylim=(0, max(counts, default=1) * 1.23))
    for j, k in enumerate(keys):
        dots = [i for i, on in enumerate(k) if on]
        if dots:
            mat.plot([j, j], [min(dots), max(dots)], color=TEAL, lw=2, zorder=1)
        for i, on in enumerate(k):
            mat.scatter(j, i, color=TEAL if on else GRID, s=65, zorder=2)
    for ax in (mat, top):
        ax.set_xlim(-0.55, max(0.55, len(keys) - 0.45))
    mat.set(xticks=[], ylim=(2.5, -0.5))
    mat.set_yticks(range(3), labels)
    fig.text(
        0.06,
        0.136,
        f"深色圆点表示出现该类变化。三类均未检出 {combos.get((False, False, False), 0)} 条；含解析失败文件的提交 {errors} 条，单独记录。",
        fontsize=9,
        color=MUTED,
    )
    return fig


def comparison(samples, source):
    fig = page(
        4,
        "项目间同改率比较",
        "同一项目的分子始终是同改次数。三行分母依次缩小，括号中给出实际计数。",
        source,
    )
    ax = axis(fig, [0.219, 0.31, 0.69, 0.415], "x")
    for j, (name, commits) in enumerate(samples):
        counts = Counter(c["category"] for c in commits)
        both = counts["both"]
        dates = [c["date"] for c in commits]
        denoms = [len(commits), len(commits) - counts["other"], both + counts["source_only"]]
        for i, n in enumerate(denoms):
            y = 2 - i + 0.16 - j * 0.32
            ratio = both / n if n else 0
            ax.barh(
                y, ratio, height=0.24, color=[BLUE, TEAL][j], label=short(name, 24) if i == 0 else None
            )
            inside = ratio > 0.76
            ax.text(
                ratio - 0.018 if inside else ratio + 0.012,
                y,
                f"{pct(both, n)}   ({both}/{n})" if n else "无相关提交",
                va="center",
                fontsize=9.5,
                ha="right" if inside else "left",
                color="white" if inside else INK,
            )
        fig.text(
            0.065,
            0.189 - j * 0.052,
            f"{short(name, 24)}    {min(dates)} 至 {max(dates)}     共 {len(commits)} 条，其他 {counts['other']} 条",
            color=[BLUE, TEAL][j],
            fontsize=9.5,
        )
    ax.set_yticks([2, 1, 0], ["全部提交", "涉及源码或测试", "涉及源码"])
    ax.set_xlim(0, 1.04)
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1])
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 1.02), ncol=2, frameon=False)
    return fig


def heatmap(name, commits, pairs, source):
    fig = page(
        5,
        f"{name}  /  源码与测试文件的共同修改",
        f"共观察到 {len(pairs)} 对文件。按参与同改次数排序，展示最多 8 个源码文件和 9 个测试文件。",
        source,
    )

    def frequent(kind, limit):
        freq = Counter(p for c in commits if c["category"] == "both" for p in paths(c, kind))
        return sorted(freq, key=lambda p: (-freq[p], p))[:limit]

    sources, tests = frequent("source", 8), frequent("test", 9)
    if not sources or not tests:
        fig.text(0.5, 0.5, "没有可匹配的源码与测试文件对", ha="center")
        return fig

    def labels(files):
        stems = [PurePosixPath(p).name.removesuffix(".py") for p in files]
        return [
            short(s, 21) if stems.count(s) == 1 else f"{short(s, 17)} [{i + 1}]"
            for i, s in enumerate(stems)
        ]

    lookup = {(a, b): n for a, b, n, *_ in pairs}
    values = [[lookup.get((a, b), 0) for b in tests] for a in sources]
    ax = axis(fig, [0.246, 0.328, 0.61, 0.465], None)
    im = ax.imshow(
        values,
        cmap="Blues",
        norm=PowerNorm(0.55, vmin=0, vmax=max(1, max(map(max, values)))),
        aspect="auto",
        interpolation="nearest",
    )
    ax.set_xticks(
        range(len(tests)), labels(tests), rotation=31, ha="right", rotation_mode="anchor", fontsize=8.8
    )
    ax.set_yticks(range(len(sources)), labels(sources), fontsize=9)
    ax.set_xticks([j - 0.5 for j in range(len(tests) + 1)], minor=True)
    ax.set_yticks([i - 0.5 for i in range(len(sources) + 1)], minor=True)
    ax.tick_params(which="minor", length=0)
    ax.grid(which="minor", color="white", lw=1.4)
    for i, row in enumerate(values):
        for j, v in enumerate(row):
            if v:
                ax.text(
                    j,
                    i,
                    str(v),
                    ha="center",
                    va="center",
                    fontsize=10,
                    color="white" if im.norm(v) > 0.62 else INK,
                )
    cb = fig.colorbar(im, cax=fig.add_axes([0.888, 0.328, 0.014, 0.465]))
    cb.outline.set_visible(False)
    cb.locator = MaxNLocator(nbins=5, integer=True)
    cb.update_ticks()
    cb.ax.tick_params(length=0, labelsize=8)
    fig.text(
        0.246,
        0.812,
        "行  源码文件       列  测试文件       单元格  共同修改次数",
        fontsize=9,
        color=MUTED,
    )
    fig.text(
        0.06,
        0.119,
        "空白为 0 次。色阶为幂次变换（指数 0.55），格内为原始次数。一次提交可涉及多个文件对。",
        fontsize=9,
        color=MUTED,
    )
    return fig


def scale_and_followups(name, scale, links, source):
    fig = page(
        6,
        f"{name}  /  提交规模与后续测试",
        "左图按修改的源码文件数分组。右图仅沿直接父子关系筛查，同一作者日期记作 0 天。",
        source,
    )
    fig.text(0.057, 0.77, "a    修改源码时同步改测试的比例", weight="bold", fontsize=11)
    fig.text(0.539, 0.77, "b    后续测试候选的逐步筛选", weight="bold", fontsize=11)
    ax = axis(fig, [0.114, 0.28, 0.32, 0.406])
    for i, (_, n, b, v) in enumerate(scale):
        ax.bar(i, v or 0, width=0.52, color=TEAL if n >= 5 else GREY)
        ax.text(
            i, (v or 0) + 0.045, f"{pct(b, n)}\n{b} / {n}" if n else "无样本", ha="center", fontsize=9
        )
    ax.set(xlim=(-0.55, 2.55), ylim=(0, 1.28))
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1])
    ax.set_xticks(range(3), ["1 个", "2–5 个", "至少 6 个"])
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_xlabel("修改的源码文件数", labelpad=9)
    ax = axis(fig, [0.54, 0.258, 0.39, 0.431], None)
    levels = [len(links), sum(int(l[3]) for l in links), sum(int(l[-1]) for l in links)]
    texts = ["直接子提交仅改测试，间隔 0–7 天", "新增测试函数或断言", "共享议题编号或文件主名匹配"]
    ax.set(xlim=(0, 1), ylim=(-0.45, 2.68), xticks=[], yticks=[])
    for i, (label, n) in enumerate(zip(texts, levels)):
        y = 2 - i
        ax.barh(y, 1, color="#EAF0F4", height=0.18)
        ax.barh(y, n / max(1, levels[0]), color=[BLUE, BLUE, TEAL][i], height=0.18)
        ax.text(0, y + 0.25, label, fontsize=9.6)
        ax.text(1, y + 0.25, f"{n} 对", ha="right", weight="bold")
    fig.text(
        0.057,
        0.13,
        "灰柱表示样本不足 5 条。筛选从仅改源码的提交出发，按作者日历日计时，候选关系仍需核对代码差异。",
        fontsize=9,
        color=MUTED,
    )
    return fig


def render(data, attrs, out, click_rev=None, attrs_rev=None):
    commits = list(read_jsonl(data / "commits.jsonl"))
    changes = list(read_jsonl(data / "test_changes.jsonl"))
    rows = list(aggregate(commits, changes))
    if not rows:
        raise ValueError("没有可绘制的提交")
    name, label = describe(data, click_rev)
    name = short(name, 18)
    source = f"{short(label, 32)}（{len(commits)} 条）"
    monthly = [r[0] for r in rows]
    samples = [(name, commits)]
    if attrs is not None:
        other = list(read_jsonl(attrs / "commits.jsonl"))
        if not other:
            raise ValueError("对比样本为空")
        other_name, other_label = describe(attrs, attrs_rev)
        samples.append((other_name, other))
    out.mkdir(parents=True, exist_ok=True)
    extra = out / "research"
    pairs, scale, links, combos = analyze(commits, changes, extra)
    style = {
        "font.family": chinese_font(),
        "text.parse_math": False,
        "pdf.fonttype": 42,
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
    }
    with rc_context(style), PdfPages(out / "figures.pdf") as pdf:

        def emit(fig, file):
            fig.savefig(file, dpi=300)
            pdf.savefig(fig)
            fig.clear()

        emit(trend(name, monthly, source), out / "01_trend.png")
        emit(composition(name, monthly, source), out / "02_composition.png")
        emit(breakdown(name, rows, combos, source), out / "03_breakdown.png")
        if attrs is not None:
            joint = f"{source}   /   {short(other_label, 32)}（{len(other)} 条）"
            emit(comparison(samples, joint), out / "04_comparison.png")
        emit(heatmap(name, commits, pairs, source), extra / "05_heatmap.png")
        emit(scale_and_followups(name, scale, links, source), extra / "06_followups.png")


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
