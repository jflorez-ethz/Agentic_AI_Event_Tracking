# Security, Augmented

Security, Augmented is a CCTV review prototype for control-room teams. It finds possible incidents in recorded camera footage, checks alerts against site records, and gives a guard a card with a reason and an evidence clip. The guard decides how to respond, and the system records that decision.

The [bundled station replay](cctv-playground/screen/sample/20261211-084027/) recreates five minutes across eight cameras using recorded alerts. You can try it without model credentials or source footage.

## Run the station replay

Use Python 3.12, Node.js 22.12 or later, npm, and a Unix-style shell. Installing dependencies requires network access. The replay itself runs locally.

From the repository root:

```bash
cd cctv-playground
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-agent.txt -r requirements-screen.txt
cd screen/web
npm ci
npm run build
cd ../..
.venv/bin/python -m screen.server --no-model
```

Leave the server running. Open [Station (demo site)](http://127.0.0.1:8787/?run=20261211-084027&t=15:18:25&bar=open#/cameras) in your browser. If the server prints a different port, use that port in the link. Enter a name and select **Start the shift**. The top bar should show **Station (demo site)** and run **20261211-084027**. The Cameras view should show eight tiles.

### Smoke test · acknowledge a fall alert

1. If the replay is paused, select **Play**. Use **4×** in the replay controls to reach the alert faster. At **15:19:21** on the replay clock, the red banner announces **Person on the floor**, camera **ST-12**.
2. Select **Open the newest** to open **A-008**. You can also find it in **Inbox**. Select **Acknowledge** on the alert.
3. Open **Shift log**. It should show that you acknowledged **A-008**, with your name and the replay time.

The bundled station sample contains alert records and their timeline. The camera tiles and clip area show placeholders for footage. The replay runs with `--no-model`; producing a new run requires footage and model credentials.

### Use the guard screen

| View | What to do |
| --- | --- |
| **Cameras** | Use **Play**, **Pause**, and **Next alert** in the bottom bar to move through the recorded shift. Select a camera's alert to open its card. |
| **Inbox** | Open a card to see what was flagged, why, and its clip when available. Select **Acknowledge** to record that you saw it. When you've decided how to respond, select **Close with a reason** and record the outcome. |
| **Shift log** | Review who acknowledged or closed an alert, when they did it, and what rule changes were made during the shift. |
| **Site rules** | Create a rule for a specific area and schedule, test it on recorded alerts, and review what it would explain before switching it on. Rules are saved separately for each replay. |

For a worked example that switches on an underpass rule and observes the next alert, follow the [station run sheet](cctv-playground/README.md#run-sheet).

### Footage and datasets

The station demo uses footage from MEVA, CAUCAFall, and ABODA. The [dataset credits and source links](cctv-playground/README.md#the-real-videos-and-the-keys) identify where the footage comes from. Access and reuse are subject to each dataset's terms and attribution requirements.

[Contact us through GitHub Issues](https://github.com/jflorez-ethz/Agentic_AI_Event_Tracking/issues) for help locating the datasets or reproducing the demo. If you already have the footage, the [station demo guide](cctv-playground/README.md#station-demo-site-10-dec-2026) explains how to build the station index and load a run with video.

## Architecture

```mermaid
flowchart LR
    footage["Recorded camera footage"] --> perception["Perception<br/>Local motion filter → summary image → Gemini"]
    perception -->|"Incident files and object hints"| route["Agent layer<br/>Group and route alerts in code"]
    records["Shift rosters, badge logs,<br/>site procedures and footage"] --> agent["Triage agent<br/>Choose tools and explain the verdict"]
    route -->|"Context check where needed"| agent
    agent --> evidence["Apply evidence and priority rules"]
    evidence --> run["Recorded run<br/>Alert cards, reasons and clip references"]
    route -->|"Falls and fights shown first"| run
    run --> display["Guard screen<br/>Replay alerts and show evidence"]
    display --> decision["Guard decides how to respond"]
    decision --> log["Shift log"]
```

**Perception.** A local filter scores motion and persistent changes in ten-second windows. The pipeline builds one image for a selected window, with the whole scene and up to three close-ups sampled at three moments. Gemini evaluates the image. The runner writes incidents and camera status to files that the agent layer reads. [Perception runner](cctv-playground/scripts/run_perception.py) · [Local chain](src/security_augmented/chain.py) · [Image assembly](src/security_augmented/planche.py) · [Gemini integration](src/security_augmented/hybrid.py)

**Agent layer.** Code links detections from the same incident and routes each alert by type. For a closed-zone alert, the agent can choose tools to check site records or request another look at video. A model dismissal requires evidence from the roster, badge log, or video. Falls and fights go to the guard immediately at high priority. The agent can add context afterward, and code keeps the alert visible. [File reader](cctv-playground/cctv_playground/perception.py) · [Routing rules](cctv-playground/cctv_playground/routes.py) · [Agent and tools](cctv-playground/agentlab/triage_agent.py)

**Guard screen.** The server loads the run logs and clip references. The browser replays alerts at their recorded times and displays their reasons and clips when available. The guard acknowledges an alert, decides whether to respond, and records a reason when closing it. Guard actions go into a session log. [Run reader](cctv-playground/screen/server/runfiles.py) · [Guard UI](cctv-playground/screen/web/src/App.tsx) · [Session log](cctv-playground/screen/server/session.py)

### Follow one alert · staff entrance

In the station replay, **ST-04** detects people in a staff-only area. The triage agent checks the badge log and roster. The roster lists a staff break in that area from 15:00 to 15:30, so **A-002** appears as **Explained by records**. The guard can still review it. This is the context-checking route. **A-008**, the fall alert in the smoke test, demonstrates the route for urgent events. [Station roster](cctv-playground/context/station/roster.csv) · [Recorded alert and agent reasoning](cctv-playground/screen/sample/20261211-084027/run/run_log.jsonl)

## Test the offline paths

Use the same dependencies as the quickstart. Run these commands from the repository root:

| Check | Command | Expected result |
| --- | --- | --- |
| Guard screen server and replay state | `(cd cctv-playground && .venv/bin/python -m pytest -q screen/tests)` | Tests pass, including switching between runs and changing rules independently. |
| Browser UI logic | `(cd cctv-playground/screen/web && npm test)` | Tests pass for replay controls, alert states, and the UI. |
| Alert contract and vision adapter | After `uv sync --extra dev`, run `uv run --extra dev python -m pytest -q tests/test_alert_contract.py tests/test_triage_gemini.py` | Tests pass with test doubles. No model calls or source footage are needed. |

For an end-to-end browser check, pair the smoke test above with the [Playwright test guide](cctv-playground/README.md#paid-features-tests-and-limits). The local perception filter also has a [reference check](experiments/cv_filter/i1_check.py) that requires the cached MEVA frames. The [station demo guide](cctv-playground/README.md#station-demo-site-10-dec-2026) lists the full recording and reproduction steps, including which steps call paid models.

## What we measured

| Check | Result | Conditions and limitations |
| --- | --- | --- |
| Person-down detection | **58 of 60** flagged within 60 s; median 6.5 s | Frozen perception evaluation on held-out recordings. Timing ends at the incident registry. |
| Fight detection | **43 of 60** flagged within 30 s | Missed the evaluation target. Brief fights and confusion with person-down events were common failure modes. |
| Quiet-camera cost | **USD 0.63 per camera-hour** versus a **USD 1.56** human baseline | Projection using 2027 model prices and assumed review time. Quiet footage covered 2.15 camera-hours, and the false-alert rate was uncertain. |
| Station replay | **15.2 s** median time to alert; **5 of 6** labelled events kept | One eight-camera, five-minute scenario. Perception sent **142 of 240** windows to Gemini. The run included a false fight alert and a missed bag set-down. |

[General evaluation report](experiments/cv_filter/GENERAL_EVAL_RESULTS.md) · [Evaluation counts and timing](experiments/cv_filter/general_eval_results.json) · [Station results and caveats](cctv-playground/README.md#results-as-measured-11-dec-2026)

The experiments used recorded datasets and configured demo zones. The guard screen is a localhost replay with no login. A live deployment, live staffing impact, and performance across sites still require validation.

## Further reading

- [Station run sheet, footage setup, and agent configuration](cctv-playground/README.md#station-demo-site-10-dec-2026)
- [Perception design, evaluation protocol, and frozen versions](experiments/cv_filter/ARCHITECTURE.md)
- [Earlier prototype and experiment artifacts at the pre-cleanup snapshot](https://github.com/jflorez-ethz/Agentic_AI_Event_Tracking/tree/7ef827d5446863f6343fe1bd634ce252bf5a910e)
