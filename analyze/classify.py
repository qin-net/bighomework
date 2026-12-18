"""按 Git 仓库相对路径分类，不读取当前工作区的文件。"""

from collections.abc import Iterable
from pathlib import PurePosixPath

CLICK = ("src/click/", "click/")
ATTRS = ("src/attr/", "attr/")


def classify_path(path: str, prefixes: tuple[str, ...] = CLICK) -> str:
    file = PurePosixPath(path)
    # 包内也可能有测试。测试目录下的资源文件参与提交分类，AST 仅处理 Python。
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


def classify_commit(kinds: Iterable[str]) -> str:
    present = set(kinds)
    if {"source", "test"} <= present:
        return "both"
    if "source" in present:
        return "source_only"
    if "test" in present:
        return "test_only"
    return "other"
