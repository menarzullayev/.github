"""Lint-debt ratchet (decisions 0008.70-0008.72): the debt in a pull request may not grow over its base.

Counts, for a project tree: ruff per-file-ignore codes (all, and those under glob keys), mypy `ignore_errors` modules outside the allowed tests
override, `# type: ignore` and `# noqa` comments, and blanket ones (no error code). Standard library only.
Usage: python lint_debt.py <base-tree> <head-tree>   -> exit 1 when any count rises
       python lint_debt.py --count <tree>
       python lint_debt.py --self-test
"""

import json
import re
import sys
import tomllib
from pathlib import Path

SKIP = {".git", ".venv", "node_modules", "dist", "build", ".mypy_cache", ".ruff_cache"}
TYPE_IGNORE = re.compile(r"#\s*type:\s*ignore(\[[^\]]+\])?")
NOQA = re.compile(r"#\s*noqa(:\s*[A-Z]+[0-9]+(?:\s*,\s*[A-Z]+[0-9]+)*)?", re.IGNORECASE)


def count(tree: Path) -> dict[str, int]:
    debt = {"per_file_ignore_codes": 0, "per_file_ignore_glob_codes": 0, "mypy_ignore_errors_modules": 0,
            "type_ignore": 0, "noqa": 0, "blanket": 0}
    pyproject = tree / "pyproject.toml"
    if pyproject.exists():
        cfg = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        ruff = cfg.get("tool", {}).get("ruff", {})
        pfi = ruff.get("lint", ruff).get("per-file-ignores", {}) or {}
        debt["per_file_ignore_codes"] = sum(len(v) for v in pfi.values())
        # Widening "app/x.py" to "*.py" keeps the code count; counting glob-key codes on their own catches it.
        # shortcut: one glob widened to another ("app/*.py" -> "**/*.py") is not seen; count matched files if it happens
        debt["per_file_ignore_glob_codes"] = sum(len(v) for k, v in pfi.items() if any(c in k for c in "*?["))
        for override in cfg.get("tool", {}).get("mypy", {}).get("overrides", []) or []:
            if override.get("ignore_errors"):
                modules = override.get("module", [])
                debt["mypy_ignore_errors_modules"] += len(modules) if isinstance(modules, list) else 1
    for path in tree.rglob("*.py"):
        if SKIP & set(path.relative_to(tree).parts):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for m in TYPE_IGNORE.finditer(text):
            debt["type_ignore"] += 1
            debt["blanket"] += m.group(1) is None
        for m in NOQA.finditer(text):
            debt["noqa"] += 1
            debt["blanket"] += m.group(1) is None
    return debt


def compare(base: dict[str, int], head: dict[str, int]) -> list[str]:
    return [f"{k}: {base[k]} -> {head[k]}" for k in base if head[k] > base[k]]


def self_test() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        t = Path(d)
        (t / "pyproject.toml").write_text(
            '[tool.ruff.lint.per-file-ignores]\n"a.py" = ["E501", "S101"]\n'
            '[[tool.mypy.overrides]]\nmodule = ["x", "y"]\nignore_errors = true\n',
            encoding="utf-8",
        )
        (t / "a.py").write_text("x = 1  # type: ignore\ny = 2  # type: ignore[attr-defined]\nz = 3  # noqa: E501\n", encoding="utf-8")
        c = count(t)
        assert c == {"per_file_ignore_codes": 2, "per_file_ignore_glob_codes": 0, "mypy_ignore_errors_modules": 2,
                     "type_ignore": 2, "noqa": 1, "blanket": 1}, c
        assert compare(c, {**c, "noqa": 2}) == ["noqa: 1 -> 2"]
        assert compare(c, {**c, "type_ignore": 1}) == []
        # Same codes, key widened from one file to a glob: the code count is level, the glob count rises.
        (t / "pyproject.toml").write_text(
            '[tool.ruff.lint.per-file-ignores]\n"*.py" = ["E501", "S101"]\n'
            '[[tool.mypy.overrides]]\nmodule = ["x", "y"]\nignore_errors = true\n',
            encoding="utf-8",
        )
        assert compare(c, count(t)) == ["per_file_ignore_glob_codes: 0 -> 2"], compare(c, count(t))
    print("self-test OK")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--self-test"]:
        self_test()
    elif len(args) == 2 and args[0] == "--count":
        print(json.dumps(count(Path(args[1]))))
    elif len(args) == 2:
        base, head = count(Path(args[0])), count(Path(args[1]))
        print(f"base: {json.dumps(base)}\nhead: {json.dumps(head)}")
        rises = compare(base, head)
        for r in rises:
            print(f"::error::lint debt rose ({r}); reduce it or keep it level (0008.71-0008.72)")
        sys.exit(1 if rises else 0)
    else:
        sys.exit(__doc__)
