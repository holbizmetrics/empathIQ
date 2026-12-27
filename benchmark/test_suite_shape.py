"""Guards the test suite itself. A test file that exits while pytest loads it aborts the WHOLE run
("no tests ran"); that kept the pipeline red from 9 to 23 December 2026."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def exits_on_import(source: str) -> bool:
    """True if a top-level statement, outside functions, classes and the __main__ block, exits."""
    def exits(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return False
        if isinstance(node, ast.If) and "__name__" in ast.dump(node.test):
            return any(exits(n) for n in node.orelse)
        if isinstance(node, ast.Call):
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if name in ("exit", "_exit", "quit", "SystemExit"):
                return True
        if isinstance(node, ast.Raise) and getattr(node.exc, "id", "") == "SystemExit":
            return True
        return any(exits(n) for n in ast.iter_child_nodes(node))
    return exits(ast.parse(source))


def test_the_guard_catches_an_exit_on_import():
    assert exits_on_import("import sys\nsys.exit(0)")
    assert exits_on_import("import sys\nif True:\n    sys.exit(1)")
    assert exits_on_import("raise SystemExit")


def test_the_guard_allows_a_normal_script_ending():
    assert not exits_on_import("import sys\nif __name__ == '__main__':\n    sys.exit(0)")
    assert not exits_on_import("import sys\ndef main():\n    sys.exit(1)")


def test_no_test_file_exits_on_import():
    files = [f for d in ("benchmark", "forge") for f in (ROOT / d).rglob("test_*.py")]
    assert len(files) >= 10      # the search itself must find the suite
    assert [f.name for f in files if exits_on_import(f.read_text(encoding="utf-8"))] == []
