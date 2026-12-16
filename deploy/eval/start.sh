#!/bin/sh
# The eval container's start (docs/eval-access.md): rules file, wait for a sign-in, answer the trust and Remote Control
# prompts once (no TTY here), then Remote Control with a debug log that deploy.sh logs exports, redacted.
set -eu
SRC=${EVAL_SRC:-/src}
WORK=${EVAL_WORK:-/work}
LOG=$HOME/logs/remote-control.log

# ---- Feature flags on ----
unset DISABLE_TELEMETRY DO_NOT_TRACK CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC

cp "$SRC/deploy/eval/CLAUDE.md" "$WORK/CLAUDE.md"
until [ -s "$HOME/.claude/.credentials.json" ]; do sleep "${EVAL_WAIT:-30}"; done
python - "$HOME/.claude.json" "$WORK" <<'PY'
import json
import os
import sys

path, work = sys.argv[1:3]
try:
    with open(path) as f:
        data = json.load(f)
except (OSError, ValueError):
    data = {}
project = data.setdefault("projects", {}).setdefault(work, {})
if project.get("hasTrustDialogAccepted") is not True or data.get("remoteDialogSeen") is not True:
    project["hasTrustDialogAccepted"] = True
    data["remoteDialogSeen"] = True
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)
os.chmod(path, 0o600)
PY
mkdir -p "$HOME/logs"

# ---- Remote Control, kept up without restarting the container ----
first=${EVAL_RETRY:-60}
wait=$first
tries=0
while :; do
  if [ -f "$LOG" ]; then mv -f "$LOG" "$LOG.1"; fi
  began=$(date +%s)
  rc=0
  claude remote-control --name vektor-desk-eval --debug-file "$LOG" || rc=$?
  tries=$((tries + 1))
  if [ "${EVAL_TRIES:-0}" -gt 0 ] && [ "$tries" -ge "${EVAL_TRIES:-0}" ]; then exit "$rc"; fi
  if [ $(($(date +%s) - began)) -ge 600 ]; then wait=$first; fi
  echo "eval: remote control stopped (exit $rc); next try in $((wait / 60)) min"
  sleep "$wait"
  wait=$((wait * 2))
  if [ "$wait" -gt 1800 ]; then wait=1800; fi
done
