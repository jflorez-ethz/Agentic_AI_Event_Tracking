#!/usr/bin/env bash
# P1 live runs (experiments/architecture_audit/p1_rules.json + p1_rules_correction_1.json).
# PAID: sends footage (targeted inspections, floor probes) and observation text to Gemini. Run it yourself:
#     read -rs GEMINI_API_KEY && export GEMINI_API_KEY && experiments/architecture_audit/p1_run.sh
# 16 archived first looks x 2 arms (legacy, level_first) x 3 repeats = 96 runs, at most 3 at once.
# Writes experiments/p1_runs/<time>-<commit>/r<k>/<arm>/<Video>/{run/,meta.json,stdout.log,stderr.log}.
# Score afterwards (no model call): .venv/bin/python experiments/architecture_audit/p1_score.py <that folder>
# Dry run (no key, no call, nothing written): P1_DRY_RUN=1 experiments/architecture_audit/p1_run.sh
# Smoke test (PAID, ~$0.40, 2 runs): P1_VIDEOS=LeftBag P1_REPEATS=1 experiments/architecture_audit/p1_run.sh
set -euo pipefail
cd "$(dirname "$0")/../.."

die() { echo "ERROR: $*" >&2; exit 1; }
[ -n "${P1_DRY_RUN:-}${GEMINI_API_KEY:-}${GOOGLE_API_KEY:-}" ] || die "GEMINI_API_KEY or GOOGLE_API_KEY is missing (read -rs GEMINI_API_KEY; export GEMINI_API_KEY)"
# The whole tree must match HEAD (tracked and untracked files), except the uncommitted image study and
# the P1 output folders themselves. The commit is recorded in manifest.json and in every run's meta.json.
DIRTY=$(git status --porcelain --untracked-files=all | grep -vE '^.. "?experiments/(image_input_study|p1_runs)/' || true)
[ -z "$DIRTY" ] || die "the tree differs from HEAD $(git rev-parse --short HEAD); commit or remove:
$DIRTY"
REPEATS=$(.venv/bin/python -c "import json; print(json.load(open('experiments/architecture_audit/p1_rules.json'))['repeats'])")
# Smoke test only (not P1): P1_VIDEOS="LeftBag" P1_REPEATS=1 limits the set; its folder is named smoke-*.
VIDEOS=${P1_VIDEOS:-}
PREFIX=""
if [ -n "$VIDEOS" ] || [ -n "${P1_REPEATS:-}" ]; then PREFIX="smoke-"; REPEATS=${P1_REPEATS:-$REPEATS}; fi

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
  mapfile -t JOBS < <(printf '%s\n' "${JOBS[@]}" | awk -F'\t' -v keep=" $VIDEOS " 'index(keep, " " $1 " ")')
  [ "${#JOBS[@]}" -gt 0 ] || die "P1_VIDEOS=$VIDEOS matches none of the 16 archived runs"
fi

SET_DIR="experiments/p1_runs/${PREFIX}$(date +%Y%m%dT%H%M%S)-$(git rev-parse --short HEAD)"
if [ -n "${P1_DRY_RUN:-}" ]; then SET_DIR=$(mktemp -d); trap 'rm -rf "$SET_DIR"' EXIT; fi
mkdir -p "$SET_DIR"
cat > "$SET_DIR/manifest.json" <<EOF
{"commit": "$(git rev-parse HEAD)", "src_tree": "$(git rev-parse HEAD:src)", "started": "$(date -Is)",
 "rules": "experiments/architecture_audit/p1_rules.json", "correction": "experiments/architecture_audit/p1_rules_correction_1.json",
 "repeats": $REPEATS, "videos": "${VIDEOS:-all 16}", "smoke": $([ -n "$PREFIX" ] && echo true || echo false),
 "arms": {"baseline": "legacy", "treatment": "level_first"}}
EOF
export SET_DIR COMMIT="$(git rev-parse HEAD)"

run_one() {  # repeat arm name video archived_run
  local repeat=$1 arm=$2 name=$3 video=$4 archived=$5 routing
  [ "$arm" = baseline ] && routing=legacy || routing=level_first
  local dir="$SET_DIR/r$repeat/$arm/$name"
  if [ -n "${P1_DRY_RUN:-}" ]; then echo "r$repeat $arm($routing) $name <- $archived"; return; fi
  mkdir -p "$dir"
  local start end rc=0
  start=$(date +%s.%N)
  echo "[$(date +%T)] start r$repeat $arm $name"
  GOOGLE_GENAI_HTTP_CLIENT=httpx \
  GEMINI_VIDEO_MODEL=gemini-3.6-flash GEMINI_INVESTIGATION_MODEL=gemini-3.6-flash \
  GEMINI_VERIFICATION_MODEL=gemini-3.6-flash GEMINI_REPORTING_MODEL=gemini-3.6-flash \
  .venv/bin/python -m security_augmented.workflow "$video" \
    --live --authorize-footage-transfer --authorize-observation-text-transfer \
    --replay-initial-scan "$archived" --routing "$routing" \
    --window-seconds 10 --frame-step-ms 500 \
    --max-candidates 4 --max-inspections 4 --max-agent-calls 14 \
    --max-verification-iterations 4 --max-visible-observations 16 \
    --output "$dir/run" > "$dir/stdout.log" 2> "$dir/stderr.log" || rc=$?
  end=$(date +%s.%N)
  printf '{"repeat": %d, "arm": "%s", "routing": "%s", "video": "%s", "name": "%s", "archived_run": "%s", "exit_code": %d, "start_epoch": %s, "end_epoch": %s, "commit": "%s"}\n' \
    "$repeat" "$arm" "$routing" "$(basename "$video")" "$name" "$archived" "$rc" "$start" "$end" "$COMMIT" > "$dir/meta.json"
  echo "[$(date +%T)] end   r$repeat $arm $name (code $rc)"
}
export -f run_one

# Job order: per repeat, the 16 videos in listed order; arms alternate per video (treatment first on odd
# repeats, baseline first on even ones). At most 3 runs at once; a failed run does not stop the others.
for repeat in $(seq 1 "$REPEATS"); do
  for job in "${JOBS[@]}"; do
    IFS=$'\t' read -r name video archived <<< "$job"
    if [ $((repeat % 2)) -eq 1 ]; then arms="treatment baseline"; else arms="baseline treatment"; fi
    for arm in $arms; do printf '%s\t%s\t%s\t%s\t%s\n' "$repeat" "$arm" "$name" "$video" "$archived"; done
  done
done | xargs -P 3 -L 1 -d '\n' bash -c 'IFS=$'"'"'\t'"'"' read -r r a n v ar <<< "$0"; run_one "$r" "$a" "$n" "$v" "$ar"'

echo "Done: $SET_DIR"
echo "Score: .venv/bin/python experiments/architecture_audit/p1_score.py $SET_DIR"
