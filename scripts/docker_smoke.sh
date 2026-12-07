#!/usr/bin/env bash
# Build the Dockerfile in the current directory, start it and wait for the health endpoint.
# SMOKE_ENV: KEY=VALUE lines for the container. SMOKE_PORT, SMOKE_PATH: the endpoint inside it.
set -euo pipefail

image="ci-smoke:$$"
name="ci-smoke-$$"
envfile="$(mktemp)"
printf '%s\n' "${SMOKE_ENV:-}" | sed '/^[[:space:]]*$/d' > "$envfile"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; docker rmi "$image" >/dev/null 2>&1 || true; rm -f "$envfile"' EXIT

docker build -t "$image" .
docker run -d --name "$name" --env-file "$envfile" -p "127.0.0.1::${SMOKE_PORT:-8080}" "$image" >/dev/null
address="$(docker port "$name" "${SMOKE_PORT:-8080}/tcp" | head -n1)"

for _ in $(seq 1 30); do
  if curl -fsS "http://$address${SMOKE_PATH:-/health}"; then
    echo
    echo "smoke OK: ${SMOKE_PATH:-/health}"
    exit 0
  fi
  sleep 2
done
echo "smoke FAILED: no healthy answer from ${SMOKE_PATH:-/health}" >&2
docker logs "$name" >&2
exit 1
