"""Tier-A repository files, no real secret in .env.example, no broken local markdown link.

Usage: python check_required_files.py <project-dir>. Standard library only.
Files may sit in the project directory or at the repository root.
"""

import re
import subprocess
import sys
from pathlib import Path

REQUIRED = [
    "README.md",
    "AGENTS.md",
    ".gitignore",
    ".editorconfig",
    ".env.example",
    "LICENSE",
    "SECURITY.md",
]
LOCKFILES = ["uv.lock", "pnpm-lock.yaml"]
# Shapes that are never a placeholder: Telegram bot token, private key, common API key prefixes.
SECRET = re.compile(
    r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b|PRIVATE KEY-----|AGE-SECRET-KEY-1[0-9A-Z]{20,}"
    r"|\b(?:ghp|gho|github_pat|sk|AIza|AKIA)[-_]?[A-Za-z0-9_-]{16,}"
)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)")


def repo_root(project: Path) -> Path:
    out = subprocess.run(
        ["git", "-C", str(project), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
    )
    return Path(out.stdout.strip()) if out.returncode == 0 else project


def markdown_files(project: Path) -> list[Path]:
    out = subprocess.run(
        ["git", "-C", str(project), "ls-files", "-z", "--", "*.md"],
        capture_output=True,
        text=True,
    )
    if out.returncode:
        return list(project.rglob("*.md"))
    return [project / name for name in out.stdout.split("\0") if name]


def problems(project: Path, root: Path) -> list[str]:
    def present(name: str) -> bool:
        return (project / name).is_file() or (root / name).is_file()

    found = [f"missing {name}" for name in REQUIRED if not present(name)]
    if not any(present(name) for name in LOCKFILES):
        found.append("missing lockfile (uv.lock or pnpm-lock.yaml)")
    if not any((root / ".github" / "workflows").glob("*.y*ml")):
        found.append("missing CI workflow in .github/workflows")

    example = project / ".env.example"
    if example.is_file():
        for number, line in enumerate(example.read_text(encoding="utf-8").splitlines(), 1):
            if SECRET.search(line):
                found.append(f".env.example line {number} looks like a real secret")

    for path in markdown_files(project):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"```.*?```|`[^`\n]*`", "", text, flags=re.DOTALL)
        for target in LINK.findall(text):
            if re.match(r"[a-z][a-z0-9+.-]*:|#|<", target, re.IGNORECASE):
                continue
            file = target.split("#")[0].split("?")[0]
            base = root if file.startswith("/") else path.parent
            if file and not (base / file.lstrip("/")).exists():
                found.append(f"broken link in {path.relative_to(project)}: {target}")
    return found


if __name__ == "__main__":
    project = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    issues = problems(project, repo_root(project))
    for issue in issues:
        print(issue)
    print("required files: OK" if not issues else f"required files: {len(issues)} problem(s)")
    sys.exit(bool(issues))
