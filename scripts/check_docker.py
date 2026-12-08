"""Build the Dockerfile in the current directory; the image needs a non-root USER and a HEALTHCHECK.

Usage: python check_docker.py. Reads the built image, so USER and HEALTHCHECK inherited from an
earlier stage count. Standard library only.
"""

import json
import os
import subprocess
import sys


def problems(config: dict) -> list[str]:
    found = []
    user = (config.get("User") or "").split(":")[0]
    if user in ("", "root", "0"):
        found.append("the image runs as root: add a non-root USER")
    test = (config.get("Healthcheck") or {}).get("Test") or ["NONE"]
    if test[0] == "NONE":
        found.append("the image has no HEALTHCHECK")
    return found


def main() -> int:
    image = f"ci-docker-check:{os.getpid()}"
    subprocess.run(["docker", "build", "-t", image, "."], check=True)
    try:
        out = subprocess.run(
            ["docker", "image", "inspect", "--format", "{{json .Config}}", image],
            check=True,
            capture_output=True,
            text=True,
        )
    finally:
        subprocess.run(["docker", "rmi", image], check=False, capture_output=True)
    found = problems(json.loads(out.stdout))
    for line in found:
        print(line)
    if not found:
        print("docker check OK: non-root USER and HEALTHCHECK")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
