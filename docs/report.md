# 基于 Git 历史与 AST 的 Python 开源项目源码与测试协同演化分析

## 摘要

本文以 `pallets/click` 8.5.1 之前的 500 条可达非合并提交为主样本，以 `python-attrs/attrs` 26.1.0 之前的 500 条提交为对照，回答两个问题：修改源码的提交中有多大比例同时修改测试；共同修改时，测试侧改动的是测试函数、断言还是辅助配置。程序用 `subprocess` 调用 Git 采集提交与文件变更，用路径规则把文件分为源码、测试和其他，再用标准库 `ast` 比较测试文件前后版本的函数、断言和辅助定义。结果显示，Click 的 500 条提交中有 116 条同改（23.20%），在触及源码或测试的 249 条提交中占 46.59%；attrs 对应为 69/500（13.80%）和 69/144（47.92%）。本文同时报告了验证方法与统计口径的局限。

## 1 问题与需求

### 1.1 要回答的问题

在 Python 开源项目的日常开发中，源码修改和测试修改是否放在同一个提交里，可以反映项目的测试习惯。本文把问题拆成两层：

1. **提交级**：在固定版本的最近 N 条可达非合并提交中，仅改源码、仅改测试、二者同改、二者都未触及的提交各有多少？按月给出的分子、分母和比例是多少？
2. **测试文件级**：在二者同改的提交里，测试侧新增、删除或修改了哪些测试函数，增删了多少条断言，是否改动了 import、fixture 或辅助函数？

### 1.2 输入与输出

- 输入：一个 Git 仓库（本地路径或 URL）、一个版本（标签、分支或提交哈希）、采样上限 `--limit`（默认 500）。
- 输出：
  - `data/commits.jsonl`：每条提交一行，含 `sha`、`date`、`subject`、`parents`、`files`（每项含 `path`、`status`、`kind`）和 `category`；
  - `data/test_changes.jsonl`：每个改动的 Python 测试文件一行，含函数增删改、断言计数、辅助改动和 `parse_error`；
  - `out/monthly.csv`、`out/both_breakdown.csv`、`out/monthly_deltas.csv`、`out/monthly_commits.csv`；
  - `out/plots/*.png` 与 `out/report_tables.md`。

### 1.3 固定样本与验收条件

| 仓库 | 标签 | 解析后的终点 SHA | 采样文件 |
| --- | --- | --- | --- |
| pallets/click | `8.5.1` | `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` | `data/commits.jsonl` |
| python-attrs/attrs | `26.1.0` | `7bfc49e9b22d5ba25b6e429524c3d49fee27cb36` | `data/attrs/commits.jsonl` |

验收条件：

1. 自建黄金样例仓库有 5 条普通提交和 1 个合并点，程序分类计数为仅源码 2、仅测试 1、同改 0、其他 2，且逐条 SHA 与人工预期一致。
2. 在新环境中按 README 步骤安装并运行一条命令，能产出 `data/` 与 `out/monthly.csv`。
3. 从真实样本分层抽取 30 条提交人工核对分类；列出程序无法解析的文件。
4. `python -m pytest` 全部通过。

## 2 总体设计

### 2.1 数据流

```
Git 仓库（--repo, --rev, --limit）
        │  A: analyze/gitdata.py    rev-list --no-merges, diff-tree -M
        ▼
data/commits.jsonl  +  data/project.json
        │                         │
        │ B: analyze/astdiff.py   │ D: analyze/metrics.py
        │    git show 取前后版本   │    按月聚合、分母、构成、增量
        ▼                         ▼
data/test_changes.jsonl     out/monthly.csv 等 4 张表
                                  │
                                  ├─ D: analyze/plots.py → out/plots/*.png
                                  └─ E: analyze/report.py → out/report_tables.md
```

`analyze/cli.py` 负责串联：先由 A 采集提交，再在临时目录中调用 B 和 D，确认本次生成 `test_changes.jsonl` 和 `monthly.csv` 后才替换正式输出，避免上次残留的文件掩盖本次失败。B、D 通过文件接口接入，不要求采集时安装下游模块。

### 2.2 模块与分工

| 角色 | 职责 | 主要文件 |
| --- | --- | --- |
| A · 组长 | Git 采集、路径分类、命令行集成与环境 | `analyze/gitdata.py`、`classify.py`、`cli.py`、`discovery.py`、`README.md` |
| B | 测试文件 AST 差异 | `analyze/astdiff.py`、`tests/test_astdiff.py` |
| C | 黄金测试、边界用例与人工抽查 | `tests/test_golden.py`、`tests/test_edge_cases.py`、`docs/spotcheck.csv`、`docs/quality.md` |
| D | 月度统计、图表与案例 | `analyze/metrics.py`、`plots.py`、`study.py`、`docs/cases.md` |
| E | 报告表格生成、论文与交付核对 | `analyze/report.py`、`tests/test_report.py`、`docs/report.md`、`docs/提交清单.md` |

### 2.3 关键设计决定

- **只用标准库调用 Git**：不依赖 GitPython，所有 Git 操作经 `subprocess` 完成。URL 首次运行时以 `--filter=blob:none --no-checkout` 克隆到 `.cache/`，按 URL 哈希隔离缓存。
- **提交范围**：`git rev-list <rev>` 不加 `--first-parent`，因此合入分支上的普通提交会被计入；父节点多于一个的合并提交本身被跳过；最多取最近 N 条。
- **时间口径**：使用作者时间，统一转换为 UTC+8 后的日历日期，格式 `YYYY-MM-DD`。每月归属按作者日期，与按提交拓扑顺序截取最近 N 条分开处理。
- **源码目录可配置**：仓库相关的路径前缀（如 `click/`、`src/click/`，attrs 为 `attr/`、`src/attr/`）通过 `--source-prefix` 传入，未指定时由 `discovery.py` 读取该版本的 Git 文件树自动识别。
- **只读 Git 对象**：旧版本内容一律用 `git show <sha>:<path>` 或父提交取，不读工作区，不切换分支。

## 3 关键实现

### 3.1 文件与提交两级分类

文件级规则在 `analyze/classify.py`：

```python
def classify_path(path: str, prefixes: tuple[str, ...] = CLICK) -> str:
    file = PurePosixPath(path)
    if (
        {"tests", "testing"}.intersection(file.parts[:-1])
        or file.name == "conftest.py"
        or file.match("test_*.py")
        or file.match("*_test.py")
    ):
        return "test"
    if file.suffix == ".py" and any(file.is_relative_to(p) for p in prefixes):
        return "source"
    return "other"
```

提交级分类按优先级合并：同时出现源码与测试为 `both`，只有源码为 `source_only`，只有测试为 `test_only`，其余（含空提交）为 `other`。测试目录下的非 Python 资源也参与提交分类，但 AST 只处理 `.py` 文件。

### 3.2 AST 判断测试函数是否修改

`analyze/astdiff.py` 用 `ast.NodeVisitor` 同时收集模块顶层和类内的 `FunctionDef` / `AsyncFunctionDef`。名字以 `test` 开头的记为测试函数，带 `@pytest.fixture` 装饰器的记为 `fixture:<name>`，其余 `def` 记为 `def:<name>`。同名函数是否修改，比较的是去掉行号后的函数体 AST：

```python
def diff_test_source(old_src: str, new_src: str) -> dict:
    """同名测试只比较函数体。替换一条断言计为删除一条并新增一条。"""
    try:
        old, new = _Snapshot(old_src), _Snapshot(new_src)
    except (SyntaxError, UnicodeError, ValueError, RecursionError) as exc:
        return _empty(type(exc).__name__)

    result = _empty()
    a, b = old.tests, new.tests
    result["functions_added"] = sorted(b.keys() - a.keys())
    result["functions_removed"] = sorted(a.keys() - b.keys())
    result["functions_modified"] = sorted(k for k in a.keys() & b.keys() if a[k] != b[k])
    result["asserts_added"] = sum((new.assertions - old.assertions).values())
    result["asserts_removed"] = sum((old.assertions - new.assertions).values())
    ...
```

这样只改注释、空行或格式不会把函数判为修改；断言按 `(所属函数, AST 结构)` 多重集做差，替换一条断言同时计入一条新增和一条删除。断言口径为 `ast.Assert` 节点，另把 `with pytest.raises(...)` / `with pytest.warns(...)` 的上下文表达式也各计一条。

一个真实例子：2025-10-07 的提交 `91de59c6c8abc8251e7af551cd4546cc964288af` 同时修改 `src/click/core.py`、`tests/test_options.py` 和 `CHANGES.rst`，分类为 `both`；B 的程序在该提交的测试文件上记录新增 2 个测试函数、4 条断言，并因引入 `CliRunner` 而记录 `import` 辅助改动。

### 3.3 重命名与容错

A 只保存重命名后的新路径并记状态 `R`。B 需要旧路径时，用与 A 相同的 `-M` 规则运行 `git diff-tree --root -r -M --diff-filter=R --name-status -z <sha>` 取得新旧路径对应关系，再从父提交读取旧内容。解析失败（`SyntaxError`、`UnicodeDecodeError` 等）不中断流程，`parse_error` 填异常类名，其余字段置空；文件编码先试 `utf-8`，失败再试 `latin-1`。根提交没有父节点，旧内容视为空文件。

## 4 测试

### 4.1 黄金测试

课程提供的 `populate.sh` 小仓库暂未取得，因此按题目描述自建了等价样例（在报告中注明“自建样例”），构造脚本为 `tests/fixtures/make_small_repo.py`。样例在 `main` 上有 5 条普通提交，并有一个已合并的功能分支，分支上的提交随合并点可达：

| 提交说明 | 所在分支 | 实际改动 | 人工分类 |
| --- | --- | --- | --- |
| Add readme | main | 新增 README.md | other |
| Add core | main | 新增 src/click/core.py | source_only |
| Add test | feature-tests | 新增 tests/test_core.py | test_only |
| Update core | main | 修改 src/click/core.py | source_only |
| Merge tests | main | 合入 feature-tests，有两个父提交 | 排除 |
| Add usage | main | 新增 docs/usage.md | other |

排除合并点后得到 5 条提交，人工预期为仅源码 2、仅测试 1、同改 0、其他 2。`tests/test_golden.py` 实际运行结果为 **2、1、0、2**，5 条提交逐一按 SHA 匹配，根提交的 README.md 被正确识别为新增文件。

### 4.2 边界与异常

`tests/test_edge_cases.py` 覆盖 11 类场景：合并点被排除、合入分支的提交被保留、`git mv` 重命名记为 R、空提交归为 other、仅 `conftest.py` 算 test_only、仅 `docs/` 算 other、源码删除保留被删路径、二进制文件正常完成、测试文件语法错误时记录 `SyntaxError` 且其他文件仍有输出、`--limit` 截断时取最近的 N 条且合并点不占名额、同时修改源码与测试归为 both。全部通过。

### 4.3 人工抽查

C 从 Click 的 500 条提交中按程序分类分层抽样：对每个完整 SHA 计算 SHA-256，每层按摘要升序取前若干条，合并后按原 SHA 排序，共 30 条（source_only 8、test_only 7、both 8、other 7）。用 `git show --stat` 与 `git show --name-status -M` 独立核对后，日期、文件清单与分类 **30/30 一致**，差异 0 条；`tests/verify_spotcheck.py` 可复现核对。`docs/spotcheck.csv` 保留每条的 SHA、程序分类、人工分类、程序看到的改动文件和判定原因。该比例只表示程序与本次抽查标签的一致程度，不能据此推断全量准确率。

### 4.4 解析与数据完整性

Click 正式样本 500 条提交中，165 条涉及 Python 测试文件，共 300 条文件级变更；B 的 `data/test_changes.jsonl` 恰好 300 行，与 A 的提交清单逐条对应，**无法解析文件清单为空**（0 条 `parse_error`）。测试套件共 109 项（含 D 的指标、绘图、发现规则测试与 E 的报告测试），`python -m pytest -q` 全部通过。

## 5 案例分析

以下数字均由 `python -m analyze.report` 从 `out/monthly.csv` 等表格生成，表格全文见 `out/report_tables.md`；图表位于 `out/plots/`，每个案例的 SHA 均可在 Click 仓库用 `git show` 复核。文中图 1–6 的数据来源为 Click 8.5.1 样本（`data/commits.jsonl`、`data/test_changes.jsonl`）与 attrs 26.1.0 对照样本（`data/attrs/commits.jsonl`），由 `python -m analyze --full` 于 2026-12-21 生成。

### 5.1 总体结果

Click 500 条提交中，仅源码 84、仅测试 49、同改 116、其他 251：

- 全部提交中的同改比例（`both_ratio_all`）：116/500 = **23.20%**；
- 触及源码或测试的提交中的同改比例（`both_ratio_touch`）：116/249 = **46.59%**；
- 触及源码的提交中的同改比例：116/200 = **58.00%**。

![项目间同改率比较](../out/plots/04_comparison.png)

| 项目 | 仅源码 | 仅测试 | 同改 | 其他 | 全部提交中同改 | 触及源码或测试中同改 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Click 8.5.1 | 84 | 49 | 116 | 251 | 116/500 = 23.20% | 116/249 = 46.59% |
| attrs 26.1.0 | 34 | 41 | 69 | 356 | 69/500 = 13.80% | 69/144 = 47.92% |

两个项目在“触及源码或测试”口径下接近（46.59% 对 47.92%）；按全部提交计算，Click 高 9.40 个百分点，主要因为 attrs 的“其他”提交占 71.2%。样本时间范围和路径规则不同，不能据此判断测试质量。

### 5.2 月度分布

![月度同改率与提交数](../out/plots/01_trend.png)

![月度提交构成](../out/plots/02_composition.png)

月度全表见 `out/report_tables.md`。两个典型月份：

- **2025-01**：共 12 条提交，10 条为其他，触及源码或测试的只有 2 条且都同改，`both_ratio_touch` 为 100%，但 `both_ratio_all` 仅 16.67%。小分母会造成尖峰，图中用空心点标出相关提交少于 5 条的月份，并同时给出月度提交数柱状图。
- **2026-05**：样本中提交最多的月份，79 条中 27 条同改（`both_ratio_touch` 51.92%），是新增测试函数（63 个）和断言（新增 172 条、净增 141 条）最多的月份。

### 5.3 同改时测试侧改了什么

![同改中的测试变化](../out/plots/03_breakdown.png)

116 次同改中，105 次增删或修改了测试函数，102 次增删了断言，52 次变更了 import、fixture 或辅助函数，0 次解析失败；各类可以重叠。9 次未命中上述任一字段，记为未分类，不能推断其测试文件没有变化。严格按 B 的字段，只有断言增加且无其他标记的提交为 0 次，仅有辅助变更的为 2 次——在测试函数中插入断言通常也会触发函数修改，因此“仅新增断言”不能衡量所有添加断言的行为。

`out/monthly_deltas.csv` 按文件累加（仅测试和同改提交，解析成功）：新增测试函数 362 个，新增断言 1034 条、删除 400 条，净增 634 条。

### 5.4 三个案例提交

1. **修复选项行为时一并加入回归测试**——2025-10-07，`91de59c6c8abc8251e7af551cd4546cc964288af`，同时修改 `src/click/core.py`、`tests/test_options.py` 和 `CHANGES.rst`。新增 2 个测试函数和 4 条断言，并引入 `CliRunner`，是同改提交同时涉及函数、断言、辅助配置三类的典型。
2. **同一天分两次提交的异常处理修复**——2025-09-11，`555fa9bb37770a6845a98be60b0c84876775552e` 只改 `src/click/core.py`，其直接子提交 `92129c552da88ac30b578132031efa4b003ecc46` 只改 `tests/test_context.py`，新增 `test_with_resource_exception`。两条标题都指向 #2447。统计上分别计入仅源码和仅测试，同改分子为零；按提交统计无法判断修复最终是否有测试覆盖，D 在 `docs/cases.md` 与 `out/plots/research/followups.csv` 中对这类“分开提交的补测”做了单独分析（样本内筛出 11 对候选，2 对有明确证据）。
3. **小分母造成的 100%**——2025-01 的 `both_ratio_touch` 为 100%，来自 `0b7a9acc63dac907088de7d9238f7f4b2afe02ea` 和 `4ece17a107d7b2e8bc3bd14356c2b53038fe41cf` 两次同改，详见 `docs/cases.md` 案例 3。

### 5.5 扩展分析

![文件共改热力图](../out/plots/research/05_heatmap.png)

![提交规模与补测证据](../out/plots/research/06_followups.png)

`out/plots/research/` 提供研究附图：图 5 为文件共改热力图（`src/click/core.py` 与 `tests/test_options.py` 同改 33 次，原始次数最多；`src/click/testing.py` 与 `tests/test_testing.py` 的 Jaccard 系数 45.83% 更高），图 6 为提交规模与补测证据。完整数字见 `docs/cases.md` 第 4–6 节及 `out/plots/research/*.csv`。

## 6 总结与分工

### 6.1 结论

- 在 Click 最近 500 条非合并提交中，约 23% 的提交同时修改源码和测试；若只看触及源码或测试的提交，这一比例接近一半（46.59%）；若只看触及源码的提交，为 58.00%。
- 同改提交的测试侧以增删改测试函数和断言为主（分别为 105 和 102 次），辅助配置变化相对少（52 次），且三者高度重叠。
- 月度比例受小分母影响明显，应结合提交数和分子分母绝对值解读。

### 6.2 局限

1. **同提交没改测试不等于没有测试**：已有测试或后续补测（如 `555fa9b` → `92129c5`）不体现在同改分子里；本文只衡量“是否放在同一提交”。
2. **静态分析的能力边界**：AST 只能看到被改动的测试文件；动态导入、字符串拼接的断言、由外部插件注入的 fixture 无法识别；`pytest.raises` / `pytest.warns` 只是近似计入断言。
3. **路径规则的近似**：源码前缀由文件树自动推断，历史改名、示例目录或特殊布局可能误判，可用 `--source-prefix` 覆盖；测试目录下的非 Python 资源也计为 test，但 AST 不处理。
4. **样本范围**：每个项目只取固定标签前 500 条提交，按拓扑顺序截取，未必覆盖完整月份；作者日期可能受历史重写影响。
5. **人工抽查**：30 条样本各层抽样比例不同，只能说明规则在这些样本上一致，不能外推全量准确率。

### 6.3 分工与提交记录

| 角色 | 成员 | 主要文件 |
| --- | --- | --- |
| A · 组长 | taqminum | `analyze/gitdata.py`、`classify.py`、`cli.py`、`discovery.py`、`README.md` |
| B | xycx666 | `analyze/astdiff.py`、`tests/test_astdiff.py`、`tests/fixtures/astdiff/*` |
| C | doc66666（Yuheng Gong） | `tests/test_golden.py`、`tests/test_edge_cases.py`、`tests/verify_spotcheck.py`、`docs/quality.md`、`docs/spotcheck.csv` |
| D | Zhen | `analyze/metrics.py`、`plots.py`、`study.py`、`docs/cases.md`、`tests/test_metrics.py`、`tests/test_study.py` |
| E | qin-net | `analyze/report.py`、`tests/test_report.py`、`docs/report.md`、`docs/提交清单.md` |

### 6.4 仓库与运行方式

- GitHub 仓库：<https://github.com/qin-net/bighomework>
- 环境：Python 3.11+（开发环境为 3.12）、Git；`pip install -r requirements.txt`（仅 `pytest`、`matplotlib`）。
- 复现命令（在仓库根目录）：

```sh
python -m pytest -q
python -m analyze --repo https://github.com/python-attrs/attrs.git --rev 26.1.0 --limit 500 --data-dir data/attrs --out out/attrs --collect-only
python -m analyze --repo https://github.com/pallets/click.git --rev 8.5.1 --limit 500 --out out --full --compare-data data/attrs
python -m analyze.report out/monthly.csv --breakdown out/both_breakdown.csv --deltas out/monthly_deltas.csv
```

- 固定版本哈希：Click `8.5.1` → `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`；attrs `26.1.0` → `7bfc49e9b22d5ba25b6e429524c3d49fee27cb36`。
- 表格全文：`out/report_tables.md`（由 `analyze.report` 生成，报告中的汇总数字均取自该文件）；验证细节见 `docs/quality.md`，案例与口径见 `docs/cases.md`。
