"""Negative and positive tests for the check scripts.

Run: uv run --no-project --with fluent.syntax==0.19.0 python scripts/test_scripts.py
"""

import tempfile
from pathlib import Path

from check_fluent import check
from check_required_files import REQUIRED, problems


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_fluent(root: Path) -> None:
    for lang in ("uz", "ru", "en"):
        write(root / lang / "bot.ftl", "hello = Hi { $name }\n")
    assert check(root) == []
    write(root / "ru" / "bot.ftl", "hello = Hi { $user }\n")
    assert any("variables differ" in item for item in check(root))
    write(root / "ru" / "bot.ftl", "other = x\n")
    assert any("hello missing in ru" in item for item in check(root))
    write(root / "ru" / "bot.ftl", "hello = Hi { $name }\n= broken\n")
    assert any("syntax error" in item for item in check(root))


def test_required(root: Path) -> None:
    assert "missing AGENTS.md" in problems(root, root)
    for name in [*REQUIRED, "uv.lock", ".github/workflows/ci.yml"]:
        write(root / name, "ok\n")
    assert problems(root, root) == []
    write(root / ".env.example", "BOT_TOKEN=123456789:" + "A" * 35 + "\n")
    write(root / "README.md", "[gone](docs/none.md) [web](https://example.org)\n")
    found = problems(root, root)
    assert any("real secret" in item for item in found)
    assert [item for item in found if "broken link" in item] == [
        "broken link in README.md: docs/none.md"
    ]


if __name__ == "__main__":
    for test in (test_fluent, test_required):
        with tempfile.TemporaryDirectory() as tmp:
            test(Path(tmp).resolve())
        print(f"{test.__name__}: OK")
