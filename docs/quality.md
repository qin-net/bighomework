# 提交分类与测试变更验证

## 黄金测试

采用**自建样例**。尚未取得课程的 `populate.sh`。样例只依赖 Git 和 Python，
不访问网络，也不使用本机项目的提交记录。构造脚本拒绝覆盖已有目录。

在项目根目录运行以下命令。若要再次创建样例，换一个尚不存在的目录名。

```sh
python tests/fixtures/make_small_repo.py demo-repo
git -C demo-repo log main --graph --oneline
git -C demo-repo log main --no-merges --format="%h %s" --name-status
python -m pytest -q -rs tests/test_golden.py
```

在 Git Bash 中也可用 `sh tests/fixtures/make_small_repo.sh demo-repo` 代替第一条命令。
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
