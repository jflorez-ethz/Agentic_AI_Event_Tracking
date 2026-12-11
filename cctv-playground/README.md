# CCTV Playground

Test bench for the agent layer of *Security, Augmented*: an agent checks each CCTV alert before it reaches a guard, and a person approves every action. Recorded clips are replayed as a live site, and the agent sees footage only up to the replay clock's "now".

Member 4 (agent layer). Earlier name: fake-cctv. How the replay kit works: [docs/kit.md](docs/kit.md).

**Start here:** the guard screen is the part to open first. It runs on a fresh clone and needs no key and no videos. See [The guard screen](#the-guard-screen-5-dec-2026) and its walk-through, [Try it in five minutes](#try-it-in-five-minutes).

![The guard screen: the inbox with one alert open](docs/screenshots/guard-screen-inbox.png)

## With the real perception chain (4 Dec 2026)

Since 4 December the alerts come from Member 2's perception chain (branch `perception-prototype`, frozen tag `v1-gel`), not from the stand-in detector. The two parts share files only: the chain writes its alerts to a folder and this layer reads them, so neither imports the other's code. The agent layer is frozen at tag `agent-v1`. Design: [docs/design/2026-12-04-perception-join-design.md](docs/design/2026-12-04-perception-join-design.md).

```
perception alerts (files from the chain: one Gemini call per kept 10-second piece)
 → linking, in code: the alerts of one event become one card
 → falls and fights: shown to the guard at once; a rule in code stops any model from dismissing them
 → closed-zone alerts: the agent (Claude Haiku 5.5) reads the roster, badge log and procedures,
   then escalates or dismisses, and a dismissal must cite the record or the video
 → object hints: a second look at the video (Claude Sonnet 5.5) before the guard sees them
 → run log: what the guard was shown, and when
```

### Development site

7 cameras, 14 minutes each, 17 labelled events (10 real, 7 look-alikes). Three agent runs gave the same verdicts and the same numbers.

| | Perception alone | With this layer |
|---|---|---|
| Shown to the guard | 9 alerts | 7 cards |
| Real events found (of 10) | 7 | 8 |
| Urgent events found: 3 falls, 1 abandoned bag | 3 | 4 |
| Median time to alert | not measured to a screen | 11.5 s |
| Cost per run | $0.18 | $0.05 more |

- The hall look-alike (an event booking of about 20 people) was dismissed in all 3 runs, from the roster entry and the organiser's badge.
- The abandoned bag exists only as an object hint in the chain's output. The second look found it in all 3 runs, about 46 s after it was put down.
- The perception filter kept no piece for 2 real car-park events (a small car turning, a person leaving a far car), so nothing downstream could find them.
- 2 look-alikes are "absorbed": they appear only as updates of a card the guard already had, so nobody decided on them.
- The agent's wording, the hall records and the object rule were tuned on this site. These are development numbers.

### Never-seen footage

Run after the freeze, once, and reported as it came out.

**1. The chain's general evaluation (175 videos), replayed through linking and routes.** No model call: the chain's answers are recorded, and falls and fights are shown first.

| | Perception alone | With this layer |
|---|---|---|
| Fall and fight alerts for the guard | 268 | 133 cards |
| Falls found (of 60) | 58 | 58, median 6.2 s |
| Fights found within 30 s (of 60) | 43 | 45 |

Linking halves the cards and loses no fall. The fight count is the chain's result, not a gain: this scoring allows 10 s around the label and the chain's own scoring does not. Fights stay the chain's weak class.

**2. Object hints, checked by the agent: 11 abandoned-object videos (ABODA) and 20 minutes of a quiet bus-station camera (MEVA G331).** 18 hint cards, $0.69.

- ABODA: 10 of 12 labelled objects reach the guard, in 40 to 57 s (median 48 s). The chain alone raised none of them as alerts. 1 had no hint. 1 was dismissed because someone picked the bag up again about 20 s later.
- G331 has no labels. 6 cards in 20 minutes, all sent to the guard. Checked by eye: 5 are the same bag by a wall, alone in an empty room in 4 of them, and 1 is a backpack whose owner is still in the room.
- **It finds objects but hardly filters them.** 17 of 18 hint cards reached the guard. In 5 of them the second look said the object was not unattended and the agent escalated anyway, because its rule allows a dismissal only when the object is gone or its owner is back.
- **It has no memory of an object.** A new hint at the same place makes a new card.

Both points are left as they are: changing them now would be tuning on this footage.

**Not tested on never-seen footage:** the closed-zone route (dismissals from site records). It needs a second site with its own zones, roster and badge log.

### Reproduce

```
# development site: needs the clips (see "Run it") and perception_runs/dev-01, which is in the repo without its images
python evaluate.py --index site_real/index.json --detector perception --perception-run perception_runs/dev-01   # free, stand-in triage
python evaluate.py --index site_real/index.json --detector perception --perception-run perception_runs/dev-01 \
    --triage agent --site-profile site_profile.real.yaml --repeats 3                                              # paid, about $0.16

# a new perception run: needs the perception branch next to this repo, its own environment and a Gemini key
<perception python> scripts/run_perception.py --run <name>          # free: what would be sent, and the largest cost
<perception python> scripts/run_perception.py --run <name> --send   # paid: asks for the word "send"
#   a paid run is refused unless the perception code is the frozen tag v1-gel; --frozen-tag TAG names another one

# does a perception run folder hold every field this layer reads? free; the list is docs/perception-fields.md
python scripts/check_perception_run.py perception_runs/dev-01

# never-seen footage: needs data/eval/run of the perception branch; the videos only for the agent run
python scripts/never_seen.py import <eval run folder> never_seen/all
python scripts/never_seen.py summary never_seen/all                                                               # free
python scripts/never_seen.py import <eval run folder> never_seen/objects --videos <videos folder>
python evaluate.py --index never_seen/objects/index.json --detector perception \
    --perception-run never_seen/objects/run --triage agent                                                        # paid, about $0.70
```

**The run log.** An agent run keeps `run_log.jsonl`, one line per card. Since 4 December each card and follow-up row also carries:

- `perception_alert_ids`: the perception chain's own ids, as written in `incidents.json`. A card made from object hints has none and carries `perception_hint_keys`.
- The video time in microseconds next to each wall-clock time: `perception_time_us`, `guard_visible_us`, and `at_us`, `visible_us`, `spans_us` in `shown`. With the ids, the run log can be joined with the perception registry.
- `explained_by` (`agent`, `rule`, `rule+agent`, or nothing) and `rule_id`: who explained a dismissed alert, and by which site rule.
- The summary gains `explained_by_rule`, `explained_by_agent` and `agent_calls_saved`.

These fields are written with and without site rules. Run logs made before 4 December do not have them, and are still scored.

## Choosing the model: Claude or Gemini (5 Dec 2026)

Added on the `integration` branch after the G509 rehearsal, where the agent stopped on `401 invalid x-api-key` (Claude). `evaluate.py` and what it runs (the triage agent, the video check behind `ask_video`, and `second_look`) can use Claude or Gemini. Code: `agentlab/providers.py`. Tests: `tests/test_providers.py`, with fake clients only.

| | Claude (default, the evaluated set) | Gemini (not evaluated with this agent) |
|---|---|---|
| triage (the agent's brain) | `claude-haiku-5-5` | `gemini-3.6-flash`, thinking LOW |
| video check (`ask_video`, 16 frames) | `claude-haiku-5-5` | `gemini-3.6-flash`, the same 16 frames, prompt and schema |
| second look (and the escalation rule) | `claude-sonnet-5-5` | `gemini-4-hydrogen`, the strongest Gemini of experiment 1 (83%, $0.012 a clip) |
| keys | `ANTHROPIC_API_KEY` | `GEMINI_API_KEY` or `GOOGLE_API_KEY` |

```
python evaluate.py ... --triage agent                       # --provider auto: Claude if its key works, else Gemini
python evaluate.py ... --triage agent --provider gemini     # forced; stops with a clear message if the key is refused
python evaluate.py ... --triage agent --provider claude --second-look-model claude-opus-5-5 --budget-usd 0.50
CCTV_PROVIDER=gemini CCTV_BUDGET_USD=0.20 python evaluate.py ... --triage agent
python evaluate.py ... --triage agent --model-config models.example.yaml
```

- **auto** (the default) checks the Anthropic key at start-up with free calls (it lists the models the key can use) and checks that the three chosen models are in that list. If the key is missing or refused, or a chosen model is not listed, it checks Gemini the same way and uses Gemini. If neither works, it stops before reading any alert and says which key or model failed. The provider and models are printed at start-up.
- **Check before a run, for free:** `.venv/bin/python scripts/check_provider.py --provider gemini` (or `claude`, or nothing for auto) lists the models the key can use and reports, for each role, whether the chosen model is there. No prompt is sent and nothing is billed. Exit code 0 when ready.
- **Fixed 5 Dec 2026 (afternoon):** the first Gemini replay of the rehearsal stopped on `RuntimeError: Cannot send a request, as the client has been closed`, with a valid key. The key check wrote `genai.Client(...).models.list(...)`: `models` keeps only the client's connection, so the temporary client was garbage-collected and closed before the request. The checks now keep their own client for the whole check and close it at the end; the run builds its own clients. A test client that refuses any request after it is closed now covers every role.
- **Where a setting comes from, highest first:** `--provider`, `--triage-model`, `--video-model`, `--second-look-model`, `--budget-usd`; then the `CCTV_PROVIDER`, `CCTV_TRIAGE_MODEL`, `CCTV_VIDEO_MODEL`, `CCTV_SECOND_LOOK_MODEL`, `CCTV_BUDGET_USD` variables; then a YAML file (`--model-config`, `CCTV_MODEL_CONFIG`, or `models.yaml` next to `evaluate.py`; example: `models.example.yaml`); then the defaults above. A model name applies to its own provider (`claude-*` or `gemini-*`), so a Gemini model given under `auto` is used only if the choice falls on Gemini. `--model` still works as another name for `--triage-model`.
- **Budget per run:** `--budget-usd`, default $0.30. Before each alert the agent compares what it has spent (brain tokens and every video check) with the cap. Once the cap is reached, no model is called: the alert goes to a person, with the rules in code applied and its clip attached, and the run carries on. A run can go over the cap by at most one alert's cost.
- **Written to the run folder, not shown to the guard:** `run.json` (provider, models chosen and models actually called, whether this is the evaluated set, the key check, where each setting came from, budget, spend, alerts stopped by the budget); a first `models` line in `audit.jsonl`; and `agent_provider`, `agent_models` and `agent_budget_stop` on each agent row of `run_log.jsonl`. The summary gains `agent_budget_stops`.
- **A clip on every card:** when the agent produced no clip, the card gets the default one: from 20 s before first seen to detection. This applies whether the agent finished (on 5 December the Gemini agent escalated after checking only the roster and procedures), failed (for example a refused key) or hit the budget. Before, such a card said "evidence clip missing". When the agent cut its own clip, that clip is kept. `review.py` `[o]` opens it.
- **Cost per alert of the agent:**

  | | Claude (measured) | Gemini (estimate) |
  |---|---|---|
  | typical alert (3 requests, 1 frame check) | median $0.004 | about $0.035 |
  | mean | $0.011 | about $0.05 |
  | worst seen (5 requests, Sonnet / Hydrogen second looks) | $0.067 | about $0.12 |

  The Claude figures are from the 3 real-site runs (`results/triage_real_site_3runs.json`, 51 agent alerts). The Gemini figures are estimates, not measurements. They take the same token counts at Gemini prices: brain about 20,000 input and 1,500 output tokens at $0.75/$3.75 per million, about $0.02; one frame check of 16 frames at 1,120 tokens each, about $0.015; one second look on Hydrogen, about $0.03. gemini-3.6-flash doubles in price from January 2027. At $0.30, the budget covers about 80 typical Claude alerts or 8 Gemini ones.
- **Not covered:** `report.py` and `rules_assistant.py` still use Claude Haiku 5.5 only (unchanged); their tests pin that start-up. The Gemini path has not been run against the real API.

## Site rules (4 Dec 2026)

A site manager knows what is normal on the site. Site rules let them say it, and show what a rule would do before it is switched on. Design: [docs/design/2026-12-04-site-rules-design.md](docs/design/2026-12-04-site-rules-design.md).

- One YAML file per site: `site_rules.real.yaml` for the demo site.
- A rule is about a place, a time and records that code can check: a roster entry, a granted badge, perception's person check, and an optional yes/no question about the video. It is never about who a person is.
- A rule does one of four things: explain a closed-zone alert, always send an alert to the guard, set a priority, or add words for the guard.
- An explained alert is not hidden. It is stored with the rule and the record cited, and a person can confirm or reopen it (`review.py --closed`).
- Code checks every rule when the file is loaded and when a rule is proposed, and again where a rule is applied. A fall, a fight and an unattended object can never be explained or lowered, by a rule or by a model.
- A model can only write drafts. Only a person makes a rule active.
- An error in the rule code never explains an alert: the alert goes on to the agent.
- Nothing changes without `--site-rules`: no rule code runs, and the results of the frozen tag `agent-v1` stay valid.

```
# 1. test the rules on a recorded run: free, no model call, no video
python rules_test.py --rules site_rules.real.yaml --run runs/triage/<run> --index site_real/index.json
python rules_test.py ... --rule R-001          # one rule alone
python rules_test.py ... --with-labels         # development sites only: compare with the labelled events

# 2. write rules with the assistant, starting from what the cameras recorded
python rules_assistant.py --rules site_rules.real.yaml --run runs/triage/<run> \
    --index site_real/index.json --site-profile site_profile.real.yaml       # paid, about $0.01 a conversation
python rules_assistant.py ... --form                                         # one rule, field by field, no model, free

# 3. run with the rules
python evaluate.py --index site_real/index.json --detector perception --perception-run perception_runs/dev-01 \
    --site-rules site_rules.real.yaml                                         # free, stand-in triage
python evaluate.py --index site_real/index.json --detector perception --perception-run perception_runs/dev-01 \
    --triage agent --site-profile site_profile.real.yaml --site-rules site_rules.real.yaml   # paid, about $0.05
```

What the free checks show on the development site:

- The starter rule for the hall (R-001: the roster lists the hall at that time) matches the 3 hall alerts of the recorded agent run. The agent had explained all 3 by itself, so the rule would save those 3 agent calls.
- The two other starter rules match no alert of that run. The lobby and the waiting area have no closed zone, and the guard's arrival reached that run as an update, not as an alert.
- A replay with the rules and the stand-in triage explains the same 3 alerts with no agent call. Every other verdict is as without the rules.
- The agent run with the rules and the assistant on a real model are paid. They have not been run yet.

Limits:

- The screen for personal traits is a word list. It misses paraphrases. A person approves every rule.
- A rule with a video question depends on the video model. That model tells a vehicle from a person, sometimes its type and colour, and cannot read plates.
- Tested on the development site only, where the hall records were corrected the same day.
- Roster areas are free text. If the roster spells an area another way, the rule matches nothing and says nothing at run time. The tester's "matches no alert" warning is the safeguard.
- A broad opening-hours rule explains real intrusions during those hours. That is what opening hours mean. The alert is kept, marked as explained, and a person can reopen it.
- A rule with a video question is credited when the agent dismisses after a video check. The code cannot read whether the video answered yes: that rests on the agent.
- Rules are not applied to later movement on a card that is already open.
- The screen for rules is the Site rules view of the guard screen (next section). The earlier screen (`app.py`) lists an explained alert with the alerts closed by the agent, with the rule in its reason.
- The tester replays the alerts the recorded run triaged. It does not replay linking, so it cannot show a card that a rule would open or close.
- The assistant and the form rewrite the rule file when they save. Comment lines at the top are kept; comments further down are lost.

## The guard screen (5 Dec 2026)

A screen for a control-room guard, running on this machine only. It replays one recorded agent run on a clock: the inbox, the alert panel, the shift log. A person acknowledges and closes alerts, and writes, tests and switches on site rules. Design and plan: [screen/design/guard-screen-build-brief.md](screen/design/guard-screen-build-brief.md), [docs/plans/2026-12-05-guard-screen-plan.md](docs/plans/2026-12-05-guard-screen-plan.md).

- All of it is in `screen/`: a small Python server (`screen/server/`), a React front end (`screen/web/`), its tests (`screen/tests/`, `screen/web/tests/`).
- The guard views call no model. The server answers on `127.0.0.1` only and never sends the key or a file path to the browser.
- The recorded run is never changed. A session works on a copy under `runs/screen/`, and rule changes go to the run's own working copy, `runs/screen/rules.working.<run id>.yaml` (since 11 Dec 2026; a working copy left from before, `runs/screen/rules.working.yaml`, is carried over to the run of its site and never deleted). `site_rules.real.yaml` is never written.
- A fresh clone has no `runs/` and no videos. The screen then shows the sample under `screen/sample/` (recorded runs with no footage), with labelled placeholders for the camera images.
- Runs and footage sources are set in `screen/settings.yaml`. A source with `used: false` leaves its cameras and their alerts out; `show_images: false` hides its images only.

```
# first start on a fresh clone, from cctv-playground/: needs Python 3.13 or later (the team uses 3.14) and Node 20 or later
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-agent.txt -r requirements-screen.txt
cd screen/web && npm install && npm run build && cd ../..
python -m screen.server                            # prints: Guard screen: http://127.0.0.1:8787 (or the next free port)
python -m screen.server --no-model                 # the same, with both paid buttons switched off

# a normal start
python -m screen.server

# after a change to the front end
cd screen/web && npm run build && cd ../..
```

The never-seen run's videos are `.avi` files outside this folder, so the screen cannot play them as they are. One command converts them to mp4 inside `never_seen/videos/` (git-ignored) and writes an index there that the screen uses instead. It needs ffmpeg (`brew install ffmpeg`), asks before it overwrites anything, and prints what it wrote. The four MEVA videos are scaled down to 960 px wide.

```
# the never-seen videos, playable on the screen: free, takes a few minutes
.venv/bin/python screen/tools/convert_videos.py
```

Useful addresses: `http://127.0.0.1:8787/?t=13:59:55&open=A-009` opens the inbox at that replay time with a card open; `&theme=dark` and `&bar=open` choose the dark theme and the camera lanes; `?run=20261204-141838` opens the never-seen run.

### The real videos and the keys

The repository holds no videos, no recorded runs and no keys. A fresh clone shows the sample with placeholders, which is enough for the walk-through below. For more:

- **Real camera pictures** need the site videos (`site_real/cams/`), the recorded runs (`runs/triage/`) and, for the never-seen run, its videos and the convert command above. They are shared privately inside the team, because of the datasets' terms.
- **The two paid buttons** need `ANTHROPIC_API_KEY` in `.env` (copy `.env.example`). A new perception run needs `GOOGLE_API_KEY` as well.
- **Team members: if you need the real videos or a key, ask Joshua (agent layer) or Chris (perception).**
- Anyone else can get the footage from its source: MEVA (mevadata.org, CC BY 4.0), CAUCAFall (Mendeley Data, doi:10.17632/7w7fccy7ky, CC BY 4.0) and ABODA (github.com/kevinlin311tw/ABODA, no licence file, research use).
- Never commit `.env`, a video or a camera frame, and never paste a key into a chat.

### Try it in five minutes

This works on a fresh clone. Without the videos and the recorded runs on the machine, the screen plays the sample and shows labelled placeholders where the camera images go, as in the pictures below. Every number below was checked on that sample on 6 December.

**1. Start.** Run `python -m screen.server` and open `http://127.0.0.1:8787`.

- The screen asks "Who is on shift?". Type any name and press "Start the shift".
- You see an empty inbox, the clock at 13:50:00 and the label "Replay, not live".

**2. Watch alerts arrive.** Open `http://127.0.0.1:8787/?t=13:59:40` and press Play.

- At 13:59:42 the card A-009 appears: "Unattended object", medium, CAM-05 Waiting area.
- At 13:59:53 the card A-010 appears: "Person on the floor", high, CAM-04 Staff room. A red band announces it on every view, with a short tone.
- Press Pause at 13:59:55. The queue reads "Not acknowledged 7: 5 high, 1 medium, 1 explained by records". The older fall, A-008, has waited 3 min 10 s and is marked "Overdue".
- An address with `?t=` jumps straight to a time. The band then counts every high alert up to that time as new.

![The inbox at 13:59:55 with the card A-009 open](docs/screenshots/guard-screen-inbox.png)

**3. Handle one alert.** Open A-009.

- Press "Acknowledge". The strip moves to "Acknowledged, not closed". The alert is not closed.
- Press "Close with a reason", keep "A real incident", choose a reason, type a note and press "Close this alert".
- The panel shows "Closed by NAME at TIME" with the reason, then the report. The report holds the facts from the run files and your note under "Guard's note". No model wrote any of it.
- "Shift log" now lists the acknowledge and the close with your name.
- The pictures on the card: with the videos on the machine, the clip waits at the alert's moment and shows a picture before you press Play. This card has a clip and no still, so the first picture is taken from the clip, with the line "A frame from the clip at 13:58:50." A card with neither shows the camera's own recording at the alert's time.
- Without a picture, the card says why: the footage source is switched off, "Images" is off, the video file is not on this machine, or the file is outside the project folder or in a format a browser cannot play.

![After a close: the line, the next alert and the report](docs/screenshots/guard-screen-closed.png)

**4. Open an explained alert.** Open A-001 at the bottom of the queue.

- It is marked "Explained by records", by rule R-001: the roster lists a booking for the Hall.
- It stays in the queue until a person answers it: "Confirm and close", or "Not right, treat as an alert".

**5. Write a rule and see what it changes.** Open A-003, a high alert in the car park, and press "Suggest a rule from this alert".

- Step 1 has the form filled in: the Car park, both closed-zone kinds, Sunday 12:00 to 15:00.
- Step 3 tests the draft on the recorded alerts and warns: "It explains 2 alerts that the recorded run sent to the guard: A-003, A-007." Alerts sent to the guard go from 8 to 6, and explained alerts from 3 to 5.
- Step 4 asks for a tick, because the test warned. Press "Switch on R-004", then "Reset session and replay", and confirm.
- The replay starts again and waits, paused, at 13:51:32 in the inbox, with A-003 marked "Explained by records, by rule R-004".
- Open `http://127.0.0.1:8787/?t=13:59:55`. The queue now reads "3 high, 1 medium, 3 explained by records". No alert has disappeared: there are 7 cards, as before.
- The oldest row of the shift log lists the active rules, R-004 among them.
- To undo it: "Reset to starter rules" in Site rules, then "Reset session" in the replay bar.

![Step 3 of New rule: the test and its warning](docs/screenshots/guard-screen-rule-test.png)

![The inbox with rule R-004 on: the two car-park alerts are explained, not hidden](docs/screenshots/guard-screen-after-rule.png)

![The shift log](docs/screenshots/guard-screen-shift-log.png)

**6. Look back.** Click an earlier mark on the timeline at the bottom.

- A band says "Looking back at" that time, and the screen shows what it showed then.
- Acknowledge, Close and rule changes are off, and nothing is logged. "Return to the front" brings you back.

**7. Watch the cameras.** Press "Cameras" in the header, or open `http://127.0.0.1:8787/?t=13:59:55#/cameras`.

- One tile per camera, each with its id, area, the replay time and the credit of its footage. All seven fit the window without scrolling.
- A camera with an open alert shows its mark and word, for example CAM-05: "Medium, Unattended object, A-009". Click the tile, or Tab to it and press Enter, and the card opens in the Inbox.
- On a fresh clone each tile says "No image. The video file of this camera is not on this machine." With the videos on the machine, the tiles play muted and follow Play, Pause, the speeds, Next alert, the timeline and looking back, within half a second of the clock.
- "Images" in the header hides every picture at once.

![The Cameras view. The pictures in this screenshot are generated test patterns, not camera footage.](docs/screenshots/guard-screen-cameras.png)

**8. The end.** At 14:04:00 the replay bar says "End of the recording" and offers "Replay from the start".

**Other things to open**

- `http://127.0.0.1:8787/?t=13:59:55&open=A-008&theme=dark&bar=open`: the dark theme, with one lane per camera in the replay bar.
- `http://127.0.0.1:8787/?run=20261204-141838&t=12:03:30`: the never-seen run. It has 17 strips (1 high, 15 medium, 1 not confirmed by the agent), and Site rules is off, because that run has no site records.

![The dark theme with the camera lanes open](docs/screenshots/guard-screen-dark.png)

### Paid features, tests and limits

Two things on the screen call a model, each only after a person presses its button, and each says its cost first. Both need `ANTHROPIC_API_KEY` in `.env`:

- **The report draft** in the close form ("Draft the report"), about 1 cent. Without it the report goes out with its facts alone.
- **The assistant's conversation** in Site rules, New rule ("Ask the assistant"), about half a cent for a conversation. The form next to it does the same with no model.

`python -m screen.server --no-model` refuses both before a key is loaded. The browser tests always start their server this way.

A paid call is logged by the existing cost log, `runs/usage.jsonl`, like every other model call of this repository. It is the one file the screen's server writes outside `runs/screen/`.

```
# tests
pytest tests -q                                    # the 726 existing tests
pytest screen/tests -q                             # 380 tests of the screen's server: no model, no video, the sample only
cd screen/web
npm test                                           # Vitest, 237 tests: the state function and the other pure parts
PLAYWRIGHT_BROWSERS_PATH=0 npx playwright install chromium    # once
npm run test:browser                               # Playwright: flows, accessibility, contrast, no overlap and no empty scroll at 6 window sizes, nothing from the web
npm run test:overlap:full                          # the full no-overlap run: 18 widths at 2 heights and 4 laptop sizes, 2 themes, every screen and state
```

Limits:

- It replays a recorded run. There are no live alerts, no login and no new agent run.
- It is a local demo. The server answers only on this machine and only to its own page, and it has had no security review. Do not open its port to a network.
- A rule with a question for the video changes nothing on the replay: its effect needs a new agent run (`evaluate.py --triage agent --site-rules ...`, paid, about $0.05).
- Site rules are off for a run without site records (the never-seen run).
- The run read from the sample never shows footage, even when the files are on the machine.

## Station demo site (10 Dec 2026)

A third run on the guard screen, "Station (demo site)", for the live demo of 16 December. It has 8 cameras of a bus station, from 15:15 to 15:20 on Thursday 15 March 2018. The work is on branch `station-demo`, from `v1.1`. The perception chain and the agent layer are unchanged: perception on Gemini through the frozen chain (`--frozen-tag v1.1`), and the agent on Claude only (Haiku 5.5 for triage, Sonnet 5.5 for the second look).

| Camera | Area | Footage | Zone (4×4 cells) |
|---|---|---|---|
| ST-02 | Underpass stairs | MEVA G509 | 9, 10, 13, 14; closed for cleaning, Thursday 15:00–16:00 |
| ST-04 | Staff entrance | MEVA G506 | 5, 6, 10; staff only, all day |
| ST-06 | Waiting room | MEVA G331 | none |
| ST-07 | Underpass tunnel | MEVA G508 | 4, 8, 9, 12, 13; closed for cleaning, Thursday 15:00–16:00 |
| ST-09 | Bus bay | MEVA G505 | none |
| ST-11 | Main concourse | ABODA video 11, from 15:17:30 | none |
| ST-12 | Staff room | CAUCAFall, from 15:18:39 | none |
| ST-13 | Car park | MEVA G340 | none |

The zone cells were drawn on frames and approved before any paid run. The labels were read off frame sheets: 7 events, 6 real and 1 look-alike (the staff break on ST-04).

### Play the Station replay with local footage

Use the source recordings listed in the [station site configuration](site.station.yaml) and the [dataset credits](#the-real-videos-and-the-keys). Keep the source recordings and generated clips local. The bundled alert records can be paired with the same eight videos without an API key.

1. From `cctv-playground/`, convert the six MEVA AVI files to MP4 as shown in the header of [site.station.yaml](site.station.yaml). Place the converted ABODA video 11 at `never_seen/videos/NS-131.mp4`.
2. Place the six Subject 1 CAUCAFall clips in `clips/caucafall/` using the names in [the sequence builder](scripts/make_real_site.py). Rebuild the sequence and the camera index:

   ```bash
   .venv/bin/python - <<'PY'
   from pathlib import Path
   from scripts.make_real_site import CAUCAFALL, CAUCAFALL_SEQ, GAP_S, LEAD_S, make_sequence

   make_sequence([Path(path) for path in CAUCAFALL], CAUCAFALL_SEQ, GAP_S, LEAD_S)
   PY
   .venv/bin/python scripts/build_site.py site.station.yaml --out site_station
   ```

3. Copy the screen settings into a local file:

   ```bash
   mkdir -p runs
   cp screen/settings.yaml runs/station-replay.yaml
   ```

4. In `runs/station-replay.yaml`, find the run with ID `20261211-084027`. Set `folder: screen/sample/20261211-084027/run` and keep `index: site_station/index.json`. Launch the screen in a separate session:

   ```bash
   .venv/bin/python -m screen.server --settings runs/station-replay.yaml --data-dir runs/station-replay --no-model
   ```

5. Open the [Station camera view](http://127.0.0.1:8787/?run=20261211-084027&t=15:19:26#/cameras) using the port printed by the server. At that replay time, all eight camera tiles should show video. Open alert **A-008** in **Inbox** to review the Staff room footage.

### Reproduce

Run from `cctv-playground/`. You need the footage (not in git) and the repository root's `.venv` (`uv sync --all-extras` at the root).

```
# 1. the clips: copy the MEVA .avi files to mp4 first (command in the header of site.station.yaml), then
.venv/bin/python scripts/build_site.py site.station.yaml --out site_station
.venv/bin/python scripts/export_zones.py site_profile.station.yaml zones/station
# 2. perception: choose a new name so the committed station-01 results stay intact
RUN="station-repro-$(date +%Y%m%d-%H%M%S)"
# Free preparation, then the paid step (asks for "send" at the terminal)
../.venv/bin/python scripts/run_perception.py --run "$RUN" --site site_station/index.json --zones zones/station --perception .. --frozen-tag v1.1 --ceiling 1.20
../.venv/bin/python scripts/run_perception.py --run "$RUN" --site site_station/index.json --zones zones/station --perception .. --frozen-tag v1.1 --ceiling 1.20 --send
.venv/bin/python scripts/check_perception_run.py "perception_runs/$RUN" --index site_station/index.json
# 3. the agent: free key check, then the paid run
.venv/bin/python scripts/check_provider.py --provider claude
.venv/bin/python evaluate.py --index site_station/index.json --detector perception --perception-run "perception_runs/$RUN" --triage agent --site-profile site_profile.station.yaml --site-rules site_rules.station.yaml --provider claude --budget-usd 0.60
```

- **The mp4 copies.** Read with `-ss 0`, as `build_site.py` reads them, the MEVA `.avi` files lose their first 2.1 s. The chain counts frames from zero, so every alert would land 2.1 s early. Decoded once to mp4 from the start, every built clip starts at 0 s and lasts 300 s.
- **No burned-in clock.** This machine's ffmpeg has no `drawtext`, so the clips carry no camera name or clock. The screen shows its own.
- **On the screen.** Select “Station (demo site)” to open the bundled replay. It shows the recorded alerts with placeholders for the camera footage. To load a reproduced run with video, set the station entry's `folder:` in `screen/settings.yaml` to the new `runs/triage/<timestamp>` folder printed by `evaluate.py`. Keep `index: site_station/index.json` and restart the guard screen.

### Results as measured (11 Dec 2026)

**Perception (`perception_runs/station-01`).**
- 142 of 240 ten-second pieces were sent to Gemini (`gemini-3.6-flash`), for **0.2407 USD**. None was refused and every answer was valid. The guaranteed maximum was 1.14 USD.
- Raised: ST-02 1 intrusion, ST-04 2 intrusions, ST-07 1 intrusion (open from 15:15 to 15:20), ST-12 2 person-down alerts from one answer, and ST-11 1 fight.
- Object hints: ST-06 1 (15:16:53), ST-11 7 (15:18:02 to 15:20:02).
- Nothing on ST-09 or ST-13.

**Agent (run `20261211-084027`).** Claude, budget 0.60 USD, spent **0.0803 USD**, no budget stop. There were 11 candidates: 8 cards and 2 follow-ups. Real events kept: 5 of 6. Median time to alert: 15.2 s.

| Card | Camera | Route | Verdict | On the guard's screen | Label, time to alert |
|---|---|---|---|---|---|
| A-001 | ST-07 tunnel | agent first | escalate, high | 15:15:16; follow-ups A-005 15:17:21, A-010 15:19:42 | ST-07-1 16.4 s; ST-07-2 15.2 s |
| A-002 | ST-04 staff entrance | agent first | dismiss, low: explained from the roster | as explained | ST-04-1 (look-alike) |
| A-003 | ST-04 staff entrance | agent first | dismiss, low: explained from the roster | as explained | ST-04-1 (look-alike) |
| A-004 | ST-06 waiting room | agent first, second look | escalate, medium | 15:17:33 | none (see limits) |
| A-006 | ST-11 concourse | shown first | escalate, high | 15:17:44 | none: false fight |
| A-007 | ST-11 concourse | agent first, second look | escalate, medium | 15:18:41 | ST-11-1 71.9 s from 15:17:30 |
| A-008 | ST-12 staff room | shown first | escalate, high | 15:19:21 | ST-12-1 6.0 s |
| A-009 | ST-02 stairs | agent first | escalate, high | 15:19:38 | ST-02-1 12.6 s |

**Two records fixed after the first agent run.** The first run (`20261211-082013`, 0.0820 USD) gave the same verdicts. The beat check then found two mismatches between the station records and the screen, and both were fixed.
- The screen counts a roster line only when its zones name the camera's area, as `context/real/roster.csv` does. The roster named the zone ("Staff entrance terrace"), so both ST-04 cards read "Explained by records" over "Roster: No entry", although the first run had already dismissed both alerts from the roster. It now says "Staff entrance".
- The screen numbers procedures in its code, as the development site's file does (2 closed zone, 3 person down, 7 object, 8 fight). The station file now uses the same numbers.

The agent run was made again after these fixes. No verdict, route or priority changed, and arrival times moved by at most 4 s.

**Underpass rule (rules tester, free).** One rule: ST-02 and ST-07, person or movement in a closed zone, Thursday 15:15–16:00, "the cleaning finished early". It explains A-001, A-005, A-009 and A-010, and cards sent to the guard go from 8 to 4. With `--with-labels` it is flagged as too broad, because those alerts overlap events labelled real: the label is about the closure. The rule is not in `site_rules.station.yaml`; it is made on screen during the demo.

### Limits

- **ST-06: the bag set-down was missed.**
  - Perception raised nothing on any of the 12 pieces after the bag was set down at 15:18:09.
  - Its only hint came earlier, at 15:16:53, while the bags in the room still had their owners next to them.
  - The agent escalated that hint as an unattended object although Sonnet's second look marked it not real: "a man in a blue jacket sets a black bag on the floor at right, then sits nearby and stays in the room, so it is not unattended". The ST-06 card is shown as it comes out; the demo uses the ST-11 bag instead.
- **ST-11: a false fight.** At 15:17:44 perception reported "two individuals … fighting with each other on the right side of the hall". The frames of that piece (15:17:30–15:17:40) show people walking past the bag, with see-through, blurred figures in the video; nobody touches anyone. A fight is always shown at once and no model can lower it, so it reaches the guard as High. In the demo the guard closes it as a false alarm.
- **ST-11: the second look describes a set-down the frames do not show.** On A-007 the second look says a person carries the orange bag and walks on, leaving it alone. The first run said it was set down at about 15:17:56; the second says 4.7 s into its clip, about 15:17:50. On the frames the bag is already on the floor at 15:17:30, the first second the clip plays, and at 15:17:48.
- **ST-12 shows a still frame until 15:18:39.** It shows a person at the door, because no frame of the sequence shows an empty room. Beat 1 starts at 15:18:25, so the still frame is on screen for the first 14 s; this was accepted.
- **A rule changes only the alerts that arrive after it is switched on.** A-001 (ST-07) is in the inbox from 15:15:16, so it stays High. Its follow-up at 15:19:42 joins it; the log says "explained by rule R-001", but the card does not change.
- **Tests on 11 Dec 2026:** `pytest tests -q` 775 passed, 1 failed; `pytest screen/tests -q` 384 passed; `npm test` 237 passed.
  - The failure, `tests/test_providers.py::test_real_gemini_sdk_check_without_network`, was there before this branch's changes. It fails the same way with them set aside, with the installed `google-genai` 3.7.0, on "a test tried to open a network connection".
  - This branch changes no Python code that test uses.

### Run sheet

Checked on 11 Dec 2026 with `--no-model`, at 1× speed; the steps before the audience again on a fresh clone after the change to one working rules file per run.

**Before the audience**

1. From `cctv-playground/`, start the server: `.venv/bin/python -m screen.server --no-model`. It uses port 8787, or the next free one, as printed.
2. Open `http://127.0.0.1:8787/?run=20261211-084027#/rules`.
   - If the screen asks "Who is on shift?", type the guard's name and click **Start the shift**.
   - If the name on shift in the top bar is not the guard's, click it and change it now: the next step clears the line this writes.
3. Reset the station run's rules, so R-001 is not already on. If the list shows any rule, click **Reset to starter rules**, then **Reset to starter rules** again to confirm. The station's starter file has no rules, so the list is then empty.
4. Click **Reset session**, then **Reset session** again to confirm. The shift log starts again with the same name on shift; the rules stay as step 3 left them.
5. Open `http://127.0.0.1:8787/?run=20261211-084027&t=15:18:25#/cameras`. The clock reads 15:18:25, paused.
   - `t=` takes effect only on a new session, as step 4 makes it.
   - From here on, use only the screen's own links and buttons. Typing an address or reloading pauses the replay.
6. When the audience is ready, click **Play**.

**The demo**

| Replay time | Beat | Click |
|---|---|---|
| 15:18:25 | Cameras: all 8 play. The red notice says "Fight, ST-11" (false). | none |
| about 15:18:28 | Close the false fight before the bag arrives | **Pause** (bottom bar), then **Open the newest** (red notice), which opens A-006. **Close with a reason** → **A false alarm** → Reason **Camera mistake** → **Close this alert**. Then **Play**. |
| 15:18:41 | The ST-11 bag card arrives (medium: no red notice; the Inbox count goes up by 1) | **Cameras**. The ST-11 tile now reads "Medium · Unattended object · A-007". Click it to open the card: second look and 30 s clip. |
| about 15:18:55 | ST-04, explained by records | **Cameras**, then the ST-04 tile ("Explained by records"), which opens A-002: Roster **Listed** (station staff break, 15:00–15:30, Staff entrance). |
| before 15:19:15 | Pause, make the rule | **Pause**. **Site rules** → **New rule**. Name "Underpass: open to passengers again from 15:15". Tick **Person in a closed zone** and **Movement in a closed zone**; areas **Underpass stairs** and **Underpass tunnel**; **Thu**; From **15:15**, To **16:00**. Words: "The cleaning finished early; passengers are expected in the underpass from 15:15." Then **Go to the draft** → **Test on the recorded alerts** (4 alerts explained, 8 → 4 to the guard) → **Go to Switch on** → tick the box → **Switch on R-001**. Then **Inbox** → **Play**. |
| 15:19:21 | The fall interrupts: red notice "Person on the floor, ST-12 Staff room" | **Open A-008**: the 31 s clip from 15:19:10 plays. |
| 15:19:32 | ST-02 arrives explained: "Explained by records · By rule R-001", with no agent call | **Inbox**, then A-009 |
| any time | Shift log: the close, R-001 created and switched on with the guard's name, A-009 explained by R-001 | **Shift log** |

**Notes**

- Optional, on the bag card: **Acknowledge**, then **Close with a reason** → **A real incident** → **Guard sent, handled on site** → **Close this alert**, then **Report draft**. The draft is built from the run files, with no model call.
- The rule made on screen is written to the station run's own working copy, `runs/screen/rules.working.20261211-084027.yaml`. `site_rules.station.yaml` stays empty, and the demo site's rules are not touched.

## Earlier setup, with the stand-in detector (22 Nov 2026)

```
detector alert
 → triage agent (Claude Haiku 5.5): reads the badge log, roster, procedures and neighbouring cameras
 → video check: Haiku on 16 frames; Claude Sonnet 5.5 for objects, or when Haiku finds nothing
 → rules in code: a possible fall or fire always reaches a person; any failure escalates
 → a person approves, dismisses or reopens → report draft → audit log
```

On a 17-alert site built from real clips: 14 of 17 verdicts right in each of 4 runs, all 10 real events kept, no fall missed, median time to alert 22 to 25 s, about $0.01 per alert. A guard's decisions and two report drafts ran on the real model on 22 Nov.

## KPIs

Targets are placeholders until the group agrees them.

| # | KPI | Target | So far | Status |
|---|---|---|---|---|
| 1 | Alerts reaching a person | 70% fewer, 95% of real events kept | 23.5 to 29.4% fewer, 100% kept | This site can't show it (a) |
| 2 | Missed falls or fires | 0 | 0 falls missed | Met for falls; fire not tested |
| 3 | Time to alert | 30 s or less | median 22 to 25 s | Met for falls and people (b) |
| 4 | Time to evidence (search) | under 30 s, 80% in top 5 | not yet | Not started (Member 3) |
| 5 | Report effort | 70% less time | 2 drafts, 11 to 14 s each | Drafts work; not timed against writing by hand |
| 6 | Override rate | lower after feedback | the demo's 3 decisions only | Built, not measured |
| 7 | Cost | per camera per month | about $0.01 per alert | See (c) |

(a) 10 of the 17 alerts are real and the 3 fall look-alikes must reach a person, so 4 of 17 (23.5%) is the most any system can cut here. KPI 1 needs a site where most alerts are false.
(b) Includes the stand-in detector's delay: 10 s, or 30 s for objects. Vehicles take 25 to 42 s (the agent also checks the neighbouring camera), objects 46 to 62 s.
(c) The video check costs $0.002 per clip with Haiku and $0.033 with Sonnet. If 2% of footage is checked (an assumption), that is about $2.50 per camera per month, or $7 if 1 clip in 10 goes to Sonnet.

## What we tested

### 1. Video check: which model reads a clip best

18 labelled clips (MEVA public CCTV, CAUCAFall falls): vehicles and people on a closed site, falls and fall look-alikes, unattended objects. One JSON prompt (`agentlab/prompts/event_check_v2.md`). A real event counts as found if the type matches and it starts within 5 s of the label; a look-alike is right if no real alarm is raised. 3 runs per clip: 576 calls, $6.32.

| Setting | Correct | Falls (of 9) | Abandoned bag (of 3) | Seconds | Cost per clip |
|---|---|---|---|---|---|
| Claude Haiku 5.5, 16 frames | 89% | 9 | 0 | 6.8 | $0.002 |
| Claude Sonnet 5.5, 8 frames | 85% | 9 | 3 | 4.4 | $0.020 |
| Gemini 4 Hydrogen, thinking Low | 83% | 9 | 0 | 6.3 | $0.012 |
| Gemini 3.8 Flash, thinking Low | 78% | 9 | 0 | 4.3 | $0.003 |
| Gemini 3.5 Flash-Lite | 76% | 9 | 0 | 1.5 | $0.0014 |

- Every setting found every fall and raised no alarm on any fall look-alike.
- Only Sonnet finds the abandoned bag reliably (6 of 6, with 8 or 16 frames). Haiku found it once in 6 runs.
- Thinking High adds no accuracy over Low.
- One clip fails for every setting (a person leaving a car while others walk past): the prompt needs zones.

Tables: `results/step4_*.md`.

### 2. Who decides: one agent, a vote or a judge

Replaying the 486 logged answers, with no new calls: a majority vote scores 81%, Haiku alone 89%, and a cascade (Haiku, then Sonnet for objects or empty answers) 94% at $0.0057 per clip. The models share blind spots, so a vote removes the one right answer, and a judge that doesn't see the clip can't tell a right answer from a confident wrong one. We chose the cascade, with one agent deciding. Its rule was set after seeing these clips, so new clips must confirm it.

### 3. Triage agent on a real-clip site

7 cameras, 14 minutes of a Sunday when the site is closed. 17 alerts: 10 real (4 vehicles, 2 people, 3 falls, 1 abandoned bag) and 7 look-alikes (a guard's car and cleaners, explained by the badge log and roster; kneeling, picking something up, sitting down; 2 bags their owners keep). A stand-in detector fires on every labelled event without saying which is real. The baseline is the kit's fixed rules, which never look at video.

| | Rules, no video | Agent, 3 runs |
|---|---|---|
| Correct | 12 of 17 | 14 of 17 in every run |
| Real events kept | 10 of 10 | 10 of 10 |
| Falls missed | 0 | 0 |
| Look-alikes dismissed | 2 of 7 | 4 of 7 |
| Sent to a person | 12 | 13 |
| Median time to alert | 10 s | 22 to 24 s |
| Cost per alert | $0 | $0.011 |

- Every alert got the same verdict in all 3 runs.
- The 3 misses are the fall look-alikes: the video check named them, but the safety rule sends any possible fall to a person. 14 of 17 is the best possible under that rule.
- The agent's gain over the rules: it looked at the two bags their owners keep and dismissed them.
- The rules merge any alert from a neighbouring camera within 5 minutes; the agent merges only matching descriptions. In these 3 runs it merged none, so the red pickup seen on two cameras reached the guard twice.
- 1 of 51 reasons used a gender word. Reports already replace and flag these; triage reasons need the same check.

A 4th run on 22 Nov, after adding a procedure for unattended objects, gave the same 14 of 17. This time the agent linked the red pickup correctly, so 12 alerts reached a person. Median time to alert 25 s, $0.0097 per alert, no gender words.

Per alert, runs 1 to 3: `results/triage_real_site_3runs.json`.

### 4. Approval and reports (built and first run 22 Nov)

`review.py`: approve, dismiss with a reason, or reopen. Every decision goes into an audit log, and `--summary` gives the override rate. Dispatch is simulated. `report.py`: code writes the facts and the action, Haiku the text, and a checker flags unsupported times, cameras, gender words and filler. 260 tests pass offline.

First run on the real model, in run 4: 3 decisions, 2 simulated actions and 2 reports were logged in order. Both reports had every time and camera right and no flags, at about $0.0014 and 11 to 14 s each. Their open points still need cleaning: they list search windows and blank approval reasons as unknowns.

## Limits

- 18 clips and one 17-alert site: enough for direction, not for final KPI numbers.
- Daytime footage only; one real abandoned bag, no blocked exit, falls by one person.
- From "Earlier setup" down, the detector is a stand-in that knows the labels. The 4 December results above use the real perception chain.

## Next

- Compare agent brains (Sonnet, Gemini) and a single prompt without tools.
- Zones per camera, shared with the detector (Member 2).
- More object and blocked-exit clips (Member 1), and a site where most alerts are false (KPI 1).
- Investigator agent on the search index (Member 3, KPI 4); time reports and real reviews (KPIs 5 and 6).
- Clean up report open points; blur faces in report stills before any use on a real site.

## Run it

Python 3.14 or later and ffmpeg. The clips aren't in the repo (too large); their file names are in `labels.csv`. Without them, use the placeholder site in [docs/kit.md](docs/kit.md).

```
pip install -r requirements.txt -r requirements-agent.txt
pytest tests -q                                    # 726 tests, no API key needed
python scripts/make_real_site.py                   # needs the clips under clips/
python scripts/build_site.py site.real.yaml --out site_real
python evaluate.py --triage agent --index site_real/index.json   # paid, about $0.20; ANTHROPIC_API_KEY in .env
python review.py --run latest
python report.py --run latest --alert CAM-05-1     # paid, $0.01 or less
```

## Repo map

- `cctv_playground/`: the replay site and the agent's tools
- `agentlab/`: video check, triage agent, review, reports, scoring, cost log
- `scripts/`: site and test-clip builders, model comparison
- `context/`: badge logs, rosters, procedures
- `site_rules.real.yaml`, `rules_test.py`, `rules_assistant.py`: the demo site's rules, their tester and their assistant
- `results/`: test results
- `docs/`: kit reference, designs, plans, the demo guide
