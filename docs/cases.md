# Click 源码与测试如何一起修改

样本沿用 README 的固定终点和路径规则。两个项目各取 500 条可达的非合并提交，按 UTC+8 作者日期归月。案例中的 SHA 均来自 Click，可在 Click 仓库运行 `git show <SHA>` 复核。

## 1. 修复选项行为时一并加入回归测试

2025-10-07，[91de59c](https://github.com/pallets/click/commit/91de59c6c8abc8251e7af551cd4546cc964288af) 同时修改 `src/click/core.py`、`tests/test_options.py` 和 `CHANGES.rst`。问题 #3084 涉及带有默认值的选项。用户只传入 `--name` 时，程序应采用指定的 `flag_value`。另一个用例传入 `--count`，验证字符串形式的选项值能转成整数并执行一次循环。

这次提交新增 2 个测试函数和 4 条断言，还引入了 `CliRunner`。因此它在月表中只贡献 1 次同改，在构成图的函数、断言、辅助配置三栏各出现 1 次。

## 2. 同一天分两次提交的异常处理修复

2025-09-11，[555fa9b](https://github.com/pallets/click/commit/555fa9bb37770a6845a98be60b0c84876775552e) 只改了 `src/click/core.py`，让上下文退出时向资源清理栈传递异常信息。其直接子提交 [92129c5](https://github.com/pallets/click/commit/92129c552da88ac30b578132031efa4b003ecc46) 只改了 `tests/test_context.py`，新增 `test_with_resource_exception`，覆盖正常退出、资源处理异常以及异常继续向外传播等路径。

两条标题都指向 #2447，父子关系和测试内容也吻合。统计上它们分别贡献一次仅源码和一次仅测试，同改分子为零。按提交统计能衡量修改是否同时提交，单凭这个指标无法判断修复最终是否有测试覆盖。

## 3. 2025 年 1 月的 100% 来自两次同改

当月共 12 条，10 条为其他，触及源码或测试的只有以下两条。

- 01-10 的 [0b7a9ac](https://github.com/pallets/click/commit/0b7a9acc63dac907088de7d9238f7f4b2afe02ea) 支持在装饰器中定制帮助选项，修改了 `src/click/` 下的 `__init__.py`、`core.py`、`decorators.py`，以及 `tests/test_options.py` 和 `CHANGES.rst`。
- 01-12 的 [4ece17a](https://github.com/pallets/click/commit/4ece17a107d7b2e8bc3bd14356c2b53038fe41cf) 扩展 Choice 归一化，修改了 `src/click/` 下的 `core.py`、`exceptions.py`、`types.py`，以及 `tests/` 下的 `test_basic.py`、`test_formatting.py`、`test_info_dict.py`、`test_normalization.py`、`test_types.py` 和 `CHANGES.rst`、`docs/options.rst`。

因此触及源码或测试的同改率为 2/2，全部提交中的同改率仅为 2/12（16.67%）。小分母容易造成尖峰，读趋势图时应同时查看月度堆叠柱和月表。样本从固定终点向前截取，未必包含对应月份的全部历史。

## 两个项目的同改率

| 项目 | 仅源码 | 仅测试 | 同改 | 其他 | 全部提交中同改 | 触及源码或测试的提交中同改 |
|---|---:|---:|---:|---:|---:|---:|
| Click 8.5.1 | 84 | 49 | 116 | 251 | 116/500 = 23.20% | 116/249 = 46.59% |
| attrs 26.1.0 | 34 | 41 | 69 | 356 | 69/500 = 13.80% | 69/144 = 47.92% |

按全部提交计算，Click 高 9.40 个百分点。attrs 的其他提交占 71.2%，Click 为 50.2%。排除这部分后，attrs 反而高约 1.33 个百分点。这里按各项目总数计算，未平均各月比例。两个样本的时间范围和路径规则有差异，不能据此判断测试质量。

若只问“改源码时有多少同时改测试”，分母还需排除仅测试。Click 为 116/200（58.00%），attrs 为 69/103（66.99%）。

## 测试侧统计口径

- `both_breakdown.csv` 每月按 SHA 合并全部测试文件。116 次同改中，105 次增删或修改测试函数，102 次增删断言，52 次变更 import、fixture 或辅助函数，0 次解析失败。各类可重叠。9 次未命中上述字段，记为 `unclassified`，不能推断测试文件没有变化。
- 严格按 B 的字段，只有断言增加且没有其他标记时才计入 `assertions_added_only`（0 次），仅有辅助变更时计入 `helpers_only`（2 次）。在测试函数中插入断言通常也会触发函数修改，因此“仅新增断言”不能用来衡量所有添加断言的行为。
- `monthly_deltas.csv` 包括仅测试和同改提交。按文件累加新增测试函数 362 个，断言新增 1034、删除 400、净增 634。断言沿用 B 对 assert 和 pytest.raises 的识别。失败文件跳过增量，成功文件仍保留。
