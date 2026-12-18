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
