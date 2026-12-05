#!/usr/bin/env bash
# Replay only the agent layer on an existing perception folder of the G509 rehearsal: no new Gemini
# analysis of the video (the chain's answers are already in incidents.json).
#
#     bash rehearsal/g509/replay_agent.sh [perception folder name]          # --provider auto (default)
#     PROVIDER=gemini bash rehearsal/g509/replay_agent.sh                    # force Gemini for the agent
#
# Run from the repository root, at tag v1-integration-provider-3 (or later on integration): it has the default clip on every card
# and the fix for
# "the client has been closed" in the Gemini key check. Check the key and models first, for free:
#     (cd cctv-playground && .venv/bin/python scripts/check_provider.py --provider gemini)
#
# Paid only for the agent: at most BUDGET USD (default 0.30) per run, then alerts go to a person.
# Start-up: free key and model checks (models are listed, nothing is sent) for each provider tried.
# Keys: ANTHROPIC_API_KEY and/or GEMINI_API_KEY.
set -euo pipefail
TAG=v1-integration-provider-3
RUN="${1:-g509-rehearsal-20261205-1257}"
PROVIDER="${PROVIDER:-auto}"
BUDGET="${BUDGET:-0.30}"
ROOT="$(git rev-parse --show-toplevel)"
if ! git -C "$ROOT" merge-base --is-ancestor "$TAG" HEAD 2>/dev/null; then
    echo "This checkout does not contain $TAG (default clip on every card, Gemini key check fix). Run: git checkout integration" >&2
    exit 1
fi
cd "$ROOT/cctv-playground"
SITE=../rehearsal/g509/index.json

.venv/bin/python scripts/check_perception_run.py "perception_runs/$RUN" --index "$SITE"
.venv/bin/python evaluate.py --index "$SITE" --detector perception --perception-run "perception_runs/$RUN" \
    --triage agent --site-profile ../rehearsal/g509/site_profile.yaml --provider "$PROVIDER" --budget-usd "$BUDGET"
.venv/bin/python review.py --run latest
