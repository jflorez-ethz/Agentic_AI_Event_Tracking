# Security, Augmented

Security, Augmented is a CCTV review prototype for control-room teams. It finds possible incidents in recorded camera footage, checks alerts against site records, and gives a guard a card with a reason and an evidence clip. The guard decides how to respond, and the system records that decision.

The [bundled station replay](cctv-playground/screen/sample/20261211-084027/) recreates five minutes across eight cameras using recorded alerts. You can try it without model credentials or source footage.

**[Try the Station replay](#run-the-station-replay)** · [Run on your footage](#run-the-end-to-end-check) · [Architecture](#architecture) · [Tests](#test-the-offline-paths) · [Results](#what-we-measured) · [Technical guide](cctv-playground/README.md)

## Run the station replay

Use Python 3.12, Node.js 22.12 or later, npm, and a Unix-style shell. Installing dependencies requires network access. The replay itself runs locally.

If you haven't cloned the project, run `git clone https://github.com/jflorez-ethz/Agentic_AI_Event_Tracking.git` and open the `Agentic_AI_Event_Tracking` folder. Then run:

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

<details>
<summary>Troubleshoot the replay</summary>

- **The wrong site opens.** Use the station link in the quickstart and check for run **20261211-084027** in the header. If that run is missing, use a checkout that includes the station demo.
- **The alert is already in the past.** Open it from **Inbox**. **Reset session** restarts the replay and clears that run's current shift log. The recorded sample remains available.
- **The camera and clip panels are grey.** This is expected for the bundled sample. Use the footage and run paths below for playback with video.

</details>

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

**Perception.** A local filter scores motion and persistent change on a 4×4 grid in ten-second windows. A configured closed zone can raise a preliminary alert locally. For a window selected for model review, the chain assembles one summary image with the whole scene and up to three close-ups sampled at three moments. Gemini Flash evaluates the image for events such as a person down, a fight, an unattended object, or an entry into a closed zone. The runner writes incidents and camera status to files that the agent layer reads. [Perception runner](cctv-playground/scripts/run_perception.py) · [Local chain](src/security_augmented/chain.py) · [Image assembly](src/security_augmented/planche.py) · [Gemini integration](src/security_augmented/hybrid.py)

**Agent layer.** Code links detections from the same incident and routes each alert by type. For a closed-zone alert, the agent can choose tools to check site records or request another look at video. A model dismissal requires evidence from the roster, badge log, or video. Falls and fights go to the guard immediately at high priority. The agent can add context afterward, and code keeps the alert visible. [File reader](cctv-playground/cctv_playground/perception.py) · [Routing rules](cctv-playground/cctv_playground/routes.py) · [Agent and tools](cctv-playground/agentlab/triage_agent.py)

**Guard screen.** The server loads the run logs and clip references. The browser replays alerts at their recorded times and displays their reasons and clips when available. The guard acknowledges an alert, decides whether to respond, and records a reason when closing it. Guard actions go into a session log. [Run reader](cctv-playground/screen/server/runfiles.py) · [Guard UI](cctv-playground/screen/web/src/App.tsx) · [Session log](cctv-playground/screen/server/session.py)

<details>
<summary>Alert routes, data files, and which component makes each decision</summary>

| Stage | Input and output |
| --- | --- |
| **Perception** | Reads one camera recording and optional zone config. Writes incidents and updates to `incidents.json`, camera state and object hints to `status.json`, and timing and model-call metadata to `run.json` and `calls.json`. |
| **Agent replay** | Reads those files and releases detections in site time. Code groups repeated detections. The optional site rules can explain a qualifying closed-zone alert or require it to be shown. The triage agent uses site records or footage when the route calls for it. |
| **Guard screen** | Reads `run_log.jsonl`, `alerts.jsonl`, `updates.jsonl` and the associated clip references. Guard actions go into that replay's working `session.jsonl`. Each run has a separate working rules file under `cctv-playground/runs/screen/`. |

**Shown first.** Falls and fights open high-priority cards immediately. Confirmed unattended-object alerts also go straight to the guard. The agent can add context, and code enforces the minimum priority and keeps the card visible.

**Checked first.** The agent can use a roster entry, badge record, or footage to explain a closed-zone alert. An object hint can trigger a second look at the footage. The guard retains control of the response.

[Alert file format](experiments/cv_filter/ALERT_FORMAT.md) · [Site rules and evaluation](cctv-playground/README.md#site-rules-4-dec-2026) · [Replay settings](cctv-playground/screen/settings.yaml)

</details>

### Follow one alert · staff entrance

In the station replay, **ST-04** detects people in a staff-only area. The triage agent checks the badge log and roster. The roster lists a staff break in that area from 15:00 to 15:30, so **A-002** appears as **Explained by records**. The guard can still review it. This is the context-checking route. **A-008**, the fall alert in the smoke test, demonstrates the route for urgent events. [Station roster](cctv-playground/context/station/roster.csv) · [Recorded alert and agent reasoning](cctv-playground/screen/sample/20261211-084027/run/run_log.jsonl)

## Run with footage or reproduce a run

Choose the path that matches what you want to check.

| Goal | What you need | Where to start |
| --- | --- | --- |
| **Try the interface** | Bundled alert sample, Python and Node. | [Station quickstart](#run-the-station-replay) |
| **Play the demo with original video** | The eight Station recordings and the bundled alerts. Build the local camera files and start the screen with `--no-model`. | [Play the Station replay with local footage](cctv-playground/README.md#play-the-station-replay-with-local-footage) |
| **Test the full pipeline on your own footage** | One local video or a site index, Gemini credentials, and Chromium. | [End-to-end check](#run-the-end-to-end-check) |
| **Generate new alerts** | Footage, FFmpeg, the repository's perception environment, and provider credentials. The station guide shows local preparation, the paid perception step, and the agent run in that order. | [Station reproduction steps](cctv-playground/README.md#reproduce-1) |
| **Review in a terminal** | An existing agent run. Run `.venv/bin/python review.py --run latest` from `cctv-playground/`. | [Terminal review command](cctv-playground/review.py) |

### Run the end-to-end check

Start with the [guard screen quickstart](#run-the-station-replay). Install FFmpeg and ffprobe, run `uv sync --all-extras` at the repository root, and run `npx playwright install chromium` inside `cctv-playground/screen/web/`. Set `GEMINI_API_KEY` or `GOOGLE_API_KEY` privately in your shell or in `cctv-playground/.env`.

**One video.** From the repository root, pass any supported local recording. The command reads its size, duration and frame rate and creates a single-camera site with a clock starting at 00:00:00. Perception can flag events such as falls or fights. Closed-zone checks require zone configuration.

```bash
cctv-playground/.venv/bin/python cctv-playground/scripts/run_e2e.py \
  --video "/path/to/recording.mp4"
```

**Multiple cameras.** Build an index using [the site setup instructions](cctv-playground/README.md#reproduce-1). Each camera must start at the site's replay start. The index points to the local videos and any roster, access log or procedures. Pass `--zones`, `--site-profile` and `--site-rules` if the site uses them. For example, after building the station index and setting an Anthropic key for triage:

```bash
cctv-playground/.venv/bin/python cctv-playground/scripts/run_e2e.py \
  --site cctv-playground/site_station/index.json \
  --zones cctv-playground/zones/station \
  --site-profile cctv-playground/site_profile.station.yaml \
  --site-rules cctv-playground/site_rules.station.yaml \
  --provider claude --perception-budget 1.20 --agent-budget 0.60
```

**What happens.** The command prepares footage locally and shows the perception cost estimate. Type `send` in the terminal to authorize the model calls and the following triage step. The default perception ceiling is USD 0.10 and the default agent budget is USD 0.30. Perception uses Gemini and triage defaults to Gemini. Increase the budgets if the estimated costs for your footage warrant it.

The command verifies that the guard screen loads the new run and all its cameras. When an alert reaches the guard, Chromium plays its evidence clip, acknowledges the alert and checks the shift log. If the run produces no cards, Chromium checks that the inbox is empty. This checks the pipeline. A labelled evaluation is needed to measure detection accuracy.

The test stops its temporary server when it finishes. To inspect the same run yourself, copy the server command printed after **Passed. Output folder**, leave it running, and open the printed link. If the server prints a different port, use that port in the link. This opens a separate guard session and reuses the recorded results without making new model calls.

The output and test evidence stay in the ignored `cctv-playground/runs/` folder. The original video stays at the path you supplied. The Cameras view can show placeholders for sources outside the playground or formats the browser cannot play, while generated MP4 evidence clips can still play in the alert panel.

<details>
<summary>Model credentials and the G509 rehearsal</summary>

Perception uses `GEMINI_API_KEY` or `GOOGLE_API_KEY`. The agent layer supports Claude with `ANTHROPIC_API_KEY` and Gemini with a Google key. Set keys privately in your shell or `cctv-playground/.env`. The station run used Claude for triage and Gemini for perception. The [provider guide](cctv-playground/README.md#choosing-the-model-claude-or-gemini-5-dec-2026) explains the supported configurations.

To reproduce the five-minute G509 rehearsal, point the runner at your local copy of the original recording:

```bash
cctv-playground/.venv/bin/python cctv-playground/scripts/run_e2e.py \
  --g509-video "/path/to/2018-03-11.16-10-00.16-15-00.bus.G509.r13.avi"
```

This loads the matching demo zone and site records. The check expects a high-priority closed-zone alert and a roster lookup. For the individual pipeline steps, see the [rehearsal setup and commands](https://github.com/jflorez-ethz/Agentic_AI_Event_Tracking/blob/7ef827d5446863f6343fe1bd634ce252bf5a910e/README.md#run-the-rehearsal).

</details>

## Test the offline paths

Use the dependencies from the end-to-end setup, including FFmpeg and the perception environment. Run these commands from the repository root:

| Check | Command | Expected result |
| --- | --- | --- |
| Perception | `.venv/bin/python -m pytest -q tests` | Tests pass for video ingestion, filtering, alert files and model adapters. |
| Agent layer | `(cd cctv-playground && .venv/bin/python -m pytest -q tests)` | Tests pass for incident linking, routing, the triage agent and site rules. |
| Guard screen server and replay state | `(cd cctv-playground && .venv/bin/python -m pytest -q screen/tests)` | Tests pass, including switching between runs and changing rules independently. |
| Browser UI logic | `(cd cctv-playground/screen/web && npm test)` | Tests pass for replay controls, alert states, and the UI. |
| Chromium | `(cd cctv-playground/screen/web && npm run test:browser -- --timeout 180000)` | Browser tests cover guard actions, replay, accessibility and layout. |

For the Chromium suite, first run `PLAYWRIGHT_BROWSERS_PATH=0 npx playwright install chromium` inside `cctv-playground/screen/web/`. The [technical guide](cctv-playground/README.md#paid-features-tests-and-limits) also lists the extended browser layout check. The local perception filter has a [reference check](experiments/cv_filter/i1_check.py) that requires the cached MEVA frames. The [station demo guide](cctv-playground/README.md#station-demo-site-10-dec-2026) lists the full recording and reproduction steps, including which steps call paid models.

## What we measured

| Check | Result | Conditions and limitations |
| --- | --- | --- |
| Person-down detection | **58 of 60** flagged within 60 s; median 6.5 s | Frozen perception evaluation on held-out recordings. Timing ends at the incident registry. |
| Fight detection | **43 of 60** flagged within 30 s | Missed the evaluation target. Brief fights and confusion with person-down events were common failure modes. |
| Quiet-camera cost | **USD 0.63 per camera-hour** versus a **USD 1.56** human baseline | Projection using 2027 model prices and assumed review time. Quiet footage covered 2.15 camera-hours, and the false-alert rate was uncertain. |
| False alerts on quiet footage | **2 alerts in 2.15 camera-hours**, or **0.93 per camera-hour** | The interval was too wide to establish the target rate. |
| Station replay | **15.2 s** median time to alert; **5 of 6** labelled events kept | One eight-camera, five-minute scenario. Perception sent **142 of 240** windows to Gemini. The run included a false fight alert and a missed bag set-down. |
| G509 rehearsal | **19.8 s** and **20.4 s** from event to visible alert; **USD 0.017** total model spend for the documented run | One closed-zone event in a configured demo zone. [Rehearsal record](experiments/cv_filter/ARCHITECTURE.md#134-end-to-end-rehearsal-5-december-2026-in-english) |

[General evaluation report](experiments/cv_filter/GENERAL_EVAL_RESULTS.md) · [Evaluation counts and timing](experiments/cv_filter/general_eval_results.json) · [Station results and caveats](cctv-playground/README.md#results-as-measured-11-dec-2026)

The experiments used recorded datasets and configured demo zones. The guard screen is a localhost replay with no login. A live deployment, live staffing impact, and performance across sites still require validation.

## Further reading

| Looking for | Open |
| --- | --- |
| Local footage setup, site rules and agent evaluation | [CCTV Playground technical guide](cctv-playground/README.md) |
| Perception implementation | [`src/security_augmented/`](src/security_augmented/) |
| Agent implementation and model tools | [Routing and replay](cctv-playground/cctv_playground/) · [Agent code](cctv-playground/agentlab/) |
| Guard screen | [Python server](cctv-playground/screen/server/) · [React frontend](cctv-playground/screen/web/) |
| Evaluation protocol and saved results | [Perception architecture and evaluation](experiments/cv_filter/ARCHITECTURE.md) · [Recorded evaluation artifacts](data/eval/run/) |
| Frozen versions and previous prototypes | [Version tags](https://github.com/jflorez-ethz/Agentic_AI_Event_Tracking/blob/7ef827d5446863f6343fe1bd634ce252bf5a910e/README.md#versions-git-tags) · [November investigation CLI and WalkSplit walkthrough](https://github.com/jflorez-ethz/Agentic_AI_Event_Tracking/blob/7ef827d5446863f6343fe1bd634ce252bf5a910e/README.md#a-earlier-prototype-november-the-investigation-cli) · [Archived experiments](https://github.com/jflorez-ethz/Agentic_AI_Event_Tracking/tree/7ef827d5446863f6343fe1bd634ce252bf5a910e/experiments) |
