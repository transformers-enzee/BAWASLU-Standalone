#!/usr/bin/env bash
set -euo pipefail
image="ghcr.io/transformers-enzee/bawaslu-standalone:dev1-$VERSION"
name=dev1-boot-smoke
cleanup() {
  docker logs --tail 150 "$name" 2>&1 || true
  docker inspect --format 'state={{.State.Status}} oom={{.State.OOMKilled}} exit={{.State.ExitCode}}' "$name" || true
  docker rm -f "$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker run -d --name "$name" --network none --memory 512m --cpus 0.5 \
  -e PORT=10000 -e DATABASE_URL=sqlite:///:memory: \
  -e BAWASLU_STARTUP_READ_ONLY=1 -e BAWASLU_GATE1_QA_BOOTSTRAP= \
  -e BAWASLU_AUTO_AI_SCREENING_ENABLED=false -e BAWASLU_AI_WORKER_ENABLED=false \
  -e BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED=false \
  -e BAWASLU_WATCHLIST_INITIAL_FETCH_ENABLED=false "$image"
start=$SECONDS
while (( SECONDS-start < 180 )); do
  if [[ "$(docker inspect --format '{{.State.Running}}' "$name")" != true ]]; then
    echo "Container exited before health check"; exit 1
  fi
  if docker exec "$name" python -c 'import json,sys,urllib.request; r=urllib.request.urlopen("http://127.0.0.1:10000/api/health",timeout=2); d=json.load(r); assert d.get("ok") is True and str(d.get("build_version"))==sys.argv[1] and d.get("commit")==sys.argv[2],d' "$VERSION" "$GITHUB_SHA" >/dev/null 2>&1; then
    echo "Real application health verified after $((SECONDS-start)) seconds"
    echo "Container startup smoke passed under 512 MiB / 0.5 CPU; no external network or database." >> "$GITHUB_STEP_SUMMARY"
    exit 0
  fi
  sleep 3
done
echo "Application did not become healthy within 180 seconds"; exit 1
