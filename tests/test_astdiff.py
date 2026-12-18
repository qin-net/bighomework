"""在项目根目录运行 python -m unittest discover -s tests -p test_astdiff.py -v"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from analyze.astdiff import analyze_test_changes, diff_test_source


class TestDiff(unittest.TestCase):
    def check_pair(self, case, **changes):
        folder = Path(__file__).parent / "fixtures" / "astdiff"
        before, after = [(folder / f"{case}_{side}.py").read_text(encoding="utf-8")
                         for side in ("before", "after")]
        expected = dict(functions_added=[], functions_removed=[], functions_modified=[],
                        asserts_added=0, asserts_removed=0, helpers_changed=[], parse_error=None)
        expected.update(changes)
        self.assertEqual(diff_test_source(before, after), expected)

    def test_add(self):
        self.check_pair("add", functions_added=["test_y"], asserts_added=1)

    def test_remove(self):
        self.check_pair("remove", functions_removed=["test_y"], asserts_removed=1)

    def test_rename(self):
        self.check_pair("rename", functions_added=["test_y"], functions_removed=["test_x"], asserts_added=1, asserts_removed=1)

    def test_assertion(self):
        self.check_pair("assertion", functions_modified=["test_x"], asserts_added=1)

    def test_implementation(self):
        self.check_pair("implementation", functions_modified=["test_x"])

    def test_new_file(self):
        self.check_pair("new_file", functions_added=["test_x"], asserts_added=1, helpers_changed=["import"])

    def test_deleted_file(self):
        self.check_pair("deleted_file", functions_removed=["test_x"], asserts_removed=1)

    def test_imports(self):
        self.check_pair("imports", helpers_changed=["import"])

    def test_fixture(self):
        self.check_pair("fixture", helpers_changed=["fixture:client"])

    def test_syntax(self):
        self.check_pair("syntax", parse_error="SyntaxError")

    def test_empty(self):
        self.check_pair("empty")

    def test_method(self):
        self.check_pair("method", functions_modified=["Suite.test_x"], asserts_added=1)

    def test_format(self):
        self.check_pair("format")

    def test_async(self):
        self.check_pair("async", functions_added=["test_x"], asserts_added=1)

    def test_with_asserts(self):
        self.check_pair("with_asserts", functions_added=["test_x"], asserts_added=3)

    def test_helper(self):
        self.check_pair("helper", helpers_changed=["def:example"])

    def test_duplicates(self):
        self.check_pair("duplicates", functions_modified=["test_x"], asserts_added=1)

    def test_replace(self):
        self.check_pair("replace", functions_modified=["test_x"], asserts_added=1, asserts_removed=1)

    def test_scope(self):
        self.check_pair("scope", functions_removed=["Other.test_x"])


    def test_git_history(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)

            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=Test",
                    "-c", "user.email=test@example.invalid", *args], cwd=repo, text=True).strip()

            git("init", "-q")
            rows = []

            def save(path, status, **extra):
                git("add", "-A")
                git("commit", "-qm", status)
                rows.append(dict(sha=git("rev-parse", "HEAD"),
                                 parents=[rows[-1]["sha"]] if rows else [],
                                 files=[dict(kind="test", path=path.name, status=status, **extra)]))

            p = repo / "old.py"
            p.write_bytes(b"# caf\xe9\ndef test_x(): pass\n")
            save(p, "A")
            q = p.rename(repo / "new.py")
            save(q, "R", old_path=p.name)
            q.write_text("def test_x(): assert True\n", encoding="utf-8")
            save(q, "M")
            q.unlink()
            save(q, "D")
            rows[-1]["files"].extend([dict(kind="test", path="absent.py", status="M"),
                                      dict(kind="test", path="test.txt", status="A"),
                                      dict(kind="source", path="main.py", status="A")])
            src, dst = repo / "commits.jsonl", repo / "test_changes.jsonl"
            src.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            errors = analyze_test_changes(repo, src, dst)
            a, r, m, d, error = map(json.loads, dst.read_text(encoding="utf-8").splitlines())
            self.assertEqual(a["functions_added"], ["test_x"])
            self.assertIsNone(r["parse_error"])
            self.assertEqual(r["functions_modified"], [])
            self.assertEqual(m["asserts_added"], 1)
            self.assertEqual(d["asserts_removed"], 1)
            self.assertEqual(errors, [error])
            self.assertEqual(error["parse_error"], "CalledProcessError")


def test_a_pipeline_rename(repo, tmp_path):
    """从 A 的实际输出恢复带空格的旧路径，且不受工作区改动影响。"""
    from analyze.astdiff import run
    from analyze.gitdata import collect_commits

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    old = repo / "tests" / "old name.py"
    old.parent.mkdir()
    old.write_bytes(b"def test_ok():\n    assert True\n")
    git("add", "tests")
    git("commit", "-qm", "add test")
    new = old.rename(old.with_name("new name.py"))
    git("add", "-A")
    git("commit", "-qm", "rename test")
    new.write_bytes(b"invalid syntax!")
    commits = tmp_path / "commits.jsonl"
    changes = tmp_path / "output" / "changes.jsonl"
    collect_commits(repo, git("rev-parse", "HEAD"), 2, ("click/",), commits)
    assert run(repo, commits, changes) == []
    renamed, added = map(json.loads, changes.read_bytes().splitlines())
    assert renamed["file"] == "tests/new name.py"
    assert renamed["functions_added"] == renamed["functions_removed"] == []
    assert renamed["asserts_added"] == renamed["asserts_removed"] == 0
    assert added["functions_added"] == ["test_ok"]


def test_a_sample(merged_repo, tmp_path):
    from analyze.astdiff import run
    from analyze.gitdata import collect_commits

    commits = tmp_path / "commits.jsonl"
    changes = tmp_path / "test_changes.jsonl"
    collect_commits(merged_repo, "HEAD", 10, ("click/",), commits)
    assert run(merged_repo, commits, changes) == []
    assert json.loads(changes.read_bytes())["file"] == "conftest.py"
