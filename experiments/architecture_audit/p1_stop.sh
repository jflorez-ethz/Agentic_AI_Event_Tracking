#!/usr/bin/env bash
# Stop a running P1 / P1b launcher and everything it started (xargs, every workflow run): the whole process group.
#     experiments/architecture_audit/p1_stop.sh [pidfile]      (default experiments/p1_runs/launcher.pid)
# SIGTERM to the group, then SIGKILL after 10 s if anything is left. The set folder is marked ABORTED (README.md),
# so p1_score.py / p1b_score.py never score it. No model call.
set -uo pipefail
cd "$(dirname "$0")/../.."
PIDFILE=${1:-experiments/p1_runs/launcher.pid}
[ -f "$PIDFILE" ] || { echo "No launcher pid file ($PIDFILE): nothing to stop."; exit 0; }
read -r PGID SET_DIR DRY < "$PIDFILE"
[[ "$PGID" =~ ^[0-9]+$ ]] && [ "$PGID" -gt 1 ] || { echo "ERROR: bad process group in $PIDFILE" >&2; exit 1; }
alive() { pgrep -g "$PGID" > /dev/null; }
if ! alive; then
  echo "Process group $PGID is not running; removing the stale pid file."
  rm -f "$PIDFILE"; exit 0
fi
echo "Stopping process group $PGID ($(pgrep -g "$PGID" | wc -l) processes), set $SET_DIR"
kill -TERM -- "-$PGID" 2>/dev/null
for _ in $(seq 20); do alive || break; sleep 0.5; done
if alive; then
  echo "Still running after 10 s: SIGKILL"
  kill -KILL -- "-$PGID" 2>/dev/null
  sleep 0.5
fi
if alive; then echo "ERROR: processes left in group $PGID:" >&2; pgrep -g "$PGID" -a >&2; exit 1; fi
rm -f "$PIDFILE"
if [ -z "${DRY:-}" ] && [ -d "$SET_DIR" ] && [ ! -e "$SET_DIR/README.md" ]; then
  cat > "$SET_DIR/README.md" <<EOF
# ABORTED — do not score

Stopped with experiments/architecture_audit/p1_stop.sh at $(date -Is) (process group $PGID, every process ended).
Runs in flight were killed and have no meta.json, or exit code 143. This set is incomplete and is never scored.
EOF
  echo "Marked $SET_DIR as ABORTED."
fi
echo "Stopped: no process left in group $PGID."
