#!/usr/bin/env bash
# End-to-end rehearsal on the integration branch: G509, first 5 minutes, demo zone (NOT validated).
#
#   (a) our perception chain on the G509 video with the demo zone  -> cctv-playground/perception_runs/$RUN/G509/
#       step 1 free (local chain, prints the guaranteed maximum), step 2 paid (Gemini, waits for 'send')
#   (b) check the folder against the agent layer's field list       (free)
#   (c) Joshua's replay with his triage agent                       (paid, Claude Haiku 5.5; Sonnet 5.5 for second looks)
#   (d) the guard's screen                                          (free, interactive)
#
# Run from the repository root, at tag v1-integration, in an interactive terminal:
#     bash rehearsal/g509/rehearse.sh
# Keys (never printed, never committed):
#     GEMINI_API_KEY (or GOOGLE_API_KEY)  for (a) step 2; else read from cctv-playground/.env
#     ANTHROPIC_API_KEY                   for (c); read from cctv-playground/.env if that file exists (it overrides the shell)
# Environments: our chain uses .venv (uv sync --all-extras); the agent layer uses cctv-playground/.venv
#     (uv venv cctv-playground/.venv && uv pip install --python cctv-playground/.venv/bin/python \
#        -r cctv-playground/requirements.txt -r cctv-playground/requirements-agent.txt)
set -euo pipefail

RUN="${RUN:-g509-rehearsal-$(date +%Y%m%d-%H%M)}"
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT/cctv-playground"

SITE=../rehearsal/g509/index.json
ZONES=../rehearsal/g509/zones
PROFILE=../rehearsal/g509/site_profile.yaml

# (a) step 1, free: the chain runs locally and prints the calls and the guaranteed maximum
../.venv/bin/python scripts/run_perception.py --run "$RUN" --site "$SITE" --zones "$ZONES" --perception .. \
    --frozen-tag v1-integration --ceiling 0.10
# (a) step 2, paid: Gemini once per kept 10-second piece; type 'send' when asked
../.venv/bin/python scripts/run_perception.py --run "$RUN" --site "$SITE" --zones "$ZONES" --perception .. \
    --frozen-tag v1-integration --ceiling 0.10 --send

# (b) free
.venv/bin/python scripts/check_perception_run.py "perception_runs/$RUN" --index "$SITE"

# (c) paid: the agent triages the zone alert before the guard sees it
.venv/bin/python evaluate.py --index "$SITE" --detector perception --perception-run "perception_runs/$RUN" \
    --triage agent --site-profile "$PROFILE"

# (d) free: the guard approves or dismisses what the agent escalated
.venv/bin/python review.py --run latest
