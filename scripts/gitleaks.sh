#!/usr/bin/env bash
# Scan the new commits (BASE_SHA..HEAD), or the whole history when there is no base.
# Findings are redacted: workflow logs of public repositories are public.
set -euo pipefail

version=8.30.1
sha256=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
dir="${RUNNER_TEMP:-$(mktemp -d)}/gitleaks"
mkdir -p "$dir"
if [ ! -x "$dir/gitleaks" ]; then
  curl -fsSL -o "$dir/gitleaks.tar.gz" \
    "https://github.com/gitleaks/gitleaks/releases/download/v$version/gitleaks_${version}_linux_x64.tar.gz"
  echo "$sha256  $dir/gitleaks.tar.gz" | sha256sum -c -
  tar -xzf "$dir/gitleaks.tar.gz" -C "$dir" gitleaks
fi

range=()
if [ -n "${BASE_SHA:-}" ] && git cat-file -e "$BASE_SHA^{commit}" 2>/dev/null; then
  range=("--log-opts=$BASE_SHA..HEAD")
fi
"$dir/gitleaks" git --redact --no-banner "${range[@]}" .
