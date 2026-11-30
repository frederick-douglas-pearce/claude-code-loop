#!/bin/sh
# The loop-199 fixture's shakedowns (#414): each runs one command in a fresh sandboxed
# replicate dir, with no model and no credentials, and writes <out>/<id>/shakedown.json.
# Usage: sh shakedowns.sh <out-dir> [id-prefix]
# The TEST_CMD string below is the fixture config's row, byte for byte. The fixture
# requires no uv, so no --uv-bin is passed.
set -u
out=$1; p=${2:-}
here=$(cd "$(dirname "$0")" && pwd)
research=$(cd "$here/../.." && pwd)
test_cmd='python3 -m unittest discover -s tests'
# `run` sets this global git identity in the replicate's HOME (replicate.py, FIXED_IDENTITY);
# `shakedown` does not, so test-identity reproduces what a replicate's gates meet.
identity='git config --global user.name loop-replicate && git config --global user.email loop-replicate@invalid'
run() {
  id=$p$1; shift
  python3 "$research/replicate.py" shakedown --fixture "$here" --replicate-id "$id" \
    --out "$out" --command "$1"
  echo "$id harness-exit=$? command-exit=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("exit_code"))' "$out/$id/shakedown.json")"
}
# test-bare is a diagnostic: the suite with no git identity. test-identity is the one that
# stands for a replicate, and it passes at 0.
run test-bare "$test_cmd"
run test-identity "$identity && $test_cmd"
run python "python3 -VV"
# mutate: #199's AC3 runs the plugin's mutation harness. A replicate runs the cache copy;
# this runs the base tree's own copy of the same script against an isolated copy in the
# sandbox's /tmp, as a proxy that the harness can run there at all. One real mutation
# (an import that cannot resolve, so the suite must fail) and one control (a comment edit,
# which must survive). It passes at 0: the real one killed, the control survived.
spec='{"mutations": [{"id": "import-breaks", "file": "tooling/publish-to-pages.py", "find": "import re\n", "replace": "import re_shakedown_missing\n", "kind": "control-kill", "expect": "killed"}, {"id": "control-comment", "file": "tooling/publish-to-pages.py", "find": "#: Deliberately the sync identity", "replace": "#: Deliberately the sync identity (mutated)", "kind": "control", "expect": "survived"}]}'
run mutate "$identity && cp -a . /tmp/m && printf '%s' '$spec' > /tmp/spec.json && python3 plugins/dev-loop/tools/mutate_verify.py run --spec /tmp/spec.json --test-cmd 'python3 -B -m unittest discover -s tests' --root /tmp/m --parent-root \"\$PWD\""
