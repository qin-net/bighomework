# 提交分类与测试变更验证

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
`test_golden_categories` 通过命令行读取程序输出，按提交哈希逐条对照人工分类。
只有后者通过才能说明程序在黄金样例上分类正确。跳过的测试不计入验收结果。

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

## Click 人工抽查

目前没有正式样本，`spotcheck.csv` 只有表头。一致率、误判数和解析失败数尚未统计。

1. 固定全组的 Click 版本、终点哈希和样本范围。按程序分类分层，从约 500 条提交中抽取
   30 个不同的 SHA，每类至少 5 条。若某类不足 5 条，先报告实际数量并与组内确认范围。
2. 逐条执行 `git show --stat <sha>`，遇到重命名或删除再用
   `git show --name-status -M <sha>`。先独立判断分类，再与程序输出对照。
3. 逐行记录差异原因和对应问题。样本一致率为一致条数除以实际复核条数。
   由于各类抽取比例可能不同，该值只描述抽查样本。
4. 从同一轮 `data/test_changes.jsonl` 记录非空的 `parse_error`，按 SHA、文件路径、
   异常类型列出，和提交分类误判分别统计。
