#!/usr/bin/env bash
# P1 / P1b live runs. PAID: sends footage (targeted inspections, floor probes) and observation text to Gemini. Run it yourself.
#   P1  (p1_rules.json + corrections): baseline --routing legacy, treatment --routing level_first.
#       Full: experiments/architecture_audit/p1_run.sh (16 videos x 2 arms x 3 repeats = 96 runs)
#       Reduced (correction 2, cap $6.50): P1_VIDEOS="LeftBag LeftBox LeftBag_PickedUp LeftBag_AtChair Browse2" ...
#   P1b (p1b_rules.json, cap $3.00): P1_RULES=experiments/architecture_audit/p1b_rules.json ...
#       baseline --routing level_first, treatment --routing level_first --suspicion-semantics; 3 videos x 2 x 3 = 18 runs.
#   Any other P1_VIDEOS / P1_REPEATS is a smoke test (folder *smoke-*), never scored as the experiment.
# Key: read -rs GEMINI_API_KEY && export GEMINI_API_KEY
# Writes experiments/p1_runs/<prefix><time>-<commit>/r<k>/<arm>/<Video>/{run/,meta.json,stdout.log,stderr.log}.
# Dry run (no key, no call): P1_DRY_RUN=1 ... (P1_DRY_SLEEP=<s> makes each dry job sleep, to test p1_stop.sh).
# Stop everything: experiments/architecture_audit/p1_stop.sh. The launcher runs in its own process group, whose id is in
# experiments/p1_runs/launcher.pid; Ctrl-C on the launcher also stops the whole group. nohup does not protect the runs.
set -euo pipefail
cd "$(dirname "$0")/../.."

PIDFILE=experiments/p1_runs/launcher.pid
# Own session and process group, so that one signal reaches the launcher, xargs and every run (p1_stop.sh, Ctrl-C).
if [ -z "${P1_GROUP_LEADER:-}" ]; then
  if [ -f "$PIDFILE" ] && read -r old _ < "$PIDFILE" && pgrep -g "$old" > /dev/null; then
    echo "ERROR: another P1 launcher is running (process group $old); stop it with experiments/architecture_audit/p1_stop.sh" >&2
    exit 1
  fi
  export P1_GROUP_LEADER=1
  setsid "$0" "$@" &
  leader=$!
  trap 'kill -TERM -- "-$leader" 2>/dev/null || true' INT TERM HUP
  rc=0
  while kill -0 "$leader" 2>/dev/null; do wait "$leader" || rc=$?; done
  exit "$rc"
fi

die() { echo "ERROR: $*" >&2; exit 1; }
[ -n "${P1_DRY_RUN:-}${GEMINI_API_KEY:-}${GOOGLE_API_KEY:-}" ] || die "GEMINI_API_KEY or GOOGLE_API_KEY is missing (read -rs GEMINI_API_KEY; export GEMINI_API_KEY)"
# The whole tree must match HEAD (tracked and untracked files), except the uncommitted image study and
# the P1 output folders themselves. The commit is recorded in manifest.json and in every run's meta.json.
DIRTY=$(git status --porcelain --untracked-files=all | grep -vE '^.. "?experiments/(image_input_study|p1_runs)/' || true)
[ -z "$DIRTY" ] || die "the tree differs from HEAD $(git rev-parse --short HEAD); commit or remove:
$DIRTY"

RULES=${P1_RULES:-experiments/architecture_audit/p1_rules.json}
case "$RULES" in
  experiments/architecture_audit/p1_rules.json) EXPERIMENT=p1 ;;
  experiments/architecture_audit/p1b_rules.json) EXPERIMENT=p1b ;;
  *) die "P1_RULES must be experiments/architecture_audit/p1_rules.json or p1b_rules.json" ;;
esac
REPEATS=$(.venv/bin/python -c "import json; print(json.load(open('$RULES'))['repeats'])")
VIDEOS=${P1_VIDEOS:-}
if [ "$EXPERIMENT" = p1 ]; then
  # Exactly the 5 videos of p1_rules_correction_2.json with the frozen repeats is the reduced P1 (spending cap).
  KIND=full PREFIX="" CAP_USD=""
  CORRECTIONS='["experiments/architecture_audit/p1_rules_correction_1.json"]'
  BASELINE_ARGS="--routing legacy" TREATMENT_ARGS="--routing level_first"
  REDUCED=$(.venv/bin/python -c "import json; print(' '.join(sorted(json.load(open('experiments/architecture_audit/p1_rules_correction_2.json'))['videos'])))")
  if [ -n "$VIDEOS" ] || [ -n "${P1_REPEATS:-}" ]; then
    if [ -z "${P1_REPEATS:-}" ] && [ "$(tr ' ' '\n' <<< "$VIDEOS" | grep -v '^$' | sort | tr '\n' ' ' | sed 's/ $//')" = "$REDUCED" ]; then
      KIND=reduced PREFIX="reduced-" CAP_USD=6.50
      CORRECTIONS='["experiments/architecture_audit/p1_rules_correction_1.json", "experiments/architecture_audit/p1_rules_correction_2.json"]'
    else
      KIND=smoke PREFIX="smoke-" REPEATS=${P1_REPEATS:-$REPEATS}
    fi
  fi
else
  # P1b: videos, arms and cap from p1b_rules.json; any other limit is a smoke test.
  read -r FROZEN_VIDEOS CAP_USD BASELINE_ARGS TREATMENT_ARGS < <(.venv/bin/python - "$RULES" <<'EOF'
import json, sys
r = json.load(open(sys.argv[1]))
print(",".join(r["inputs"]["videos"]), r["spending_cap_usd"], ",".join(r["arms"]["baseline"]["cli"]),
      ",".join(r["arms"]["treatment"]["cli"]))
EOF
)
  FROZEN_VIDEOS=${FROZEN_VIDEOS//,/ } BASELINE_ARGS=${BASELINE_ARGS//,/ } TREATMENT_ARGS=${TREATMENT_ARGS//,/ }
  KIND=p1b PREFIX="p1b-" CORRECTIONS='[]'
  if [ -n "$VIDEOS" ] || [ -n "${P1_REPEATS:-}" ]; then
    KIND=smoke PREFIX="p1b-smoke-" REPEATS=${P1_REPEATS:-$REPEATS} VIDEOS=${VIDEOS:-$FROZEN_VIDEOS}
  else
    VIDEOS=$FROZEN_VIDEOS
  fi
fi

# The 16 archived runs, their source videos (SHA-256 checked against the archived analysis).
mapfile -t JOBS < <(.venv/bin/python - <<'EOF'
import json
from pathlib import Path
from security_augmented.video import ingest
for listing in ("experiments/kpi/runs.txt", "experiments/kpi/runs_heldout.txt"):
    for line in Path(listing).read_text().split():
        a = json.loads((Path(line) / "run/analysis.json").read_text())["analysis"]["video"]
        source = Path(a["source_path"])
        if ingest(source).sha256 != a["sha256"]:
            raise SystemExit(f"{source}: SHA-256 differs from the archived run {line}")
        print(f"{Path(line).name}\t{source}\t{line}/run")
EOF
)
[ "${#JOBS[@]}" -eq 16 ] || die "expected 16 archived runs, found ${#JOBS[@]}"
if [ -n "$VIDEOS" ]; then
  mapfile -t JOBS < <(for v in $VIDEOS; do printf '%s\n' "${JOBS[@]}" | awk -F'\t' -v v="$v" '$1 == v'; done)
  [ "${#JOBS[@]}" -eq "$(wc -w <<< "$VIDEOS")" ] || die "P1_VIDEOS=$VIDEOS: some videos are not among the 16 archived runs"
fi

PGID=$(ps -o pgid= $$ | tr -d ' ')
SET_DIR="experiments/p1_runs/${PREFIX}$(date +%Y%m%dT%H%M%S)-$(git rev-parse --short HEAD)"
if [ -n "${P1_DRY_RUN:-}" ]; then SET_DIR=$(mktemp -d); fi
mkdir -p "$SET_DIR" experiments/p1_runs
echo "$PGID $SET_DIR ${P1_DRY_RUN:+dry}" > "$PIDFILE"
cleanup() { rm -f "$PIDFILE"; if [ -n "${P1_DRY_RUN:-}" ]; then rm -rf "$SET_DIR"; fi; }
trap cleanup EXIT
trap 'exit 143' INT TERM HUP
cat > "$SET_DIR/manifest.json" <<EOF
{"commit": "$(git rev-parse HEAD)", "src_tree": "$(git rev-parse HEAD:src)", "started": "$(date -Is)",
 "experiment": "$EXPERIMENT", "rules": "$RULES", "corrections": $CORRECTIONS,
 "kind": "$KIND", "spending_cap_usd": ${CAP_USD:-null},
 "repeats": $REPEATS, "videos": "${VIDEOS:-all 16}", "smoke": $([ "$KIND" = smoke ] && echo true || echo false),
 "arms": {"baseline": "$BASELINE_ARGS", "treatment": "$TREATMENT_ARGS"}, "process_group": $PGID}
EOF
export SET_DIR CAP_USD BASELINE_ARGS TREATMENT_ARGS COMMIT="$(git rev-parse HEAD)"
echo "Set: $SET_DIR (experiment $EXPERIMENT, kind $KIND, ${#JOBS[@]} videos x 2 arms x $REPEATS repeats${CAP_USD:+, spending cap \$$CAP_USD}; process group $PGID)"

run_one() {  # repeat arm name video archived_run
  local repeat=$1 arm=$2 name=$3 video=$4 archived=$5 args
  [ "$arm" = baseline ] && args=$BASELINE_ARGS || args=$TREATMENT_ARGS
  local dir="$SET_DIR/r$repeat/$arm/$name"
  if [ -n "${P1_DRY_RUN:-}" ]; then
    echo "r$repeat $arm($args) $name <- $archived"
    if [ -n "${P1_DRY_SLEEP:-}" ]; then sleep "$P1_DRY_SLEEP"; fi
    return
  fi
  mkdir -p "$dir"
  local start end rc=0 spent
  if [ -n "$CAP_USD" ]; then  # spending cap: cost of the finished runs of this set so far
    spent=$(.venv/bin/python experiments/architecture_audit/p1_score.py --spent "$SET_DIR")
    if .venv/bin/python -c "import sys; sys.exit(0 if float('$spent') >= float('$CAP_USD') else 1)"; then
      printf '{"repeat": %d, "arm": "%s", "routing": "%s", "video": "%s", "name": "%s", "archived_run": "%s", "exit_code": 98, "skipped": "budget_cap", "spent_usd": %s, "commit": "%s"}\n' \
        "$repeat" "$arm" "$args" "$(basename "$video")" "$name" "$archived" "$spent" "$COMMIT" > "$dir/meta.json"
      echo "[$(date +%T)] SKIP  r$repeat $arm $name (spent \$$spent >= cap \$$CAP_USD)"; return
    fi
  fi
  start=$(date +%s.%N)
  echo "[$(date +%T)] start r$repeat $arm $name"
  # $args is a word list from the frozen rules: split on purpose.
  GOOGLE_GENAI_HTTP_CLIENT=httpx \
  GEMINI_VIDEO_MODEL=gemini-3.6-flash GEMINI_INVESTIGATION_MODEL=gemini-3.6-flash \
  GEMINI_VERIFICATION_MODEL=gemini-3.6-flash GEMINI_REPORTING_MODEL=gemini-3.6-flash \
  .venv/bin/python -m security_augmented.workflow "$video" \
    --live --authorize-footage-transfer --authorize-observation-text-transfer \
    --replay-initial-scan "$archived" $args \
    --window-seconds 10 --frame-step-ms 500 \
    --max-candidates 4 --max-inspections 4 --max-agent-calls 14 \
    --max-verification-iterations 4 --max-visible-observations 16 \
    --output "$dir/run" > "$dir/stdout.log" 2> "$dir/stderr.log" || rc=$?
  end=$(date +%s.%N)
  printf '{"repeat": %d, "arm": "%s", "routing": "%s", "video": "%s", "name": "%s", "archived_run": "%s", "exit_code": %d, "start_epoch": %s, "end_epoch": %s, "commit": "%s"}\n' \
    "$repeat" "$arm" "$args" "$(basename "$video")" "$name" "$archived" "$rc" "$start" "$end" "$COMMIT" > "$dir/meta.json"
  echo "[$(date +%T)] end   r$repeat $arm $name (code $rc)"
}
export -f run_one

# Job order: per repeat, the videos in listed order; arms alternate per video (treatment first on odd
# repeats, baseline first on even ones). At most 3 runs at once; a failed run does not stop the others.
for repeat in $(seq 1 "$REPEATS"); do
  for job in "${JOBS[@]}"; do
    IFS=$'\t' read -r name video archived <<< "$job"
    if [ $((repeat % 2)) -eq 1 ]; then arms="treatment baseline"; else arms="baseline treatment"; fi
    for arm in $arms; do printf '%s\t%s\t%s\t%s\t%s\n' "$repeat" "$arm" "$name" "$video" "$archived"; done
  done
done | xargs -P 3 -L 1 -d '\n' bash -c 'IFS=$'"'"'\t'"'"' read -r r a n v ar <<< "$0"; run_one "$r" "$a" "$n" "$v" "$ar"'

SCORER=p1_score.py
[ "$EXPERIMENT" = p1b ] && SCORER=p1b_score.py
echo "Done: $SET_DIR"
echo "Score: .venv/bin/python experiments/architecture_audit/$SCORER $SET_DIR"
