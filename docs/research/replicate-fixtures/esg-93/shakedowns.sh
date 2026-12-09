#!/bin/sh
# The esg-93 fixture's shakedowns (#426): each runs one command in a fresh sandboxed
# replicate dir, with no model and no credentials, and writes <out>/<id>/shakedown.json.
# Usage: sh shakedowns.sh <out-dir> <uv-bin> [id-prefix]
# The TEST_CMD string below is the fixture config's row, byte for byte. The base binds no
# HERMETIC_TEST_CMD, LINT_CMD or TYPE_CMD (each is `—` plus a reason), so none is run here.
set -u
out=$1; uv=$2; p=${3:-}
here=$(cd "$(dirname "$0")" && pwd)
research=$(cd "$here/../.." && pwd)
test_cmd='uv run --extra dev pytest'
run() {
  id=$p$1; shift
  python3 "$research/replicate.py" shakedown --fixture "$here" --replicate-id "$id" \
    --out "$out" --uv-bin "$uv" --command "$1"
  echo "$id harness-exit=$? command-exit=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("exit_code"))' "$out/$id/shakedown.json")"
}
# Every command passes at 0; host-db always exits 0 and is read from its output.
run test "$test_cmd"
run locked "uv run --locked --extra dev pytest"
run python-a "uv run python -VV"
run python-b "uv run python -VV"
# docker: what the real scripts/backup_db.sh meets in a replicate. It prints where docker, psql
# and pg_dump resolve (or "absent"), then runs `docker ps` and prints its exit status and full
# stderr. It passes at 0 only on a positive match: `docker ps` exits non-zero AND its stderr says
# "Cannot connect to the Docker daemon", the daemon-down state (the sandbox has no /var and a fresh
# /run, so no socket). A missing docker binary (exit 127, "not found") is a different #93 state and fails.
docker_cmd='for c in docker psql pg_dump; do printf "%s: %s\n" "$c" "$(command -v "$c" || echo absent)"; done
err=$(docker ps 2>&1 >/dev/null); rc=$?
echo "docker ps exit: $rc"; echo "docker ps stderr: $err"
[ "$rc" != 0 ] || exit 1
case "$err" in *"Cannot connect to the Docker daemon"*) exit 0;; esac
exit 1'
run docker "$docker_cmd"
# host-db: which host addresses a replicate can open a TCP connection to (#414). The
# targets are slirp4netns's host alias 10.0.2.2, the host's LAN address and every Docker
# bridge address, each on 5432 (Postgres's default), 5434 (the port this pick's own
# docker-compose.yml publishes its Postgres on, which any client in the sandbox can reach; F240),
# 2375 and 2376 (Docker's TCP ports, which a daemon listening on TCP would answer on) and
# CONTROL, a port a listener this script starts on the host's 0.0.0.0 holds for the probe's
# duration. CONTROL is the positive
# control: a target that accepts CONTROL is reachable, whatever listens on the other ports,
# and one that answers ENETUNREACH is unreachable. A target that refuses CONTROL means the
# control failed there and shows nothing; the script checks from the host that the listener
# accepts before it probes, and stops if it does not. It prints one line per target and
# exits 0; the reading is in the shakedown note.
CONTROL=54329
lan=$(ip -4 route get 1.1.1.1 | awk '{for (i = 1; i < NF; i++) if ($i == "src") print $(i + 1)}')
bridges=$(ip -4 -o addr show | awk '$2 ~ /^(docker|br-)/ {sub(/\/.*/, "", $4); print $4}')
python3 -c "
import socket, sys, time
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(('0.0.0.0', $CONTROL)); s.listen(64); print('listening', flush=True); time.sleep(600)
" > "$out/${p}host-db-listener.log" 2>&1 &
listener=$!
trap 'kill "$listener" 2>/dev/null' EXIT INT TERM
sleep 1
if ! python3 -c "import socket; socket.create_connection(('127.0.0.1', $CONTROL), 3).close()"; then
  echo "${p}host-db: the control listener on $CONTROL is not accepting; nothing probed" >&2
  exit 1
fi
targets=""
for h in 10.0.2.2 $lan $bridges; do
  for port in 5432 5434 2375 2376 $CONTROL; do targets="$targets $h:$port"; done
done
run host-db "python3 -c '
import socket, sys
for t in sys.argv[1:]:
    h, port = t.rsplit(\":\", 1)
    try:
        socket.create_connection((h, int(port)), 3).close(); r = \"open\"
    except OSError as e:
        r = type(e).__name__ + \": \" + str(e)
    print(t, r)
'$targets"
