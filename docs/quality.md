# 提交分类与测试变更验证

我负责项目的验证与质量工作（C，[doc66666](https://github.com/doc66666)）。
我用自建 Git 仓库验证了提交分类和 11 类边界情况，将 A 的采集结果接入 B 的 AST 分析，
并从 Click 的 500 条提交中分层抽取 30 条，对照 Git 原始记录核验日期、文件变更和分类。

## 本轮结果

2026-12-18 在 Windows、Python 3.12.16、Git 2.51.0 下验证 A 的 `2d635f5` 和 B 的
`9111d73`。C 的 14 项测试全部通过，其中 2 项检查样例本身、1 项验证黄金分类、
11 项覆盖边界。全组 `python -m pytest -q -rs` 共 73 项通过，无失败或跳过。

Click 采样终点为 `8.5.1` 对应的 `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`。
两次采样的 SHA 和顺序均与 `git rev-list --no-merges --max-count=N` 一致。

| 样本 | 仅源码 | 仅测试 | 同改 | 其他 | Python 测试文件变更 | 解析失败 |
|---|---:|---:|---:|---:|---:|---:|
| 试跑 50 条 | 4 | 4 | 27 | 15 | 88 | 0 |
| 正式 500 条 | 84 | 49 | 116 | 251 | 300 | 0 |

正式样本中 165 条提交涉及 Python 测试文件。逐条比对提交哈希与文件路径，
300 条变更在 B 的输出中各出现一次，未发现缺失或多余记录。**无法解析文件清单为空**。
该检查覆盖文件记录的完整性，未逐条验证 300 个文件的每个 AST 字段。

## 黄金测试

采用**自建样例**。尚未取得课程的 `populate.sh`。样例只依赖 Git 和 Python，
不访问网络，也不使用本机项目的提交记录。构造脚本拒绝覆盖已有目录。

在项目根目录运行以下命令。样例放在项目外，避免 pytest 误收集其中的测试文件。
若要再次创建样例，换一个尚不存在的目录名。

```sh
python tests/fixtures/make_small_repo.py ../demo-repo
git -C ../demo-repo log main --graph --oneline
git -C ../demo-repo log main --no-merges --format="%h %s" --name-status
python -m pytest -q -rs tests/test_golden.py
```

在 Git Bash 中也可用 `sh tests/fixtures/make_small_repo.sh ../demo-repo` 代替第一条命令。
pytest 在临时目录自动建仓，不需要提前运行脚本。

| 提交说明 | 所在分支 | 实际改动 | 人工分类 |
|---|---|---|---|
| Add readme | main | 新增 README.md | other |
| Add core | main | 新增 src/click/core.py | source_only |
| Add test | feature-tests | 新增 tests/test_core.py | test_only |
| Update core | main | 修改 src/click/core.py | source_only |
| Merge tests | main | 合入 feature-tests，有两个父提交 | 排除 |
| Add usage | main | 新增 docs/usage.md | other |

从 main 回溯有 6 条提交。排除合并点，保留分支上的 Add test，得到 **5 条**。
按仅源码、仅测试、两者同改、其他的顺序，人工预期为 **2、1、0、2**。
根提交也要检查文件列表，仅核对总数会漏掉把根提交当成空提交的问题。

`test_golden_history` 直接从 Git 核对样例结构和文件路径。
`test_golden_categories` 通过 A 的命令行采集，按提交哈希逐条对照预期。
实际结果为 **2、1、0、2**，5 条提交逐一匹配。根提交的 README.md 被识别为新增文件。

## 边界与异常

运行 `python -m pytest -q -rs tests/test_edge_cases.py`。样例的每个提交间隔一分钟，
避免多条提交落在同一秒。先用 Git 验证输入，再用下表验收程序输出。

| 场景 | 验收条件 |
|---|---|
| 合并点 | 不出现在提交列表里 |
| 合入的分支 | 保留分支上的普通提交，计入 test_only |
| 重命名 | Git 的 R100 记录归为 R，保留新路径和 source 分类 |
| 空提交 | 文件列表为空，分类为 other |
| 仅 conftest.py | 即使在仓库根目录也算 test_only |
| 仅文档 | docs/guide.md 算 other |
| 源码删除 | 保留被删路径，状态为 D，分类为 source_only |
| 二进制文件 | assets/data.bin 算 other，程序正常完成 |
| 测试文件语法错误 | 分类为 test_only，记录 SyntaxError，列表清空、计数归零，其他文件仍有输出 |
| 限制最近 3 条 | 按时间倒序依次为 Bad syntax、Add code and test、Add side test，合并点不占名额 |
| 同时修改源码与测试 | 分类为 both，文件列表中包含 source 和 test |

## Click 分层抽查

从 500 条提交中按程序分类分层。对每个完整小写 SHA 的 ASCII 文本计算 SHA-256，
每层按摘要升序取前若干条，再将 30 个 SHA 合并、按原 SHA 升序排列。
使用 `git show --stat` 查看变更范围，另用 `git show --name-status -M`
检查新增、修改、删除和重命名，并核对 UTC+8 作者日期。

| 程序分类 | 抽查数 | 日期及文件清单与 Git 相符 |
|---|---:|---:|
| source_only | 8 | 8 |
| test_only | 7 | 7 |
| both | 8 | 8 |
| other | 7 | 7 |
| 合计 | 30 | 30 |

**分类复核**　[抽查表](spotcheck.csv) 使用约定的七列格式。“人工分类”列存放本次由 AI
根据 Git 原始变更逐条判定的标签，“原因”列记录判定依据。按 SHA 对照程序输出，
两列分类一致 30 条（100%），差异 0 条。这一比例仅表示程序与本次抽查标签的一致程度。
例如 `c9e60ee` 的标题提到并行运行测试，实际改动只有配置、锁文件、文档和变更日志，
按路径归为其他。各层抽样比例不同，不能据此推断全量准确率。

以下三个样例说明了分类规则的适用范围。

- [e39679a](https://github.com/pallets/click/commit/e39679ab8d0cf0a8ce203a881c5ae7f44fadaebc) 只修改
  `src/click/testing.py`。它是包内实现，按规则计入仅源码。
- [2284b76](https://github.com/pallets/click/commit/2284b765d2486052a9773265043e8c048316c99e) 将许可证文档从
  `.rst` 改名为 `.md`。Git 标记为 R100，按新路径归入其他。
- `bd7afd4` 只修改源码注释前的空格，`472bf38` 只改测试函数的说明字符串。
  两者都计入对应路径的改动，不能由此推断程序行为或测试覆盖率发生变化。

## 复现与复核

从项目根目录运行。若已有完整的 Click 仓库，可将下列 `.cache/click` 换为其路径并跳过克隆。
先用 A 的采集入口，再把同一份提交清单直接交给 B，验证过程不依赖月度统计。

```sh
git clone --no-checkout --single-branch --branch 8.5.1 https://github.com/pallets/click.git .cache/click
python -m analyze --repo .cache/click --rev 8.5.1 --limit 500 --collect-only
python -c "from pathlib import Path as P; from analyze.astdiff import run; run(P('.cache/click'), P('data/commits.jsonl'), P('data/test_changes.jsonl'))"
python tests/verify_spotcheck.py --repo .cache/click
```

复核脚本检查采样范围、抽查名单、日期、文件状态及路径、表内一致性和解析失败清单。
人工复核时可用 `git -C .cache/click show --stat 2284b76` 查看原始记录，替换为各行 SHA 即可。
先独立判定，再填写人工分类、是否一致与原因。出现差异时保留原始程序结果并记录误判类型。
