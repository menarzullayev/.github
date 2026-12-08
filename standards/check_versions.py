"""Compare a repo's uv.lock / pnpm-lock.yaml with the central version policy.

Usage: python check_versions.py <repo-dir> [<repo-dir> ...]
       python check_versions.py --self-test
Exit code 1 when a locked version differs from the policy, a required dev package (python-required-dev.txt)
is missing from a uv.lock, or the pyproject.toml beside it sets no pytest `timeout` or, when pytest-socket is
required, no `--allow-hosts` / `--disable-socket` in its pytest addopts (0008.84). Standard library only.
"""

import json
import re
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKIP = {".git", ".venv", "node_modules", "dist", "build"}


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def py_policy(text: str) -> dict[str, str]:
    pins = {}
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        if line:
            name, version = line.split("==")
            pins[norm(name)] = version
    return pins


def check_uv(text: str, pins: dict[str, str]) -> list[str]:
    bad = []
    for package in tomllib.loads(text).get("package", []):
        want = pins.get(norm(package["name"]))
        have = package.get("version")
        if want and have != want:
            bad.append(f"{package['name']} {have} (policy {want})")
    return bad


def required(text: str) -> list[str]:
    return [norm(x.split("#")[0].strip()) for x in text.splitlines() if x.split("#")[0].strip()]


def check_required(lock_text: str, pyproject_text: str | None, needed: list[str]) -> list[str]:
    have = {norm(p["name"]) for p in tomllib.loads(lock_text).get("package", [])}
    bad = [f"{name} missing (required dev package)" for name in needed if name not in have]
    if pyproject_text is not None:
        opts = tomllib.loads(pyproject_text).get("tool", {}).get("pytest", {}).get("ini_options", {})
        if "timeout" not in opts:
            bad.append("pyproject.toml: [tool.pytest.ini_options] timeout not set (0008.65)")
        addopts = opts.get("addopts", "")
        addopts = " ".join(addopts) if isinstance(addopts, list) else str(addopts)
        if "pytest-socket" in needed and not re.search(r"--(allow-hosts|disable-socket)\b", addopts):
            bad.append("pyproject.toml: pytest addopts lack --allow-hosts=127.0.0.1,::1 (0008.84)")
    return bad


def pnpm_direct(text: str) -> list[tuple[str, str]]:
    """Direct dependencies from the `importers:` section of a pnpm lockfile (v9)."""
    found, name, inside = [], None, False
    for line in text.splitlines():
        if line and not line.startswith(" "):
            inside = line.rstrip() == "importers:"
        elif inside:
            if key := re.match(r" {6}'?([^\s':]+)'?:\s*$", line):
                name = key[1]
            elif name and (value := re.match(r" {8}version: '?([^\s'(]+)", line)):
                found.append((name, value[1]))
                name = None
    return found


def check_pnpm(text: str, packages: dict[str, str]) -> list[str]:
    bad = []
    for name, have in sorted(set(pnpm_direct(text))):
        want = packages.get(name)
        if want is None or have.startswith(("link:", "workspace:")):
            continue
        if not (have.startswith(want) if want.endswith(".") else have == want):
            bad.append(f"{name} {have} (policy {want})")
    return bad


def find(root: Path, name: str) -> list[Path]:
    hits = []
    for folder, dirs, files in root.walk():
        dirs[:] = [d for d in dirs if d not in SKIP]
        if name in files:
            hits.append(folder / name)
    return hits


def main(roots: list[str]) -> int:
    pins = py_policy((HERE / "python-constraints.txt").read_text(encoding="utf-8"))
    needed = required((HERE / "python-required-dev.txt").read_text(encoding="utf-8"))
    node = json.loads((HERE / "node-versions.json").read_text(encoding="utf-8"))["packages"]
    failed = False
    for root in map(Path, roots):
        locks = [(p, check_uv, pins) for p in find(root, "uv.lock")]
        locks += [(p, check_pnpm, node) for p in find(root, "pnpm-lock.yaml")]
        if not locks:
            print(f"{root}: no uv.lock or pnpm-lock.yaml")
            failed = True
        for path, check, policy in locks:
            text = path.read_text(encoding="utf-8")
            bad = check(text, policy)
            if check is check_uv:
                pyproject = path.parent / "pyproject.toml"
                bad += check_required(text, pyproject.read_text(encoding="utf-8") if pyproject.exists() else None, needed)
            failed |= bool(bad)
            print(f"{path}: {'OK' if not bad else f'{len(bad)} mismatch(es)'}")
            for item in bad:
                print(f"  {item}")
    return int(failed)


def self_test() -> None:
    lock = '[[package]]\nname = "aiogram"\nversion = "3.0.0"\n'
    assert check_uv(lock, {"aiogram": "3.34.0"}) == ["aiogram 3.0.0 (policy 3.34.0)"]
    assert check_uv(lock, {"aiogram": "3.0.0"}) == []
    assert py_policy("fluent.runtime==0.4.0  # x") == {"fluent-runtime": "0.4.0"}
    pnpm = (
        "importers:\n\n  .:\n    dependencies:\n      '@types/node':\n        specifier: ^26\n"
        "        version: 26.6.11\n      zod:\n        specifier: ^3\n        version: 3.0.0(x@1)\n"
        "packages:\n      typescript:\n        version: 1.0.0\n"
    )
    assert check_pnpm(pnpm, {"@types/node": "26.", "zod": "4.6.7", "typescript": "6.0.3"}) == [
        "zod 3.0.0 (policy 4.6.7)"
    ]
    full = "".join(f'[[package]]\nname = "{n}"\nversion = "1"\n' for n in ["pytest", "pytest-asyncio"])
    assert check_required(full, "[tool.pytest.ini_options]\ntimeout = 60\n", ["pytest", "pytest-asyncio"]) == []
    assert check_required(full, "[tool.pytest.ini_options]\n", ["pytest-xdist"]) == [
        "pytest-xdist missing (required dev package)",
        "pyproject.toml: [tool.pytest.ini_options] timeout not set (0008.65)",
    ]
    sock = "".join(f'[[package]]\nname = "{n}"\nversion = "1"\n' for n in ["pytest", "pytest-socket"])
    assert check_required(sock, "[tool.pytest.ini_options]\ntimeout = 60\n", ["pytest-socket"]) == [
        "pyproject.toml: pytest addopts lack --allow-hosts=127.0.0.1,::1 (0008.84)"
    ]
    ok = '[tool.pytest.ini_options]\ntimeout = 60\naddopts = ["--allow-hosts=127.0.0.1,::1"]\n'
    assert check_required(sock, ok, ["pytest-socket"]) == []
    print("self-test OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif sys.argv[1:]:
        sys.exit(main(sys.argv[1:]))
    else:
        sys.exit(__doc__)
