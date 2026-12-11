# Security, Augmented

A CCTV assistant for security guards. It watches camera feeds, sends only the moments that matter to a vision model, checks each alert against what the site knows, and puts a short card with a video clip in front of a guard. A person always decides. Nothing is dismissed automatically when it could be a fall or a fight.

School project, delivered on 11 December 2026. Everything below was tested on recorded public datasets, not on a live site.

## How it works

```
camera ─► 1. motion filter ─► 2. Gemini looks at a summary image ─► 3. agent checks with the site ─► 4. guard's screen
          (local, free)          (one call per 10 s window kept)       (roster, badges, procedures)      (card + clip)
```

1. **Motion filter (local, free).** The video is cut into 10-second windows. A filter on a 4×4 grid keeps only the windows where something moves or changes. It runs on an ordinary laptop CPU. A local rule raises a pre-alert at once when someone enters a forbidden area. Code: `src/security_augmented/`.
2. **Analysis by Gemini.** Each kept window becomes one summary image (three zoomed regions and the whole scene, each at three moments). Gemini (`gemini-3.6-flash`) answers with up to three findings: person down, fight, abandoned object, intrusion. Findings at the same place within 60 s become one incident. Code: `src/security_augmented/hybrid.py`; design: `experiments/cv_filter/ARCHITECTURE.md`.
3. **Agent that checks with the site.** The incidents go to an agent layer (`cctv-playground/`, by Joshua). Alerts of one event become one card. Falls, fights and objects are shown to the guard at once; a rule in code stops any model from dismissing them. Alerts in a closed zone are checked first by an agent (Claude Haiku, or Gemini): it reads the roster, the badge log and the procedures, can look at the video again, and explains its verdict.
4. **Guard's screen.** The guard screen (`cctv-playground/screen/`, by Joshua) is a local web page that replays a recorded agent run: inbox, alert panel with the clip, shift log, and site rules the manager can write, test and switch on. The guard acknowledges and closes each alert, and every action is logged. The terminal review, `cctv-playground/review.py`, still works (`[o]` opens the clip).

## Key results, with their limits

Measured on videos the system had never seen, with pass/fail criteria written before the run (full report: [`experiments/cv_filter/GENERAL_EVAL_RESULTS.md`](experiments/cv_filter/GENERAL_EVAL_RESULTS.md)):

| What | Result | Verdict |
|---|---|---|
| Person down (falls), 60 events | 58 flagged in time (97 %), median 6.5 s | **success** |
| Fight, 60 events | 43 flagged in time (72 %) | **failure**: often read as "person on the ground", or too brief for the three moments on the image |
| Cost on quiet cameras | 0.63 USD per camera-hour at 2027 prices, review included, against 1.56 USD for a human operator | **success** |
| False alerts on quiet cameras | 0.93 per hour (threshold 2) | undetermined: interval too wide |
| Abandoned object, intrusion | 1 case, demo only | **not evaluated** |
| Busy cameras (crowds) | one camera only | undetermined; filtering saves almost nothing there |
| Night, infrared, fire | — | not tested / not covered |

The agent layer, measured by Joshua ([`cctv-playground/README.md`](cctv-playground/README.md)): on a 7-camera development site it found 8 of 10 real events (the chain alone found 7), with a median time to alert of 11.5 s. On the never-seen evaluation, linking halved the number of cards without losing a fall. Its object check found 10 of 12 abandoned bags (ABODA) but filtered almost none.

**End-to-end rehearsal (5 December 2026, G509 bus station, demo zone):** one card, "Person in a closed zone", escalated at high priority with the right explanation. **About 20 s from the event to the guard's screen** (19.8 s and 20.4 s on two agent runs), within the team's 30 s target, for 0.017 USD in total. The 33 s clip opens on the screen. Details: `experiments/cv_filter/ARCHITECTURE.md` §13.4.

**Limits to say with these numbers:** public datasets only; the forbidden zone of the demo is fictitious; part of the ground truth was annotated by an AI (checked by a person on a sample: 9 of 10 right); Gemini may have seen these public datasets during training.

## Run the rehearsal

From the repository root, on `main` (tag `v1.1`):

```bash
# environments (once)
uv sync --all-extras                                                    # the perception chain, in .venv
uv venv cctv-playground/.venv && uv pip install --python cctv-playground/.venv/bin/python \
    -r cctv-playground/requirements.txt -r cctv-playground/requirements-agent.txt

# replay only the agent and the guard's screen on the recorded G509 run (no new video analysis; about 0.01 USD)
PROVIDER=gemini bash rehearsal/g509/replay_agent.sh         # or PROVIDER=auto: Claude if its key works, else Gemini

# the whole chain again: video analysis by Gemini (asks you to type "send"; at most 0.10 USD), agent, screen
bash rehearsal/g509/rehearse.sh
```

The G509 video is not in git (MEVA dataset, `data/meva/videos/`). Free checks: `.venv/bin/python -m pytest -q` (528 tests), `.venv/bin/python experiments/cv_filter/i1_check.py`, `cd cctv-playground && .venv/bin/python -m pytest -q tests` (776 tests).

## Open the guard screen

No key and no video needed: on a fresh clone it shows the sample runs in `cctv-playground/screen/sample/`. Needs Node 20 or later. Full walk-through, settings and tests: [cctv-playground/README.md](cctv-playground/README.md#the-guard-screen-5-dec-2026).

```bash
cd cctv-playground
.venv/bin/python -m pip install -r requirements-screen.txt      # once: fastapi, uvicorn, httpx
cd screen/web && npm install && npm run build && cd ../..         # once, and after a change to the front end
.venv/bin/python -m screen.server --no-model                     # opens on http://127.0.0.1:8787; --no-model switches off the two paid buttons
```

It is a local demo: it replays a recorded run, with no live alerts and no login, and has had no security review. Do not open its port to a network.

**API keys**, in the shell or in `cctv-playground/.env` (never committed):

| Key | Used by |
|---|---|
| `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) | the video analysis; the agent when it runs on Gemini |
| `ANTHROPIC_API_KEY` | the agent on Claude (its default and evaluated setting) |

Free key check: `cd cctv-playground && .venv/bin/python scripts/check_provider.py --provider gemini` (or `claude`).

## Station demo for the submission

The eight-camera station replay is bundled with the guard screen. Start the server above, then open `http://127.0.0.1:8787/?run=20261211-084027#/cameras`. On a fresh clone, the replay shows recorded alerts and camera placeholders. No API keys or footage are needed. See the [station demo guide](cctv-playground/README.md#station-demo-site-10-dec-2026) for the run sheet and instructions for running with footage.

Earlier experiment artifacts are available in the [pre-cleanup Git snapshot](https://github.com/jflorez-ethz/Agentic_AI_Event_Tracking/tree/7ef827d5446863f6343fe1bd634ce252bf5a910e/experiments).

## Versions (git tags)

| Tag | What it is |
|---|---|
| `v1-gel` | the perception chain **as evaluated** (general evaluation of 3 December) |
| `agent-v1` | Joshua's agent layer **as evaluated** (frozen 4 December) |
| `v1-integration-provider-3` | the version of the end-to-end rehearsal (5 December) |
| `v1-final` | the delivery as of 5 December, without the guard screen |
| `v1.1` | **this delivery** (`main`, shown on 11 December): `v1-final` + Joshua's guard screen |

**How the delivery differs from the evaluated versions:**
- **Guard screen (`v1.1`):** new, in `cctv-playground/screen/`. It reads recorded runs and calls no model in the guard views. The only change outside `screen/` is a fix to the token count of the rules assistant (`agentlab/rules_assistant.py`). The perception chain and the agent's decisions are as in `v1-final`.
- **Perception chain:** only the English translation of its texts and labels (commit `3dd4f12`). There is no change of logic, and the 528 tests and the filter check are unchanged.
- **Agent layer:** besides the option to choose the model (Claude or Gemini, `--provider`), it has three things added for the rehearsal: a spending cap per run, a clip on every card, and a fix to the free key check. It also has Joshua's site rules, which are off unless `--site-rules` is given; his test shows that replays without them give the same results as before. Its default (Claude) is the evaluated setting. The rehearsal ran the agent on Gemini, which was not evaluated.

## Where things are

| Path | What |
|---|---|
| `src/security_augmented/`, `tests/` | the perception chain and its tests |
| `experiments/cv_filter/` | design (`ARCHITECTURE.md`), project journal (`JOURNAL.md`), alert format (`ALERT_FORMAT.md`), evaluation scripts and results, handoff for validation (`JULIAN_HANDOFF.md`) |
| `data/eval/run/` | the general evaluation's recorded answers and call journals (text only) |
| `cctv-playground/` | the agent layer and the guard's screen ([README](cctv-playground/README.md)) |
| `rehearsal/g509/` | the rehearsal site, zone and scripts |

## Appendix

### A. Earlier prototype (November): the investigation CLI

Supply a local video to run an automatic investigation. The CLI scans it at a nominal 2 FPS, dispatches work through three LangGraph roles, and writes a cited timeline and report. Questions are optional and run locally. The included WalkSplit replay works offline.

#### Open the delivered demonstration

From the repository root with Python 3.12, FFmpeg and ffprobe on PATH. The existing environment uses `.venv/bin/python`. For a fresh environment, install the project with `python -m pip install -e '.[dev,graph]'`. Encoded Gemini clips require FFmpeg with libvpx-vp9. Install Pillow for the optional evaluation sheets with `python -m pip install Pillow`.

```bash
.venv/bin/python -m security_augmented.workflow data/raw/Meet_WalkSplit_pts.mp4 \
  --saved-analysis experiments/mvp_evaluation/delivery_replay/analysis.json \
  --question 'What happened between 10 and 15 seconds?' \
  --question 'Did the two people separate afterward?'
```

The first answer returns the 10–14.52 s movement and its source citations. The second records insufficient evidence for person continuity. Use `--interactive` to ask more questions. Saved mode reads a trusted local workflow artifact and checks the supplied video identity. The output is JSON on stdout. [Replay report](experiments/mvp_evaluation/delivery_replay/report.md)

#### Guard report

Each CLI run also writes `report.html` next to `report.md`. It is a plain-language page for a security guard:

- the review queue, with a question for the operator;
- confirmed security events, with before, during and after thumbnails embedded in the page;
- normal activity, one line each;
- limits.

It contains no technical identifiers and links to `report.md`. To regenerate it for saved runs without any model call (the source video must still be at its recorded path for the thumbnails):

```bash
.venv/bin/python -m security_augmented.guard_report experiments/<run>/run [experiments/<run2>/run ...]
```

#### Run a new investigation

A live run requires a Gemini API key privately configured as `GEMINI_API_KEY` or `GOOGLE_API_KEY`, authorization for the footage and observation text, and a fresh output directory. This command uses the budgets of the archived WalkSplit evaluation. Run it only after approval.

```bash
run_dir=$(mktemp -d experiments/mvp_live.XXXXXX)
GOOGLE_GENAI_HTTP_CLIENT=httpx \
GEMINI_VIDEO_MODEL=gemini-3.6-flash \
GEMINI_INVESTIGATION_MODEL=gemini-3.6-flash \
GEMINI_VERIFICATION_MODEL=gemini-3.6-flash \
GEMINI_REPORTING_MODEL=gemini-3.6-flash \
.venv/bin/python -m security_augmented.workflow data/raw/Meet_WalkSplit_pts.mp4 \
  --live --authorize-footage-transfer --authorize-observation-text-transfer \
  --max-initial-windows 3 --window-seconds 10 --frame-step-ms 500 \
  --max-candidates 4 --max-inspections 4 --max-agent-calls 14 \
  --max-verification-iterations 4 --output "$run_dir/run"
```

For this 24.96 s source the initial three requests carry 20, 20 and 10 discrete PNGs with timestamps. Verification can request up to four additional inspections of at most 10 s each, using sampled images or a silent encoded clip. Each inline media request is subject to the adapter's 19,000,000-byte size check. Gemini receives those visual inputs and the roles' derived text, including observation descriptions, IDs, citations, task context, instructions and schemas. The cap is **35 physical requests**: seven single-attempt media sends and up to 28 role attempts across 14 reasoning decisions. A role may retry once on a qualifying transport error. Actual use depends on the decisions and response lengths. All four components use HIGH thinking, with 20,480 maximum output tokens for Investigation and 8,192 for the others.

Keep `--frame-step-ms 500` for the initial 2 FPS scan. Verification chooses the step on each targeted **frame** inspection. Omitting `sampling_step_ms` selects 500 ms. It can ask for 250 ms once per movement or independent relational task, with a concrete visual question, a window of at most five seconds and up to 20 distinct source frames. The tool rejects windows that add no new source frames. Shared frames remain in an accepted sequence for context. The existing inspection, payload, iteration and physical request caps still apply. A finer sample changes the number of images in one request. The same evidence validators decide whether the returned observations support a finding.

Inspect the sampling choice, actual decode and result locally after a run:

```bash
jq '.analysis.trace[] | select(.action == "inspect" or .action == "inspection_rejected" or .action == "tool_result")' "$run_dir/run/analysis.json"
jq '.analysis.evidence[] | select(.phase == "targeted" and .modality == "frames") | {status, interval, frames: .inspection.frames}' "$run_dir/run/analysis.json"
```

`report.md` is the human-readable report. `analysis.json` holds observations, evidence from initial and targeted inspections, coverage, timeline, unresolved events, completion metadata, tool transitions and request diagnostics. Use the saved-analysis command above with the new output path. A completed CLI process can produce a partial investigation. For a longer video, check the reported initial-scan endpoint against its duration. The bounded initial scan covers at most the first 30 seconds under this command.

#### How evidence moves through the system

1. FFmpeg decodes source frames. Video Perception examines sampled images or a targeted interval and returns observations tied to those inputs.
2. Investigation receives a bounded set of observations. It can search additional stored evidence and allocate candidate slots to individual checks or open-ended relational tasks over compatible observations. Search and relational task creation are optional.
3. Verification can request a source inspection and reconsider its decision. A supported direct movement needs an ordered before/after pair. A spatial relation must independently pass its frame, time, geometry and uncertainty checks. The autonomous perception tool does not establish identity across occlusion.
4. Reporting selects a lead or emphasis. The deterministic renderer preserves citations, attributes model rationales and describes unresolved evidence. Local retrieval uses typed relations and source-time intervals. A supported relation can be retrieved even when its individual movement check failed.

`--movement-only` selects the existing baseline for live comparisons. The separate temporal-coverage A/B experiment has offline request captures. No live A/B result was available for deciding whether to change Investigation's planning context.

#### Reproduce the evaluation offline

```bash
.venv/bin/python -m pytest -q tests
.venv/bin/python -m pytest -q experiments
delivery_dir=$(mktemp -d)
.venv/bin/python experiments/mvp_evaluation/replay_delivery.py --output "$delivery_dir/replay"
.venv/bin/python experiments/mvp_evaluation/delivery_review.py --output "$delivery_dir/review"
```

The replay decodes the actual WalkSplit video, checks the archived source frames, passes archived normalized perception results through the production validation path, and supplies each recorded Gemini decision only when its role and regenerated context match. The two-video assessment checks the pixels behind the final citations and provides review sheets. The first live end-to-end run reached a partial investigation. Independent human adjudication and a live evaluation of the adaptive inspection choice remain outstanding. [Live-run audit and source frames](experiments/mvp_live.UAJd48/audit.md). [Evaluation results and limitations](docs/mvp-delivery.md) · [Two-video visual assessment](experiments/mvp_evaluation/delivery_review/README.md)

### B. Group project overview

Joshua's code and documentation are in `cctv-playground/` (`cctv-playground/README.md`). The project overview below is the README of his branch.

Repo for Agentic AI Event Tracking


Project division:

1. Input data collection, research on what's best/how to get it-Roy
2. Model creation-part of it-Chris
3. Model creation-part of it-Julian
4. Model creation-part of it-Joshua
5. Post-training-data results-Julian
6. Policy/case study examples, more story-Ziyi, Roy


KPIs:

1. time saved
2. response time decrease
3. cost reduction

Minimum features:
1. Conversion video to understanding (either feed directly into model or have pre-processing into text/vector embedding)
2. Interface or synthesis report of events
