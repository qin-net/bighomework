"""B 模块：比较 Git 中两个版本的 Python 测试代码。"""
import ast
import json
import subprocess
from collections import Counter
from pathlib import Path


def _dump(node):
    return ast.dump(node, include_attributes=False)


class _Snapshot(ast.NodeVisitor):
    def __init__(self, source):
        self.scope = []
        self.tests = {}
        self.helpers = {}
        self.imports = []
        self.assertions = Counter()
        self.visit(ast.parse(source))

    def visit_ClassDef(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_Import(self, node):
        self.imports.append((tuple(self.scope), _dump(node)))

    visit_ImportFrom = visit_Import

    def visit_FunctionDef(self, node):
        # 不递归收集局部函数，类名用于区分不同类中的同名方法。
        name = ".".join([*self.scope, node.name])
        decorators = [d.func if isinstance(d, ast.Call) else d
                      for d in node.decorator_list]
        if any(ast.unparse(d) == "pytest.fixture" for d in decorators):
            self.helpers["fixture:" + name] = _dump(node)
        elif node.name.startswith("test"):
            self.tests[name] = tuple(map(_dump, node.body))
        else:
            self.helpers["def:" + name] = _dump(node)

        for statement in node.body:
            for child in ast.walk(statement):
                if isinstance(child, ast.Assert):
                    self.assertions[name, _dump(child)] += 1
                elif isinstance(child, (ast.With, ast.AsyncWith)):
                    for item in child.items:
                        expr = item.context_expr
                        if isinstance(expr, ast.Call) and ast.unparse(expr.func) in (
                            "pytest.raises", "pytest.warns"
                        ):
                            self.assertions[name, _dump(expr)] += 1
                elif isinstance(child, (ast.Import, ast.ImportFrom)):
                    self.imports.append((name, _dump(child)))

    visit_AsyncFunctionDef = visit_FunctionDef


def _empty(error=None):
    return dict(functions_added=[], functions_removed=[], functions_modified=[],
                asserts_added=0, asserts_removed=0, helpers_changed=[], parse_error=error)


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
    keys = old.helpers.keys() | new.helpers.keys()
    result["helpers_changed"] = sorted(k for k in keys if old.helpers.get(k) != new.helpers.get(k))
    if old.imports != new.imports:
        result["helpers_changed"].insert(0, "import")
    return result


def _read(repo, sha, path):
    raw = subprocess.check_output(
        ["git", "show", "--no-textconv", f"{sha}:{path}"],
        cwd=repo, stderr=subprocess.PIPE,
    )
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _rename_sources(repo, sha):
    """A 只保存新路径。按相同的 -M 规则读取状态、旧路径和新路径三元组。"""
    raw = subprocess.check_output(
        ["git", "diff-tree", "--root", "-r", "-M", "--diff-filter=R",
         "--no-commit-id", "--name-status", "-z", sha],
        cwd=repo, stderr=subprocess.PIPE,
    )
    fields = raw.decode("utf-8", errors="replace").split("\0")
    return dict(zip(fields[2::3], fields[1::3]))


def _record(repo, commit, file, renames):
    sha, path = commit["sha"], file["path"]
    parents, status = commit["parents"], file["status"][0]
    try:
        old_path = file.get("old_path")
        if status == "R" and not old_path and parents:
            if not renames:
                renames.update(_rename_sources(repo, sha))
            old_path = renames.get(path)
            if not old_path:
                raise FileNotFoundError(path)
        old_path = old_path or path
        old = "" if not parents or status == "A" else _read(repo, parents[0], old_path)
        new = "" if status == "D" else _read(repo, sha, path)
        result = diff_test_source(old, new)
    except (subprocess.CalledProcessError, UnicodeError, FileNotFoundError) as exc:
        result = _empty(type(exc).__name__)
    return {"sha": sha, "file": path, **result}


def analyze_test_changes(repo_path, commits_path, output_path):
    """每个改动的 Python 测试文件写一行。返回解析失败的记录。"""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    errors = []
    with open(commits_path, encoding="utf-8-sig") as src, output.open("w", encoding="utf-8") as dst:
        for line in src:
            if not line.strip():
                continue
            commit = json.loads(line)
            renames = {}
            for file in commit["files"]:
                if file["kind"] != "test" or not file["path"].endswith(".py"):
                    continue
                record = _record(repo_path, commit, file, renames)
                dst.write(json.dumps(record, ensure_ascii=False) + "\n")
                if record["parse_error"]:
                    errors.append(record)
    return errors


def run(repo: Path, commits: Path, changes: Path):
    """A 的命令行入口，输出位置由调用方指定。"""
    return analyze_test_changes(repo, commits, changes)
