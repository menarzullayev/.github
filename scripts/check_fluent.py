"""Check Fluent (.ftl) locales: syntax, the same keys in uz/ru/en, the same variables per key.

Usage: python check_fluent.py <project-dir>. Needs fluent.syntax.
A locales directory is any directory with a `uz`, `ru` or `en` subdirectory holding .ftl files.
`uz` is the default and the first fallback, so every key must exist in all three.
"""

import sys
from pathlib import Path

from fluent.syntax import FluentParser, ast, visitor

LANGS = ("uz", "ru", "en")
SKIP = {".git", ".venv", "node_modules", "dist", "build"}


class Variables(visitor.Visitor):
    def __init__(self) -> None:
        self.names: set[str] = set()

    def visit_VariableReference(self, node: ast.VariableReference) -> None:
        self.names.add(node.id.name)


def load(folder: Path, errors: list[str]) -> dict[str, frozenset[str]]:
    """Message and attribute ids of one language, each with the variables it uses."""
    keys: dict[str, frozenset[str]] = {}
    for path in sorted(folder.rglob("*.ftl")):
        resource = FluentParser().parse(path.read_text(encoding="utf-8"))
        for entry in resource.body:
            if isinstance(entry, ast.Junk):
                line = entry.content.strip().splitlines()[0]
                errors.append(f"{path}: syntax error near {line!r}")
            if not isinstance(entry, ast.Message):
                continue
            parts = [(entry.id.name, entry.value)]
            parts += [(f"{entry.id.name}.{a.id.name}", a.value) for a in entry.attributes]
            for key, value in parts:
                if value is None:
                    continue
                if key in keys:
                    errors.append(f"{path}: duplicate key {key}")
                found = Variables()
                found.visit(value)
                keys[key] = frozenset(found.names)
    return keys


def locale_dirs(root: Path) -> list[Path]:
    found = set()
    for folder, dirs, files in root.walk():
        dirs[:] = [d for d in dirs if d not in SKIP]
        if folder.name in LANGS and any(f.endswith(".ftl") for f in files):
            found.add(folder.parent)
    return sorted(found)


def check(locales: Path) -> list[str]:
    errors: list[str] = []
    tables = {lang: load(locales / lang, errors) for lang in LANGS}
    every = sorted(set().union(*tables.values()))
    for key in every:
        missing = [lang for lang in LANGS if key not in tables[lang]]
        if missing:
            errors.append(f"{locales}: {key} missing in {', '.join(missing)}")
            continue
        if len({tables[lang][key] for lang in LANGS}) > 1:
            shown = "; ".join(f"{lang}={sorted(tables[lang][key])}" for lang in LANGS)
            errors.append(f"{locales}: {key} variables differ: {shown}")
    return errors


if __name__ == "__main__":
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    dirs = locale_dirs(root)
    problems = [item for folder in dirs for item in check(folder)]
    for item in problems:
        print(item)
    print(f"fluent: {len(dirs)} locales dir(s), {len(problems)} problem(s)")
    sys.exit(bool(problems))
