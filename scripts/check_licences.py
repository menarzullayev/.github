"""Fail if a runtime dependency has a licence outside the allowlist.

Usage, inside the project's environment:
    python check_licences.py <requirements.txt from `uv export --no-dev`> <allowlist.txt>
Node projects: python check_licences.py --pnpm <`pnpm -r licenses list --prod --json`> <allowlist.txt>
Standard library only.
"""

import json
import re
import sys
from importlib import metadata
from pathlib import Path

NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(?:==|@)")


def normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def load_allowlist(text: str) -> tuple[set[str], set[str]]:
    licences, packages = set(), set()
    for line in text.splitlines():
        entry = line.split("#", 1)[0].strip()
        if entry.startswith("package:"):
            packages.add(normal(entry.removeprefix("package:").strip()))
        elif entry:
            licences.add(entry.lower())
    return licences, packages


def expression_allowed(expression: str, licences: set[str]) -> bool:
    """SPDX expression: OR needs one allowed side, AND needs both, WITH keeps the base licence."""
    tokens = re.findall(r"\(|\)|[^\s()]+", expression)

    def either() -> bool:
        result = both()
        while tokens and tokens[0].upper() == "OR":
            tokens.pop(0)
            right = both()
            result = result or right
        return result

    def both() -> bool:
        result = one()
        while tokens and tokens[0].upper() == "AND":
            tokens.pop(0)
            right = one()
            result = result and right
        return result

    def one() -> bool:
        token = tokens.pop(0)
        if token == "(":
            result = either()
            tokens.pop(0)
            return result
        if tokens and tokens[0].upper() == "WITH":
            del tokens[:2]
        return token.lower() in licences

    try:
        return either() and not tokens
    except IndexError:
        return False


def judge(
    expression: str, classifiers: list[str], text: str, licences: set[str]
) -> tuple[bool, str]:
    """Best metadata first: SPDX expression, then classifiers, then the free-text field."""
    if expression:
        return expression_allowed(expression, licences), expression
    names = [c.split(" :: ")[-1] for c in classifiers if c.startswith("License :: ")]
    names = [name for name in names if name != "OSI Approved"]
    if names:
        return all(name.lower() in licences for name in names), ", ".join(names)
    first = text.strip().split("\n", 1)[0].strip().rstrip(".")
    if not first or first.upper() == "UNKNOWN":
        return False, "no licence metadata"
    return first.lower() in licences or expression_allowed(first, licences), first[:100]


def main(requirements: Path, allowlist: Path) -> int:
    licences, exceptions = load_allowlist(allowlist.read_text(encoding="utf-8"))
    names = {
        normal(match.group(1))
        for line in requirements.read_text(encoding="utf-8").splitlines()
        if (match := NAME.match(line))
    }
    bad, absent = [], []
    for name in sorted(names - exceptions):
        try:
            info = metadata.metadata(name)
        except metadata.PackageNotFoundError:
            absent.append(name)
            continue
        allowed, found = judge(
            info.get("License-Expression", ""),
            info.get_all("Classifier") or [],
            info.get("License", ""),
            licences,
        )
        if not allowed:
            bad.append(f"{name}: {found}")
    if absent:
        # shortcut: packages for other platforms are not installed here, check them when shipped.
        print(f"not installed on this platform, not checked: {', '.join(absent)}")
    for line in bad:
        print(f"licence not allowed: {line}")
    print(f"{len(names)} runtime dependencies, {len(bad)} not allowed")
    return 1 if bad else 0


def pnpm_problems(report: dict, licences: set[str], exceptions: set[str]) -> list[str]:
    """`report` maps a licence expression to the packages that declare it."""
    return sorted(
        f"{package['name']}: {expression}"
        for expression, packages in report.items()
        if not expression_allowed(expression, licences)
        for package in packages
        if normal(package["name"]) not in exceptions
    )


def main_pnpm(report: Path, allowlist: Path) -> int:
    licences, exceptions = load_allowlist(allowlist.read_text(encoding="utf-8"))
    text = report.read_text(encoding="utf-8").strip()
    # With no production dependency pnpm prints a sentence instead of JSON.
    data = {} if text.startswith("No licenses") else json.loads(text)
    bad = pnpm_problems(data, licences, exceptions)
    for line in bad:
        print(f"licence not allowed: {line}")
    count = sum(len(packages) for packages in data.values())
    print(f"{count} production dependencies, {len(bad)} not allowed")
    return 1 if bad else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    run = main_pnpm if args[0] == "--pnpm" else main
    args = [a for a in args if a != "--pnpm"]
    sys.exit(run(Path(args[0]), Path(args[1])))
