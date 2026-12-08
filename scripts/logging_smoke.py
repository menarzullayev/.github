"""Logging smoke check (decision 0008.79): run the project's own logging setup and judge its real output.

The project declares its entry point in pyproject.toml:

    [tool.tg-standard]
    logging = "<pkg>.<module>:configure_logging"

The callable must work with no arguments and write to sys.stdout or sys.stderr. The check calls it with
LOG_FORMAT unset, binds update_id / user_id / chat_id, writes one structlog line and one stdlib line that
carry a fake secret and a fake bot token, and requires: every line valid JSON, the keys timestamp, level,
event and the bound ids on every line, and neither fake value anywhere in the output.

Usage: python logging_smoke.py <project-dir> [--require]   (run inside the project env: uv run --no-sync)
       python logging_smoke.py --self-test
Without the declaration it only warns, unless --require.
"""

import contextlib
import importlib
import io
import json
import logging
import os
import sys
import tempfile
import tomllib
from pathlib import Path

REQUIRED_KEYS = ("timestamp", "level", "event")
CONTEXT = {"update_id": 101, "user_id": 202, "chat_id": 303}
# Built at run time so no token-shaped literal sits in the source (secret scanners).
FAKE_BOT_TOKEN = "123456789" + ":" + "smoke" * 7
FAKE_SECRET = "smoke-not-a-real-" + "secret"


def entry_point(project: Path) -> str | None:
    pyproject = project / "pyproject.toml"
    if not pyproject.exists():
        return None
    cfg = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    value = cfg.get("tool", {}).get("tg-standard", {}).get("logging")
    return value if isinstance(value, str) else None


def check_output(text: str) -> list[str]:
    """Problems with the captured log output; empty means it passes."""
    problems = []
    for name, value in (("bot token", FAKE_BOT_TOKEN), ("secret", FAKE_SECRET)):
        if value in text:
            problems.append(f"the fake {name} appears unmasked in the log output (0008.77)")
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) < 2:
        problems.append(f"expected a structlog line and a stdlib line, got {len(lines)} line(s)")
    for number, line in enumerate(lines, 1):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            problems.append(f"line {number} is not JSON (0008.78): {line[:120]}")
            continue
        if not isinstance(record, dict):
            problems.append(f"line {number} is not a JSON object")
            continue
        missing = [k for k in (*REQUIRED_KEYS, *CONTEXT) if k not in record]
        if missing:
            problems.append(f"line {number} lacks {', '.join(missing)} (0008.76, 0008.79)")
        elif any(record[k] != v for k, v in CONTEXT.items()):
            problems.append(f"line {number} has wrong context values: {[record[k] for k in CONTEXT]}")
    return problems


def capture(entry: str, project: Path) -> str:
    """Call the entry point with stdout/stderr captured and emit the two probe lines."""
    import structlog  # the project's own dependency; imported here so --self-test runs without it

    for path in (project / "src", project):
        sys.path.insert(0, str(path))
    module_name, _, attr = entry.partition(":")
    configure = getattr(importlib.import_module(module_name), attr)
    os.environ.pop("LOG_FORMAT", None)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        configure()
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(**CONTEXT)
        structlog.get_logger("logging_smoke").info(
            f"smoke structlog {FAKE_BOT_TOKEN}", token=FAKE_SECRET, nested={"password": FAKE_SECRET}
        )
        logging.getLogger("logging_smoke.stdlib").warning(
            "smoke stdlib %s", FAKE_BOT_TOKEN, extra={"api_key": FAKE_SECRET}
        )
        for handler in logging.getLogger().handlers:
            handler.flush()
        structlog.contextvars.clear_contextvars()
    return out.getvalue()


def self_test() -> None:
    good = "\n".join(json.dumps({"timestamp": "t", "level": "info", "event": e, **CONTEXT}) for e in ("a", "b"))
    assert check_output(good) == [], check_output(good)
    assert any("not JSON" in p for p in check_output(good + "\nplain text line"))
    leaked = good.replace('"a"', json.dumps("bot " + FAKE_BOT_TOKEN))
    assert any("bot token" in p for p in check_output(leaked))
    no_ctx = "\n".join(json.dumps({"timestamp": "t", "level": "info", "event": e}) for e in ("a", "b"))
    assert any("lacks update_id" in p for p in check_output(no_ctx))
    assert any("got 1 line" in p for p in check_output(good.splitlines()[0]))
    with tempfile.TemporaryDirectory() as d:
        project = Path(d)
        (project / "pyproject.toml").write_text('[tool.tg-standard]\nlogging = "needs_args:setup"\n', encoding="utf-8")
        (project / "needs_args.py").write_text("def setup(level, path):\n    pass\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):  # keep ::error:: annotations out of the self-test log
            assert main([str(project)]) == 1
            (project / "pyproject.toml").write_text("[project]\nname = 'x'\n", encoding="utf-8")
            assert main([str(project)]) == 0
            assert main([str(project), "--require"]) == 1
    with contextlib.suppress(ImportError):  # end to end with the template when structlog is installed
        template = Path(__file__).resolve().parent.parent / "standards" / "logging"
        problems = check_output(capture("logging_setup:configure_logging", template))
        assert problems == [], problems
        print("self-test: template passes end to end")
    print("self-test OK")


def main(argv: list[str]) -> int:
    if argv == ["--self-test"]:
        self_test()
        return 0
    if not argv or argv[0].startswith("-"):
        sys.exit(__doc__)
    project, require = Path(argv[0]).resolve(), "--require" in argv[1:]
    entry = entry_point(project)
    if entry is None:
        level = "error" if require else "warning"
        print(f"::{level}::no [tool.tg-standard] logging entry point in pyproject.toml (0008.79)")
        return 1 if require else 0
    try:
        problems = check_output(capture(entry, project))
    except Exception as exc:  # the project's code: report it as a finding, not a crash of the check
        problems = [f"calling the entry point failed ({type(exc).__name__}: {exc}); it must run with no arguments"]
    for problem in problems:
        print(f"::error::logging smoke ({entry}): {problem}")
    if not problems:
        print(f"logging smoke OK: {entry}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
