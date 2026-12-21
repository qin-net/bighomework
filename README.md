# 基于 Git 历史与 AST 的 Python 开源项目源码与测试协同演化分析

研究 Python 项目中源码与测试共同修改的频率，并分析测试函数、断言和辅助配置的变化。

| 角色 | 职责 | 主要文件 |
| --- | --- | --- |
| A · 组长 | Git 采集、分类、集成与环境 | `analyze/gitdata.py`、`classify.py`、`cli.py`、README |
| B | 测试文件 AST 差异 | `analyze/astdiff.py` |
| C | 黄金测试、边界检查与人工抽查 | `tests/test_golden.py`、`docs/quality.md` |
| D | 月度统计与绘图 | `analyze/metrics.py`、`plots.py` |
| E | 报告与复现 | `analyze/report.py`、`docs/report.md` |

## 安装

在仓库根目录执行。开发环境为 Python 3.11 和 Git 2.49，Git 需在 PATH 中。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

使用 `feature/角色-内容` 分支。请各自提交负责的代码，在 PR 中关联自己的 Issue，经另一位成员审核且 `python -m pytest` 通过后合并。缓存、虚拟环境与生成的数据不入库。

## 用一个仓库地址生成中文图表

在虚拟环境中运行以下任一命令。默认读取仓库 HEAD 最近 500 条可达的非合并提交，历史不足时使用全部普通提交。GitHub 分支页面会使用链接中的分支，显式指定的 `--rev` 优先。

```powershell
python -m analyze --repo https://github.com/psf/requests
python -m analyze --repo https://github.com/pypa/sampleproject.git
```

省略 `--rev` 时，默认写入 `data/<项目名>/` 和 `out/<项目名>/`。项目名取地址末段或本地目录名。项目同名时可用 `--data-dir` 和 `--out` 分开保存。查看 `project.json` 可核对版本、完整 SHA 和识别出的源码路径。

单项目自动生成月度同改率、提交构成和测试改动三张图。已有第二份数据时可用下面的命令补充跨项目对比，无需重新采集。

```powershell
python -m analyze.plots --data data/requests --compare-data data/sampleproject --out out/requests/plots
```

完整分析命令也可加 `--compare-data data/sampleproject`。绘图优先使用系统中文字体，缺字时可安装思源黑体或 Noto Sans CJK SC。趋势图只连接连续有相关提交的月份。没有涉及源码或测试的提交时，分母为零，图中留空。若某月前后都留空，该月会单独显示一个点。0% 表示有相关提交且无同改。

## 复现提交采集

运行命令时，当前目录应为本项目根目录。显式指定 `--rev` 时默认写入 `data/commits.jsonl`，每行对应一次提交。下列命令分别保存 Click 的试跑、正式样本和 attrs 的对比样本，三次运行互不覆盖。

```powershell
python -m pytest -q
python -m analyze --repo https://github.com/pallets/click.git --rev 8.5.1 --limit 50 --data-dir data/click-50 --out out/click-50 --collect-only
python -m analyze --repo https://github.com/python-attrs/attrs.git --rev 26.1.0 --limit 500 --data-dir data/attrs --out out/attrs --collect-only
python -m analyze --repo https://github.com/pallets/click.git --rev 8.5.1 --limit 500 --out out --full --compare-data data/attrs
```

本地仓库可直接传路径，例如 `python -m analyze --repo ../click --rev main --limit 50 --out out/`。分析只读取提交中的内容。URL 首次运行会以 `--filter=blob:none --no-checkout` 克隆到 `.cache/`，缓存按 URL 隔离。已存在的标签直接复用，分支会先刷新。Git 按需下载文件内容，首次读取某个版本时可能仍需联网。程序会打印本地仓库路径和本次采样的终点哈希。

| 选项 | 作用 |
| --- | --- |
| `--repo`、`--rev` | 仓库路径或 URL 必填。版本可选，支持标签、分支或完整提交哈希 |
| `--limit` | 正整数，默认 500，历史不足时保留全部符合条件的提交 |
| `--data-dir` | JSONL 目标目录，指定版本时默认 `data/`。同目录复跑会替换原来的 `commits.jsonl` |
| `--out` | D 的统计表目录，指定版本时默认 `out/`，与 JSONL 目录独立 |
| `--source-prefix` | 传入仓库相对目录，可重复传入以替换整组默认前缀，例如 `--source-prefix src/pkg/ --source-prefix pkg/` |
| `--collect-only` | 只运行 Git 采集和分类 |
| `--full` | 强制运行 A、B、D，缺少任一模块时返回非零状态 |

默认命令在 B、D 两个模块都存在时调用它们。使用默认数据目录分析 Click 时，如果已采集 `data/attrs/commits.jsonl`，会自动生成第 4 张对比图。其他项目用 `--compare-data` 指定比较对象。之前留在输出目录的下游文件不会自动删除，请勿将其视为新结果。团队最终复跑时应加 `--full`。

### 固定采样版本

| 仓库 | 标签 | 解析后的提交 SHA | 采样文件 |
| --- | --- | --- | --- |
| pallets/click | `8.5.1` | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` | `data/commits.jsonl` |
| python-attrs/attrs | `26.1.0` | `7bfc49e9b22d5ba25b6e429524c3d49fee27cb36` | `data/attrs/commits.jsonl` |

复跑时请比对终点 SHA。若标签发生移动，可直接将 `--rev` 改为表中哈希。采样顺序按 `git rev-list --no-merges --max-count=500` 核对，遍历所有可达分支。合并提交本身不计入，合入分支上的普通提交计入。每月归属依据 **作者时间转换到 UTC+8 后的日历日期**，与选取最近 N 条提交的 Git 遍历顺序分开处理。

### 字段与分类

`commits.jsonl` 为 UTF-8 文本。`sha` 和 `parents` 使用完整哈希，根提交的 `parents` 为 `[]`。`date` 格式为 `YYYY-MM-DD`，`subject` 是提交标题。`files` 每项包含 `path`、`status` 和 `kind`。

1. 路径包含独立目录 `tests/` 或 `testing/`，或文件名匹配 `test_*.py`、`*_test.py`、`conftest.py`，标为 `test`。测试资源也参与分类，B 只解析 `.py`。
2. 读取选定版本的 Git 文件树，按非测试 Python 文件识别顶层包、单文件模块、子项目中的 src 布局。对 src 下的包也匹配迁移前的顶层同名目录。优先排除文档、示例、构建和工具目录。课程样本 attrs 沿用 `src/attr/`、`attr/` 口径。自动推断无法覆盖所有历史改名或复杂目录，可重复指定 `--source-prefix` 覆盖识别结果。
3. 其余文件标为 `other`。源码与测试同时出现为 `both`，出现其中一种为 `source_only` 或 `test_only`，两者均未出现为 `other`。空提交也保留，归为 `other`。
4. Git 状态 `A/M/D/R` 对应新增、修改、删除、重命名。根提交按新增处理。文件类型变化按修改处理。重命名用 `-M` 识别，按新路径分类并保存，删除记录原路径。若 B 需要重命名前路径，可用 `git diff-tree --root -r -M --no-commit-id --name-status -z <sha>` 找出旧路径，再从父提交取内容。

### 联调约定

A 已提供下面两处调用，B、D 已接入。传递的路径均为 `pathlib.Path`，请使用传入的输出路径，避免写死目录。

| 模块 | 入口 | 预期产出 |
| --- | --- | --- |
| B | `analyze.astdiff.run(repo, commits, changes)` | 从 `repo` 和 `commits` 读取，写入 `changes` 指定的 `test_changes.jsonl` |
| D | `analyze.metrics.run(commits, changes, out_dir)` | 在 `out_dir` 生成 `monthly.csv` 和其他 CSV 表 |

CLI 为每次下游运行提供新的临时输出目录，确认本次生成了两份必要文件才发布至正式目录。A 的接口测试使用模拟模块验证调用与异常路径。实际月表需要 B、D 的代码。

### 验证

`python -m pytest -q` 在本地临时仓库中运行，测试不依赖 GitHub。分类规则见 `tests/test_classify.py`，历史与缓存见 `tests/test_gitdata.py`，命令行和下游接口见 `tests/test_cli.py`。

A 的自建回归样例有 5 个普通提交和 1 个合并提交，预期仅源码 2、仅测试 1、同改 0、其他 2。样例同时检查每条提交的身份。课程 `populate.sh` 和 30 条人工抽查由 C 独立核验。

## D 的月表与图表

按上文固定版本完成安装后，在根目录运行以下命令。Click 使用完整流水线，attrs 只需采集分类。先采集 attrs，再运行 Click 即可生成四张图。已有两份样本且只想重画时，运行 `python -m analyze.plots`。

```powershell
python -m analyze --repo https://github.com/python-attrs/attrs.git --rev 26.1.0 --limit 500 --data-dir data/attrs --out out/attrs --collect-only
python -m analyze --repo https://github.com/pallets/click.git --rev 8.5.1 --limit 500 --out out --full --compare-data data/attrs
```

- `out/monthly.csv` 以全部提交为分母计算 `both_ratio_all`，以仅源码、仅测试和同改三类之和为分母计算 `both_ratio_touch`。首末月之间缺失的月份补零，分母为零时表中记 0，趋势图留空。完全空的输入只写表头。
- `out/monthly_commits.csv` 按月份列出每条提交的作者日期、分类和完整 SHA。按月和分类筛选后，可逐项复核月表。
- `out/both_breakdown.csv` 记录同改提交中的测试变化，`out/monthly_deltas.csv` 记录每月新增测试函数和断言增减。详见[案例与统计口径](docs/cases.md)。
- `out/plots/` 包含同改率趋势、提交构成、同改中的测试变化和项目对比四张 PNG。绘图直接读取 JSONL。更换样本时用 `--data` 和 `--compare-data` 指定两组数据目录，自动读取项目元数据。用 `--out` 指定图片目录。

### 研究附图与复核表

运行上面的双项目命令后，`out/plots/` 根目录保留四张规定的 PNG，`figures.pdf` 合并主图和附图，PNG 均为 300 dpi。只有单项目时跳过图 4。已有两份数据可运行 `python -m analyze.plots --data data --compare-data data/attrs --out out/plots` 重绘。无需安装新的运行依赖。

`out/plots/research/` 中的图 5 展示文件共同修改热力图，图 6 展示提交规模与后续测试候选。复核数据包括 `overlap.csv`（三类测试变化的互斥组合）、`file_pairs.csv`（文件对、Jaccard 系数与 SHA）、`source_size.csv`（按修改的源码文件数分组）、`followups.csv`（父子关系及补测证据）。详见 [案例与分析限制](docs/cases.md)。

## E 的报告表格

完成上面的双项目命令后，在根目录运行。`analyze.report` 读取 `out/` 下的 CSV，输出 Markdown 表格和关键数字摘要到 `out/report_tables.md`。只传月表时仅生成月度汇总；`--breakdown`、`--deltas` 可选，`--out` 可指定输出文件。六章论文正文见 [docs/report.md](docs/report.md)，交付前逐项核对 [docs/提交清单.md](docs/提交清单.md)。

```powershell
python -m analyze.report out/monthly.csv --breakdown out/both_breakdown.csv --deltas out/monthly_deltas.csv
```
