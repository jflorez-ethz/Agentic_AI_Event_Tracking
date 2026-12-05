#!/usr/bin/env bash
# End-to-end rehearsal on the integration branch: G509, first 5 minutes, demo zone (NOT validated).
#
#   (a) our perception chain on the G509 video with the demo zone  -> cctv-playground/perception_runs/$RUN/G509/
#       step 1 free (local chain, prints the guaranteed maximum), step 2 paid (Gemini, waits for 'send')
#   (b) check the folder against the agent layer's field list       (free)
#   (c) Joshua's replay with his triage agent                       (paid; --provider auto: Claude Haiku/Sonnet 5.5 if
#       ANTHROPIC_API_KEY works, else Gemini 3.6 Flash / 4 Hydrogen; agent budget $0.30 per run)
#   (d) the guard's screen                                          (free, interactive)
#
# Run from the repository root, at tag v1-integration-provider-2, in an interactive terminal:
#     bash rehearsal/g509/rehearse.sh                 # PROVIDER=gemini bash ... to force Gemini for the agent
# To replay only the agent on an existing perception folder (no new Gemini analysis): rehearsal/g509/replay_agent.sh
# Keys (never printed, never committed):
#     GEMINI_API_KEY (or GOOGLE_API_KEY)  for (a) step 2; else read from cctv-playground/.env
#     ANTHROPIC_API_KEY and/or GEMINI_API_KEY for (c): auto uses Claude if its key works, else Gemini;
#                                         read from cctv-playground/.env if that file exists (it overrides the shell)
# Environments: our chain uses .venv (uv sync --all-extras); the agent layer uses cctv-playground/.venv
#     (uv venv cctv-playground/.venv && uv pip install --python cctv-playground/.venv/bin/python \
#        -r cctv-playground/requirements.txt -r cctv-playground/requirements-agent.txt)
set -euo pipefail

RUN="${RUN:-g509-rehearsal-$(date +%Y%m%d-%H%M)}"
PROVIDER="${PROVIDER:-auto}"
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT/cctv-playground"

SITE=../rehearsal/g509/index.json
ZONES=../rehearsal/g509/zones
PROFILE=../rehearsal/g509/site_profile.yaml

# (a) step 1, free: the chain runs locally and prints the calls and the guaranteed maximum
../.venv/bin/python scripts/run_perception.py --run "$RUN" --site "$SITE" --zones "$ZONES" --perception .. \
    --frozen-tag v1-integration-provider-2 --ceiling 0.10
# (a) step 2, paid: Gemini once per kept 10-second piece; type 'send' when asked
../.venv/bin/python scripts/run_perception.py --run "$RUN" --site "$SITE" --zones "$ZONES" --perception .. \
    --frozen-tag v1-integration-provider-2 --ceiling 0.10 --send

# (b) free
.venv/bin/python scripts/check_perception_run.py "perception_runs/$RUN" --index "$SITE"

# (c) paid: the agent triages the zone alert before the guard sees it
.venv/bin/python evaluate.py --index "$SITE" --detector perception --perception-run "perception_runs/$RUN" \
    --triage agent --site-profile "$PROFILE" --provider "$PROVIDER"

# (d) free: the guard approves or dismisses what the agent escalated
.venv/bin/python review.py --run latest
