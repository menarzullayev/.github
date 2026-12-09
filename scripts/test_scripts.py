"""Negative and positive tests for the check scripts.

Run: uv run --no-project --with fluent.syntax==0.19.0 python scripts/test_scripts.py
"""

import tempfile
from pathlib import Path

from check_docker import problems as docker_problems
from check_fluent import check
from check_licences import judge, load_allowlist, pnpm_problems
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


def test_licences(root: Path) -> None:
    allowlist = Path(__file__).parents[1] / "standards" / "licence-allowlist.txt"
    licences, packages = load_allowlist(allowlist.read_text(encoding="utf-8"))
    # 0008.31, 0008.33, 0008.34; qrcode has a wrong classifier.
    assert packages == {
        "sentry", "uzbek-text-tools", "levenshtein", "python-levenshtein", "lottie", "qrcode"
    }  # fmt: skip
    assert {"0bsd", "mit-0", "mit-cmu", "zlib", "cc0-1.0", "unlicense", "bsl-1.0", "cnri-python"} <= licences
    assert not any(name.startswith(("gpl", "agpl")) for name in licences)  # only per package
    assert "blueoak-1.0.0" in licences
    assert not any(name.startswith("fsl") for name in licences)
    assert load_allowlist("package:Some_Pkg  # why\n")[1] == {"some-pkg"}

    def ok(expression: str = "", classifiers: tuple[str, ...] = (), text: str = "") -> bool:
        return judge(expression, list(classifiers), text, licences)[0]

    assert ok("MIT")
    assert ok("Apache-2.0 OR GPL-3.0-only")
    assert ok("(MIT AND PSF-2.0) OR GPL-2.0-only")
    assert ok("Apache-2.0 WITH LLVM-exception")
    assert ok(classifiers=("License :: OSI Approved :: BSD License",))
    assert ok(text="MIT License\n\nCopyright")
    assert not ok("GPL-3.0-only")
    assert not ok("AGPL-3.0-or-later")
    assert not ok("MIT AND GPL-3.0-only")
    assert not ok("(MIT")
    assert not ok()
    assert not ok(text="UNKNOWN")
    assert not ok(classifiers=("License :: OSI Approved :: GNU General Public License v3 (GPLv3)",))
    assert not ok(classifiers=("License :: Other/Proprietary License",))


def test_pnpm(root: Path) -> None:
    report = {
        "MIT": [{"name": "a"}],
        "(MIT OR GPL-3.0)": [{"name": "b"}],
        "GPL-3.0": [{"name": "@scope/c"}],
        "Unknown": [{"name": "d"}],
    }
    assert pnpm_problems(report, {"mit"}, set()) == ["@scope/c: GPL-3.0", "d: Unknown"]
    assert pnpm_problems(report, {"mit"}, {"d"}) == ["@scope/c: GPL-3.0"]


def test_redis_input() -> None:
    # The Redis step must be opt-in and wait for the server before the tests run.
    path = Path(__file__).parent.parent / ".github/workflows/ci-python.yml"
    text = path.read_text(encoding="utf-8")
    assert "      redis:\n        description:" in text
    assert 'default: "6379"' in text
    step = text[text.index("- name: Redis for the tests"):text.index("- name: Tests\n")]
    assert "if: inputs.redis" in step and "seq 1 30" in step and "exit 1" in step


def test_docker(root: Path) -> None:
    health = {"Test": ["CMD", "true"]}
    assert docker_problems({"User": "app", "Healthcheck": health}) == []
    assert docker_problems({"User": "10001:10001", "Healthcheck": health}) == []
    for user in ("", "root", "0", "0:0", "root:app"):
        assert any("root" in x for x in docker_problems({"User": user, "Healthcheck": health}))
    for broken in (None, {"Test": ["NONE"]}, {}):
        found = docker_problems({"User": "app", "Healthcheck": broken})
        assert found == ["the image has no HEALTHCHECK"]


def test_db_matrix_input() -> None:
    # db-matrix (0008.43): opt-in, off by default; the plain test and Alembic steps must skip when it is on.
    root = Path(__file__).parent.parent
    text = (root / ".github/workflows/ci-python.yml").read_text(encoding="utf-8")
    assert "      db-matrix:\n        description: >-" in text
    assert "        type: boolean\n        default: false\n      docker-check:" in text
    for step in ("- name: Alembic round trip", "- name: Tests\n"):
        block = text[text.index(step):text.index("\n\n", text.index(step))]
        assert "&& !inputs.db-matrix" in block, step
    matrix = text[text.index("- name: Database matrix"):text.index("- name: Remove the matrix")]
    assert "inputs.db-matrix" in matrix and "$URL_VAR=$url" in matrix
    # Every leg runs; the job fails once at the end, naming the failed engines.
    assert 'failed+=("$name")' in matrix and 'failed[*]}"' in matrix and "set -e" in matrix
    for url in ("postgresql+asyncpg://", "mysql+asyncmy://", "sqlite+aiosqlite:///"):
        assert url in matrix, url
    servers = text[text.index("- name: Database servers for the matrix"):text.index("- name: Database matrix")]
    assert "postgres:18-alpine" in servers and "mysql:8.4" in servers and "seq 1 90" in servers
    assert "exit 1" not in servers and "return 1" in servers
    assert 'default: "v1.11"' in text
    # 0008.102: db-matrix-marker is off by default; on, only the server legs get -m db.
    marker = text[text.index("      db-matrix-marker:"):text.index("      docker-check:")]
    assert "default: false" in marker
    assert 'MARK_DB" = true' in matrix and '"$name" != sqlite' in matrix and "-m db" in matrix
    deptry = text[text.index("      deptry:"):text.index("      license-allowlist:")]
    assert "default: true" in deptry


def test_coverage_sources_split() -> None:
    # "apps packages" must give one --cov per source; a raw $COVERAGE_SOURCE leaked "packages" into
    # PYTEST_ADDOPTS as a test path, so pytest ran only that directory (tulporgo, 2026-12-09).
    import os
    import shutil
    import subprocess

    text = (Path(__file__).parent.parent / ".github" / "workflows" / "ci-python.yml").read_text(encoding="utf-8")
    assert "--cov=$COVERAGE_SOURCE" not in text
    lines = [line.strip() for line in text.splitlines() if "for src in $COVERAGE_SOURCE" in line]
    assert len(lines) == 2, lines
    script = lines[0].split("  #")[0] + '; printf "%s" "$covs"'
    bash = shutil.which("bash") or "bash"  # on Windows a bare "bash" starts WSL, not Git Bash
    out = subprocess.run([bash, "-c", script], env={**os.environ, "COVERAGE_SOURCE": "apps packages"},
                         capture_output=True, text=True, check=True).stdout
    assert out == " --cov=apps --cov=packages", out
    print("test_coverage_sources_split: OK")


def test_constraints_mirror() -> None:
    # Both copies of the version policy pin the same versions; the header lines may differ.
    root = Path(__file__).parent.parent
    mirror = Path("E:/telegram/docs/standards/python-constraints.txt")
    pins = [root / "standards/python-constraints.txt"]
    if mirror.exists():
        pins.append(mirror)
    bodies = [[x for x in p.read_text(encoding="utf-8").splitlines() if x and not x.startswith("#")] for p in pins]
    assert all(body == bodies[0] for body in bodies)
    assert "redis==5.3.1" in bodies[0] and "pillow==13.0.0" in bodies[0]
    assert not any(line.startswith("pymongo") for line in bodies[0])



def test_lint_ratchet() -> None:
    text = (Path(__file__).parent.parent / ".github/workflows/ci-python.yml").read_text(encoding="utf-8")
    assert "lint-ratchet:" in text and "lint_debt.py" in text and "TID,PGH ." in text
    import subprocess, sys as _s
    r = subprocess.run([_s.executable, str(Path(__file__).parent / "lint_debt.py"), "--self-test"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_logging_smoke() -> None:
    text = (Path(__file__).parent.parent / ".github/workflows/ci-python.yml").read_text(encoding="utf-8")
    step = text[text.index("- name: Logging smoke (0008.79)"):text.index("- name: Tests (legacy)")]
    assert "logging_smoke.py" in step and "inputs.logging-smoke" in step and "--require" in step
    assert "logging-smoke-required:" in text
    import subprocess, sys as _s
    r = subprocess.run([_s.executable, str(Path(__file__).parent / "logging_smoke.py"), "--self-test"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


if __name__ == "__main__":
    test_lint_ratchet()
    test_logging_smoke()
    test_redis_input()
    print("test_redis_input: OK")
    test_db_matrix_input()
    print("test_db_matrix_input: OK")
    test_coverage_sources_split()
    test_constraints_mirror()
    print("test_constraints_mirror: OK")
    for test in (test_fluent, test_required, test_licences, test_pnpm, test_docker):
        with tempfile.TemporaryDirectory() as tmp:
            test(Path(tmp).resolve())
        print(f"{test.__name__}: OK")
