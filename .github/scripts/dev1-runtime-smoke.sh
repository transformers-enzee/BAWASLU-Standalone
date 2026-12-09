#!/usr/bin/env bash
set -euo pipefail
image="ghcr.io/transformers-enzee/bawaslu-standalone:dev1-$VERSION"
name=dev1-boot-smoke
cleanup() {
  docker logs --tail 100 "$name" 2>&1 || true
  docker inspect --format 'state={{.State.Status}} oom={{.State.OOMKilled}} exit={{.State.ExitCode}}' "$name" || true
  docker stats --no-stream "$name" 2>/dev/null || true
  docker rm -f "$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT

# Test both dialects. The PostgreSQL DSN is deliberately synthetic and points
# at an unavailable local port. No Supabase credentials or production network
# dependencies are used. Read-only boot must not require a database connection.
for dialect in sqlite postgres; do
  if [[ "$dialect" == sqlite ]]; then
    database='sqlite:///:memory:'
  else
    database='postgresql+psycopg://fixture:fixture@127.0.0.1:1/fixture'
  fi
  docker run -d --name "$name" --network bridge \
    -p 127.0.0.1::10000 --memory 512000000 --cpus 0.1 \
    -e PORT=10000 -e DATABASE_URL="$database" -e PGCONNECT_TIMEOUT=10 \
    -e PYTHONPROFILEIMPORTTIME=1 \
    -e BAWASLU_STARTUP_READ_ONLY=1 -e BAWASLU_GATE1_QA_BOOTSTRAP= \
    -e BAWASLU_AUTO_AI_SCREENING_ENABLED=false -e BAWASLU_AI_WORKER_ENABLED=false \
    -e BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED=false \
    -e BAWASLU_WATCHLIST_INITIAL_FETCH_ENABLED=false "$image"
  host_port=$(docker port "$name" 10000/tcp | head -1 | cut -d: -f2)
  [[ "$host_port" =~ ^[0-9]+$ ]]
  verify() {
    # Probe from the host, via Docker networking, not via container loopback.
    python -c 'import json,sys,urllib.request; opener=urllib.request.build_opener(urllib.request.ProxyHandler({})); r=opener.open("http://127.0.0.1:"+sys.argv[1]+"/api/health",timeout=5); d=json.load(r); assert r.status==200 and d.get("ok") is True and str(d.get("build_version"))==sys.argv[2] and d.get("commit")==sys.argv[3],d' "$host_port" "$VERSION" "$GITHUB_SHA"
  }
  start=$SECONDS
  ready=0
  while (( SECONDS-start < 180 )); do
    if [[ "$(docker inspect --format '{{.State.Running}}' "$name")" != true ]]; then
      echo "$dialect container exited before health check"; exit 1
    fi
    if verify >/dev/null 2>&1; then
      echo "$dialect external HTTP health verified after $((SECONDS-start)) seconds"
      ready=1
      break
    fi
    sleep 3
  done
  [[ "$ready" == 1 ]] || { echo "$dialect startup timeout"; exit 1; }
  # Check sustained real responses, not just one successful boot request.
  for i in 1 2 3; do
    sleep 10
    verify
    [[ "$(docker inspect --format '{{.State.Running}} {{.State.OOMKilled}}' "$name")" == 'true false' ]]
  done
  if docker logs "$name" 2>&1 | grep -q '^import time:'; then
    echo "Verbose import profiling unexpectedly active"; exit 1
  fi
  echo "$dialect: sustained external health passed at 0.1 CPU / 512 MB." >> "$GITHUB_STEP_SUMMARY"
  cleanup
done
trap - EXIT
