# Guard screen: build brief (5 December 2026)

For one Claude Code session. It is the written design of the guard screen of *Security, Augmented*, settled between the design chat and Member 4 on 5 December. Team members are named by number: Member 2 is perception, Member 4 is the agent layer.

The plan and the code come from the build session. Start with the planning skill (`superpowers:writing-plans`), then build test-first, in the order of section 9.

## 1. What to build

A screen for a control-room guard, running on Member 4's Mac. Nothing is hosted.

- **Guard views** (inbox, alert panel, shift log) replay one recorded run on a clock. They call no model.
- **Site rules** is a working editor: a person adds or changes a rule, tests it on the recorded alerts and switches it on. The inbox then shows the replay with the active rules applied.
- **A small local Python server** connects the screen to the existing Python code. **A small React front end** draws it.
- **Two model calls exist, both optional, both through the server:** the assistant's conversation in site rules (about half a cent) and the report text in the close form (about 1 cent). The key stays in `.env` and never reaches the browser.

Not in this build: live alerts, a login, a new agent run, and "Ask the footage" (keep room for a fourth item in the navigation, add no tab).

## 2. Working rules

- Branch `guard-screen` from `agent-integration` (at `fcad25a`). New code goes in one new folder, `screen/` (`screen/server/`, `screen/web/`, `screen/tests/`). Do not change an existing module without asking Member 4.
- The perception worktree next to the repo is read-only.
- Never commit videos, frames, keys, `runs/` or `never_seen/`. No AI credit in commits. Member 4 pushes.
- Ask before any paid model call, with a cost estimate. Tests never call a model.
- One step at a time, short answers, exact commands.
- New dependencies proposed here, to confirm with Member 4 at the start: `fastapi` and `uvicorn` in a new `requirements-screen.txt`; Node 20 or later with Vite, React, TypeScript, Vitest, Playwright, `@axe-core/playwright`, `@fontsource/barlow` and `@fontsource/barlow-semi-condensed`.

## 3. What to read first

**The hand-off folder** `guard-screen-handoff/` (Member 4 puts it next to the repo, not inside it):

- `artboards/*.html`: every artboard of the canvas as a plain page. This is the reference for markup, words and layout. The built screen must look like these.
- `guard-screen.css`: the tokens as CSS variables and the stylesheet of every component. Start the front end's styles from this file.
- `tokens.json`: the same tokens as data.
- `checks/no_overlap_check.py` and `checks/contrast_audit.py`: the checks the artboards passed. Port their logic into the test suite (section 11).
- `artboards.json`: each artboard's name, title and frame size.
- A copy of this brief.

The canvas itself is at https://claude.ai/artifact/EYPaDHQYJZ4DUGoV9c5sMm (a coding session cannot open it; Member 4 can).

**In the repo:**

| Read | For |
|---|---|
| `README.md` (top), `docs/design/2026-12-04-site-rules-design.md`, `docs/design/2026-12-04-perception-join-design.md` (addendum) | How the chain and the rules work |
| `../perception-prototype/experiments/cv_filter/ALERT_FORMAT.md`, section 11 | The six rules of the alert contract (in French, read-only) |
| `cctv_playground/alerts.py`, `cctv_playground/routes.py`, `cctv_playground/site.py`, `cctv_playground/clock.py` | The alert store (alerts, updates, decisions), the two routes (`shown_first`, `agent_first`), the site index |
| `agentlab/review.py`, `review.py`, `agentlab/audit.py`, `agentlab/actions.py` | Decisions, the audit log, the proposed action per kind |
| `agentlab/report_writer.py`, `report.py`, `context/report_template.md` | The incident report |
| `cctv_playground/site_rules.py`, `agentlab/rules_tester.py`, `rules_test.py`, `agentlab/rules_assistant.py`, `rules_assistant.py` | Rules: check, describe, match, test, the assistant and the form |
| `tests/test_review.py`, `tests/test_alert_store.py`, `tests/test_rules_tester.py`, `tests/test_rules_assistant.py`, `tests/test_report_writer.py`, `tests/rules_helpers.py` | How the existing code is called without a model |

**Data** (all local, none committed):

- `runs/triage/20261204-121359-r1/`: the base run. `run_log.jsonl` (8 cards), `alerts.jsonl` (11 alerts), `updates.jsonl` (112 updates), `audit.jsonl`, `evidence/`. Site clock 13:50:00 to 14:04:00 on Sunday 11 March 2018.
- `runs/triage/20261204-141838/`: the never-seen run (19 cards, 15 cameras, a clock of about 10 minutes from 12:00:00).
- `site_real/index.json`, `never_seen/objects/index.json`: cameras, areas, doors, neighbours, video sources.
- `context/real/`: `roster.csv`, `access_log.csv`, `procedures.md`. `site_rules.real.yaml`: the three starter rules.
- `runs/rules/20261204-185059/conversation.json`: the recorded conversation with the assistant.
- `perception_runs/dev-01/<camera>/status.json`: camera status (`degraded`, `technical`, `not_judged`, `not_shown`, `secondary`; all empty in this run).

## 4. Rules the screen must keep

From the perception alert contract:

1. A pre-alert is shown as soon as it exists, whatever its label.
2. Acknowledge is not close. Only "close", with a name and a reason, ends an incident.
3. "Not confirmed" is not a closure: the incident stays in the queue.
4. Pre-alert, alert, update, label, acknowledge and close are separate events on the screen.
5. The screen records when a card was displayed and when it was opened.
6. Camera status (degraded, not judged) is shown apart from the alerts.

From the agent layer:

- No model can dismiss a fall, a fight or an unattended object.
- The agent can explain a closed-zone alert from the roster, badge log and procedures.
- An explained alert stays in the main queue, marked "Explained by records". It never moves to a separate list, and a person closes each one.
- A site rule can mark an alert as explained. It can never close or hide one.

Fixed, whatever else changes: priority is never carried by colour alone, and no dataset frame goes into anything shared or public.

## 5. How it is built

### 5.1 Server

Python, bound to `127.0.0.1` only. It serves the built front end and a JSON API. It imports the existing modules and calls them as they are.

**Settings file** `screen/settings.yaml`, the one place to switch runs and footage sources:

```yaml
runs:
  - id: 20261204-121359-r1
    name: Demo site (real clips)
    folder: runs/triage/20261204-121359-r1
    index: site_real/index.json
    site_records: context/real          # roster, badge log, procedures
    rules: site_rules.real.yaml
    perception: perception_runs/dev-01  # status.json per camera
    default: true
  - id: 20261204-141838
    name: Never-seen footage
    folder: runs/triage/20261204-141838
    index: never_seen/objects/index.json
    site_records: null                  # no site records: site rules are off
sources:                                # one entry per footage source
  meva:  { used: true, show_images: true, credit: "[Member 4 writes the credit line]" }
  aboda: { used: true, show_images: true, credit: "[Member 4 writes the credit line]" }
targets_s: { person_down: 60, fight: 30, unattended_object: 60 }
nearby_window_s: 600
```

Every camera carries its source (map camera ids to a source in this file; Member 4 supplies the mapping and the credit lines). The demo site has a third source: CAM-04 plays `clips/sequences/cam04_caucafall.mp4`, so it needs its own entry. A source with `used: false` leaves its cameras and their alerts out. Nothing else changes and no code is edited.

**Folders the server writes** (all under `runs/`, so none is committed):

- `runs/screen/rules.working.yaml`: the working copy of `site_rules.real.yaml`. Every rule edit goes here. "Reset to starter rules" copies the starter file over it.
- `runs/screen/sessions/<run id>/run/`: a full copy of the run folder (1.5 MB). `review.decide` and `report_writer.write_report` are called on this copy as they are. The recorded run is never changed.
- `runs/screen/sessions/<run id>/session.jsonl`: the screen's own log, append-only, one line per event: `type`, `replay_time` (site time), `wall_time`, `by`, and the event's fields. For a decision it also keeps the `ts` of the audit entry it produced, so the replay time sits beside its audit entry.
- "Reset session" deletes `runs/screen/sessions/<run id>/` and makes a new one. Each run keeps its own session.

**Event types in `session.jsonl`:** `session_start` (the active rules, with id and name, and the name on shift), `displayed`, `opened`, `acknowledged`, `closed`, `reopened`, `rule_created`, `rule_edited`, `rule_switched_on`, `rule_switched_off`, `rule_dropped`, `rules_reset`, `report_drafted`, `on_shift_changed`.

**API** (names are a proposal; keep the split):

| Call | Does |
|---|---|
| `GET /api/settings` | Runs and sources. No key, no path outside the repo |
| `GET /api/session?run=` | The run model (5.3), the session events, the name on shift, the front |
| `POST /api/session/reset` | Deletes and recreates the session; writes `session_start` |
| `POST /api/session/on-shift` | Sets the name |
| `POST /api/events` | `displayed`, `opened`, `acknowledged` |
| `POST /api/cards/{id}/close` | The close form or an explained alert's answer: calls `review.decide` (5.4) |
| `GET /api/cards/{id}/report-facts` | `report_writer.collect_facts`. No model |
| `POST /api/cards/{id}/report-draft` | `report_writer.write_report`. Paid: refused unless the body says `confirm_paid: true` |
| `GET /api/rules` | The working copy, each rule with its `describe()` text and its test summary |
| `POST /api/rules/check` | `normalise`, `check_rule`, `describe` |
| `POST /api/rules/test` | `rules_tester.try_rules` on the recorded alerts, as JSON |
| `POST /api/rules/save`, `DELETE /api/rules/{id}`, `POST /api/rules/reset` | `save_rules` on the working copy; each writes a rule event to `session.jsonl` |
| `POST /api/assistant/turn` | One turn of `rules_assistant.Session`. Paid: refused unless `confirm_paid: true` |
| `GET /api/assistant/example` | The recorded conversation. Calls nothing |
| `GET /api/media/{camera}` | A still or a clip from local files. Answers with a reason (`hidden`, `source_off`, `missing`) when there is none |
| `GET /api/health` | For the "server not answering" band |

The server refuses an event whose `replay_time` is earlier than the front. That is how looking back logs nothing, whatever the browser sends.

### 5.2 Front end

React and TypeScript, built with Vite, served by the server. Fonts are bundled from `@fontsource`; nothing loads from the web at run time. Styles start from `guard-screen.css`; every colour is a token.

Views: Inbox, Shift log, Site rules (tabs Rules, New rule, Wishes). The header, the bands under it and the replay bar are on every view.

### 5.3 The state function

One pure function decides what is on screen: `stateAt(model, events, t)`. It is used with `t` = the front, and with an earlier `t` when looking back. Test it more than anything else.

- **`model`** comes from the server once per session, and again after a rule change. It holds every card with its alerts, follow-ups and updates, each with its times, and for each alert its outcome under the rules that were active when it arrived.
- **`events`** are the lines of `session.jsonl`.
- **The front** is the furthest replay time reached in this session. Play, a speed change and "Next alert" move it. Looking back does not.

Outputs: the two bays of the queue with groups and order, each strip's standing, waiting time and words, the header count, the timeline marks, the notices, and for the open card everything in the panel.

### 5.4 How the guard's actions map to the existing code

| On screen | Card | Existing code called on the copy | Line in `session.jsonl` |
|---|---|---|---|
| A card appears | any | none | `displayed` |
| The guard opens a card | any | none | `opened` |
| Acknowledge | a sent alert, or a pre-alert being checked | none: acknowledging is not a decision | `acknowledged`, with the name |
| Close, "A real incident" | a sent alert (verdict `escalate`) | `review.decide(copy, id, "approve", reason, reviewer)`: writes the decision and the simulated action | `closed` |
| Close, "A false alarm" | a sent alert | `review.decide(copy, id, "dismiss", reason, reviewer)` | `closed` |
| Confirm and close | explained by records, or not confirmed by the agent | `review.decide(copy, id, "confirm", "Explanation confirmed", reviewer)` | `closed` |
| Not right, treat as an alert | the same | `review.decide(copy, id, "reopen", reason, reviewer)` | `reopened` |
| Close, after "Not right" | a reopened card | none: `decide` refuses a second decision on the same alert | `closed`, with name and reason |

- The screen asks for a reason on every close. The contract requires it, even where `decide` does not.
- A card with follow-ups (A-002 with A-005; A-001 with A-004 and A-006) is closed as one: call `decide` for each alert of the card, in order, with the same decision and reason. If `decide` refuses a follow-up, stop and ask Member 4.
- An alert that a rule explained must look explained in the copy before `decide` is called, or `confirm` and `reopen` are refused. When such an alert arrives, write one update row with `AlertStore.update` on the copy: verdict `dismiss`, `explained_by: rule`, the `rule_id`, and the rule's words with the cited record as the reason. Read `alerts.py` first to see how `all()` folds update rows; if an update cannot change the verdict, stop and ask Member 4.
- After "Not right", the card moves to the group of its kind as a sent alert, at the priority of its kind (closed zone: high; object: medium). Its waiting time starts then.

### 5.5 Rules on the replay

- A rule applies to alerts that arrive after it is switched on. An alert (a first alert or a follow-up) is matched, at its camera time, against the rules that were active then, read from `session.jsonl`. Alerts already in the inbox do not change.
- No rule matches: the recorded agent's result is shown.
- An explain rule matches: the alert is "Explained by records", source "By rule R-00x", shown at its camera time. The agent's recorded findings for that alert are not shown, because with the rule the agent is not called.
- A rule with a question for the video (R-003): the recorded result is shown, with the note that the rule's effect needs a new agent run (about $0.05, from the terminal). No button.
- `always_alert` wins over any explanation. `priority` sets the mark, never below the floor of the kind (`site_rules.PRIORITY_FLOOR`). `instruction` adds one line under the procedure line in "Your part": "Instruction from rule R-00x: ...". These three are not drawn on the canvas; build them from this paragraph.
- Site rules are off for a run without site records. The navigation item is shown off, and the view says why.
- Rules cannot be changed while looking back.

## 6. Where every value on the screen comes from

No number or sentence is typed into the front end. Each comes from a run file through the rules below.

**A card** is one line of `run_log.jsonl` (`card`, `perception_ids`, `camera`, `kinds`, `title`, `route`, `perception_time`, `guard_visible`, `agent_s`, `verdict`, `priority`, `dismissed_by`, `tools`, `follow_ups`), joined with its alerts in `alerts.jsonl` (`candidate`, `reason`, `trace`, `follows`) and their rows in `updates.jsonl` (`kind`: `perception`, `agent`, `attach`).

**When a card is on screen:**

| Alert | Appears at | As |
|---|---|---|
| Fall or fight (`shown_first`) | the camera's time, `candidate.detected_at` | High, at once. One cell: "Shown at once. The agent is adding context.", then "Shown at once. No records were checked." |
| Closed zone (`agent_first`), no rule | the camera's time | "Being checked" until `guard_visible` (or `perception_time + agent_s` when the agent explained it). Then High, Medium or Explained, in place |
| Closed zone, an explain rule matches | the camera's time | Explained by records, at once. Never "Being checked" |
| Object hint (`agent_first`) | `guard_visible` | Medium. A hint is not a pre-alert of the chain; it becomes an alert when the agent confirms it |
| Object hint the agent did not confirm | `perception_time + agent_s` | "Not confirmed by the agent", in its own group at the bottom. A person closes it |

`displayed` is logged at the time in the middle column. The guard can open a "Being checked" strip and acknowledge it. Close is off until the agent's result is in, with a line saying so.

**Waiting time** counts from the moment the alert has its priority or its explanation, to the replay time. **Overdue** appears when a sent alert is not acknowledged after its target: 60 s for a fall, 30 s for a fight, 60 s for an unattended object. A closed-zone alert has no target.

**Queue order.** Bay "Not acknowledged", in groups: People at risk (falls, fights), Closed zones, Objects, then Explained by records and Not confirmed by the agent. Inside a group: longest waiting first; "Being checked" strips last. A second object alert on a camera that still has an open object card hangs directly under that card, with "Again on this camera, 1 min 40 s later." The screen never says "same object". Bay "Acknowledged, not closed" below. The header count is the number of strips in the first bay; the line beside it counts them by standing ("5 high, 1 medium, 1 explained by records", and "1 being checked" when there is one).

**Second line of a strip** ("What the camera saw"):

1. Explained by records: "By rule R-00x." (a link to the rule) or "By the agent's check.", then the count line if the card has several alerts.
2. Several alerts on the card: "2 camera alerts, the last at 13:53:09." first.
3. Then the camera's own sentence: `perception.summary` (else `sentence`) of the card's latest alert, cleaned (below). When the camera's person check is `not_confirmed`: "Movement in the zone. The camera's person check did not confirm a person."
4. Two lines at most, then an ellipsis. The full text is in the panel.

**The cleaner** for camera sentences, a small tested function: replace "forbidden zone Z1", "zone Z1" and "Z1" with "the closed zone"; remove " at t3", " at timestamp t3", " in t2 and t3", and " across all three timeframes" and its variants (timestamps, time frames, time steps, time points, frames). If a code like `t3` or `Z1` is still there afterwards, show no sentence. Use the real sentences of both runs as test cases.

**The three check cells**, from the alert's `trace`, with the mark and the word:

| Cell | found (tick) | checked, nothing found (cross) | not checked (ring) | nothing to check (dash) |
|---|---|---|---|---|
| Roster | "Listed": a row whose zones include the camera's area | "No entry" | the tool was not called | "No roster": the run has no site records |
| Badge log | the badge id, for example "B-1107" | "No badge" | the tool was not called | "No door": the camera has no door in the index |
| Video | "Vehicle", "Person" or "Object there", from the first `real` event of `ask_video` or `second_look` | "Nothing seen"; for an object hint "Object gone" | the tool was not called | none |

For an alert a rule explained, the cells show what the rule read; "What was checked" adds the rule's own row (for a time rule: "Time, In the window", with the tester's sentence). The strip and "What was checked" always use the same mark and word.

**Your part.** The procedure line is `agentlab.actions.proposed_action(kind, zone)`, led by the procedure number on the demo site (closed zone 2, person down 3, unattended object 7, fight 8, from `context/real/procedures.md`) or by "What to do." on a run without site records.

**Lifeline** (three steps at the top of the panel):

- Fall or fight: "Camera first saw it" (`first_seen`), "On your screen, 13 s later, before any check" (`detected_at`), "Agent added context, 2.8 s later".
- Closed zone: "Camera first saw it", **"Shown to you as a pre-alert, 13 s later"** (`detected_at`), then "High after the agent's check, 17.3 s later", or "Explained by the agent, 5 s later", or for a rule "Explained by rule R-001 at once, no agent call". The canvas artboards still show the earlier wording ("Sent to the agent", "On your screen"); for closed-zone alerts build this wording.
- Object: "Camera first saw it", "Sent to the agent, 40 s later", "On your screen, 12.7 s later".

**Log of this alert**, a time rail, one entry per event, each led by its kind in bold: Camera first saw it; Pre-alert (`detected_at`); Label (the camera's person check, when it has one); Alert shown, or Explained; Follow-up pre-alert and Follow-up shown; Second camera alert joined (`attach`); Agent added context; Camera update (one entry each up to five, else "29 camera updates until 13:55:04" with the last sentence); Opened, Acknowledged, Closed (from `session.jsonl`). The last entry, hollow, says what has not happened yet.

**Nearby.** Other cards on the same camera or on a neighbouring camera (the camera's neighbours in the site index), whose camera time is within 10 minutes of this card's. One line each: the gap between the two camera times, "this camera" or "next camera", the card, its standing, a link. Then "This camera's last report: 13:55:04." With none: "Nothing else on this camera in the last 10 minutes." The screen gives the gap and the place only.

**Timeline.** One mark per card at the time it got its priority or its explanation: triangle (high), diamond (medium), ring (explained or not confirmed). A "Being checked" card has a hollow triangle at its camera time until then. The next card ahead of the front is a dashed triangle. Marks closer than 14 px fan out. Unfolded: one lane per camera, a bar from the card's first appearance to its last update, the analysis state at the right.

**Checks against the canvas.** With the starter rules, at 13:59:55, the first bay holds 7 strips: A-008 (3 min 10 s, Overdue), A-010 (2 s), A-002 (8 min 15 s), A-003 (8 min 12 s), A-007 (5 min 5 s), A-009 (13 s), A-001 (explained by rule R-001, 9 min 44 s); the summary reads "5 high, 1 medium, 1 explained by records". At 13:51:30, A-002 is "Being checked" (camera 13:51:23, High at 13:51:40). With R-004 on from the start, A-003 and A-007 are explained by rule R-004 since 13:51:32 and 13:54:43. On the never-seen run at 12:03:30 there are 17 strips: 1 high, 15 medium, 1 not confirmed by the agent. Make these four moments unit tests of `stateAt`.

## 7. Screens and states

Each line names the artboard in `artboards/`. Build every state listed.

**Every view**

- Header: site name and date line; Inbox (with the count), Shift log, Site rules; "Replay, not live"; the run (a menu when two runs are listed, plain text with one); the clock; "On shift" with the name; switches Images and Sound; Light and Dark. Light is the default. The header and the replay bar are dark in both themes. The theme, the two switches and the fold of the replay bar are remembered in the browser.
- Bands directly under the header: a new high alert; looking back; camera status; the server not answering. See `Inbox-Light`, `Looking-Back`, `Camera-Status`, `Rules-States`, `Guard-States`.
- The new-alert band (`role="alert"`) fires when an alert becomes High, not at a pre-alert. It never takes over the open alert. "Open A-010" opens the card; "Hide this notice" hides the band until the next new high alert. With several it reads "2 new high alerts" and names the newest. One short tone plays with it unless Sound is off; a browser plays sound only after a first click, and "Start the shift" is that click.
- Replay bar: Pause or Play, speed (1, 4, 16 times), Next alert, the tape, Show cameras, Reset session (asks first). Folded to one line by default (`Inbox-Light`); unfolded to camera lanes (`Inbox-Dark`, `Quiet`), where "Previous alert" is added.
- Moving in time: "Next alert" moves the front to the next card's first appearance. A click on the tape ahead of the front moves the front there. A click on a mark behind the front, a drag back, or "Previous alert" looks back and leaves the front where it is. While looking back, the first control of the bar is "Return to the front".
- "Who is on shift?" is asked once when a session starts (`Guard-States`). The name is written with every acknowledge, close and rule change.
- Structure for assistive technology: `header`, `nav`, `main`, `footer`. One `h1` per view (on the Inbox it is "Inbox", kept for screen readers only); the open alert's title is an `h2` and the panel's sections are `h3`. A strip is a list item whose title is the button that opens it, stretched over the whole strip; a rule link inside a strip stays a separate link. The open strip is `aria-current`. Each check cell carries its label ("Roster", "Badge log", "Video") and the meaning of its mark as text. Images and Sound are switches; Light and Dark are pressed buttons. Looking back and camera status are `role="status"`. A dialog takes the focus, keeps it, and gives it back to its trigger.

**Inbox and alert panel**

| Artboard | Shows |
|---|---|
| `Inbox-Light`, `Inbox-Dark` | The inbox with A-009 open; both themes; both states of the replay bar |
| `Alert-Fall` | A fall: shown at once, the agent's context afterwards, the target |
| `Alert-FollowUps` | One card with a follow-up and 29 updates in order; Nearby; "Suggest a rule" |
| `Alert-Explained-Rule`, `Alert-Explained-Agent` | Explained by records, by rule R-001 and by the agent; "Confirm and close", "Not right, treat as an alert" |
| `Alert-Close` | Acknowledged; the close form; the report draft |
| `Looking-Back` | Looking back: the band, the two flags on the tape, actions off |
| `Quiet` | No alerts |
| `Camera-Status` | A camera degraded and one not judged, from `status.json` |
| `Second-Run` | The never-seen run: a fight past its target, objects raised again on a camera, "Not confirmed by the agent", site rules off |
| `Inbox-After-Rule` | The inbox after R-004 and a reset: two alerts now explained by the rule |
| `Guard-States` | The other states: the name prompt, the run menu, two new alerts with sound off, the four image states, strips (being checked, agent adding context, agent did not answer, acknowledged), reset session, the report after a draft and after a failed call |

- **Close form.** "What was it?": "A real incident" or "A false alarm". A reason from a short list, an optional note, the name on shift. One decision per alert; it cannot be changed afterwards. With an open card on the same camera raised again, offer "Close A-008 with the same reason".
  - Reasons for a real incident: "Guard sent, handled on site", "Emergency services called", "Passed to the supervisor", "Other, see the note".
  - Reasons for a false alarm: "Checked: nothing there", "Checked: authorised person or owner", "Camera mistake", "Other, see the note".
  - "Other" requires the note. "Not right, treat as an alert" asks for a reason in the guard's own words.
- **Report.** The default is the facts alone, from `collect_facts`, laid out as `context/report_template.md`. "Draft the report" is optional, only for "A real incident", and marked as a model call of about 1 cent. Before the alert is closed it calls `write_report` with `force=True`; keep the returned draft in the session folder and, at close, render it again with `render_markdown` so the decision and the action are filled in, without a second call. Show the checker's result under "Checks". A false alarm has no report.
- **"Suggest a rule"** is offered on a closed-zone alert that no rule explained. It opens New rule with the alert's camera, kind and time filled in and saves a draft. Never offered for a fall, a fight or an object.
- **Images.** The built screen shows the real still and clip from local files, with the credit line of the camera's source. The Images switch hides them. A source that is off, or a file that is not on the machine, gives a labelled placeholder and the rest of the card still works. A fresh clone has no videos and must run this way.
- **Keys.** A acknowledges, C closes or confirms, N is "Not right", only when the focus is not in a field.

**Shift log** (`Shift-Log`): this session, newest first, from `session.jsonl` and the run: alerts shown, explained, follow-ups, opened, acknowledged, closed, every rule change with the name on shift, and the session start with the list of active rules. Filters: All, Alerts, Your actions, Rule changes, Cameras. Camera updates stay in each card's own log.

**Site rules**

| Artboard | Shows |
|---|---|
| `Rules-List` | The rules in plain words (`describe()`), status, what each does on this recording, the before-and-after table, what a rule can do, the fixed limit, "Reset to starter rules" |
| `Rule-Open` | One rule: plain words, the records it reads, its test result with each alert as a link, Edit, Switch off, Drop |
| `Rule-Edit` | A rule in the form. The active version stays in force until the edited one is switched on |
| `NewRule-1-Describe` | Step 1: the form (no model), or the conversation box (a model call, about half a cent), and the recorded example |
| `NewRule-2-Draft` | Step 2: the draft in plain words, every field editable, the result of `check_rule` |
| `NewRule-3-Test` | Step 3: the tester's result, with its warning when the rule explains alerts that reached the guard |
| `NewRule-4-SwitchOn` | Step 4: a tick is required when the test warned; "applies to alerts that arrive after it is switched on"; "Reset session and replay" |
| `Rules-Wishes` | The empty wishes list |
| `Rules-States` | The other states: server not answering, test running, model call running, model call failed, save failed, a rule refused by the check, a rule with a video question, a rule that matches nothing, while looking back, a run without site records, reset and drop asked first |

- A rule is `draft`, `active` or `off`. An edit of an active rule stays in the form until it is tested and switched on; only then is the rule replaced in the working copy.
- The assistant only writes drafts. A request the cameras cannot serve is kept as a wish in the rule file and listed under Wishes; a wish is never a rule.

Real numbers to reproduce with the tester: the starter file on the base run explains 3 alerts (A-001, A-004, A-006, all by R-001) and saves 3 agent calls; R-002 and R-003 match nothing. A car-park rule (area Car park, Sunday 13:00 to 15:00, explain) is allowed by the check, explains A-003 and A-007, and the tester warns: "It explains 2 alerts that the recorded run sent to the guard: A-003, A-007." With it, alerts sent to the guard go from 8 to 6.

## 8. Exact colours, type and sizes

**Colours.** Light is the default theme.

| Token | Light | Dark | Used for |
|---|---|---|---|
| `page` | `#C9CED3` | `#1E2327` | Page ground behind the queue and the panels. |
| `page-text` | `#14181B` | `#EEF1F3` | Headings and counts written straight on page. |
| `on-page` | `#2C343B` | `#B7C0C8` | Secondary text on page: group names, column heads, the legend. |
| `strip` | `#FBFBFA` | `#272D32` | Ground of an alert strip, a rule card or a log row. |
| `strip-sel` | `#FFFFFF` | `#343C43` | Ground of the strip that is open in the panel, and of form fields. |
| `strip-edge` | `#5F6870` | `#7E8994` | 1px edge of strips, cards and fields. 3:1 or more on page and on strip. |
| `cell-line` | `#C3C9CE` | `#4C5660` | Hairline between the fixed fields of a strip. Decoration only. |
| `panel` | `#FBFBFA` | `#272D32` | Ground of the alert panel and of the rules panels. |
| `inset` | `#E6E9EC` | `#1E2327` | Quiet boxes inside a panel: the lifeline, a quoted record, a fixed limit. |
| `text` | `#14181B` | `#EEF1F3` | Body text on strip, panel and inset. |
| `sub` | `#39424A` | `#B7C0C8` | Secondary text on strip, panel and inset. 4.5:1 or more on each. |
| `rule` | `#C3C9CE` | `#4C5660` | Hairline between rows inside a panel. Decoration only. |
| `high` | `#B3261E` | `#D0342A` | High priority: the priority cell, the tag, the new-alert notice. White text on it. Never used for anything else. |
| `high-edge` | `#B3261E` | `#FF9C8A` | Inner edge of a high cell, so it stands off a dark ground. |
| `medium` | `#F2B01E` | `#F2B01E` | Medium priority: the priority cell and the tag. Dark text on it. Never used for anything else. |
| `med-text` | `#14181B` | `#14181B` | Text and diamond on medium. |
| `med-edge` | `#14181B` | `#F2B01E` | Inner edge of a medium cell on a light ground. |
| `btn-bg` | `#14181B` | `#EEF1F3` | Ground of the main button. |
| `btn-text` | `#FFFFFF` | `#14181B` | Text on the main button. |
| `btn-edge` | `#14181B` | `#B7C0C8` | 2px edge of every button on a panel. |
| `focus` | `#1D4F91` | `#9CC8FF` | 3px keyboard focus ring. |
| `halo` | `#FFFFFF` | `#14181B` | 5px halo behind the focus ring, so the ring shows on any ground. |
| `ph-bg` | `#C4C9CE` | `#3A4249` | Ground of a camera image placeholder. |
| `ph-edge` | `#3A434B` | `#B7C0C8` | Dashed edge of a camera image placeholder. |
| `link` | `#1D4F91` | `#9CC8FF` | Links on strip and panel. Always underlined. |
| `sel` | `#14181B` | `#EEF1F3` | 3px edge of the open strip and of the alert panel: one shape joins the two. |
| `dash` | `#39424A` | `#B7C0C8` | Dashed edge of a strip that is explained by records or not confirmed by the agent. |
| `frame` | `#22282D` | `#14181B` | Header and replay bar. Dark in both themes, so the room's frame does not flip. |
| `frame-line` | `#4A545D` | `#3A4249` | Hairlines inside the frame. |
| `frame-text` | `#F3F5F6` | `#F3F5F6` | Text and marks on frame. |
| `frame-sub` | `#C9D0D6` | `#C9D0D6` | Secondary text on frame. |
| `frame-edge` | `#A9B2BA` | `#A9B2BA` | 1px edge of buttons on frame. |
| `lane-bar` | `#7E8994` | `#7E8994` | How long a card stayed active, drawn on a camera lane. |
| `mark-high` | `#E5484D` | `#E5484D` | High mark on the timeline, lighter than high so it holds 3:1 on frame. |
| `mark-high-edge` | `#FFB3A7` | `#FFB3A7` | Edge of the high mark on the timeline. |

`high` and `medium` mean priority and are used for nothing else. Warnings, notes, status tags and "Being checked" carry no colour: a solid or dashed edge, a mark and the words.

**Type.** Barlow (400, 500, 600, 700) for everything a person reads. Barlow Semi Condensed (400, 500, 600, 700) for strips, times and the timeline. Tabular figures for every time and count. No monospace. No capitals for labels. Nothing smaller than 12.5 px.

| Style | Family | Size | Weight | Line height | Used for |
|---|---|---|---|---|---|
| `alert-title` | Barlow | 32px | 700 | 1.2 | The title of the open alert, or the view's name. |
| `queue-title` | Barlow | 19px | 700 | 1.3 | Heads of the two bays of the queue. |
| `section` | Barlow | 17px | 700 | 1.3 | Section heads inside a panel. |
| `body` | Barlow | 15px | 400 | 1.4 | Everything a person reads in a panel. |
| `body-strong` | Barlow | 15px | 600 | 1.4 | Lead words, labels of fields, button text at 16px. |
| `procedure` | Barlow | 16px | 400 | 1.35 | The procedure line of Your part. |
| `small` | Barlow | 13.5px | 400 | 1.35 | Second lines, captions, the legend. Nothing on the screen is smaller than 12.5px. |
| `strip-title` | Barlow Semi Condensed | 16px | 600 | 1.3 | Title of an alert strip. |
| `strip-cell` | Barlow Semi Condensed | 13.5px | 400 | 1.35 | Fixed fields of a strip, column heads, the timeline. |
| `waiting` | Barlow Semi Condensed | 15px | 700 | 1.3 | The waiting time, the bold figure of a strip. Tabular figures. |
| `clock` | Barlow Semi Condensed | 30px | 600 | 1 | The replay clock in the header. Tabular figures. |

**Spacing, radius, sizes**

| Token | Value | Used for |
|---|---|---|
| `space-1` | 4px | Between a mark and its word. |
| `space-2` | 6px | Between strips, and inside a strip cell. |
| `space-3` | 8px | Between buttons in a row. |
| `space-4` | 12px | Inside a notice or a small box. |
| `space-5` | 16px | Between sections of a panel; page padding top and bottom. |
| `space-6` | 24px | Page padding left and right; panel padding. |
| `radius-tag` | 2px | Priority tags and the Overdue label. |
| `radius-box` | 3px | Strips, panels, buttons and fields. The only radius on anything a person can press. |
| `target-min` | 44px | Smallest height of anything a person can press. |
| `strip-min` | 66px | Smallest height of an alert strip. |
| `edge-open` | 3px | Edge of the open strip and of the alert panel. |
| `edge-button` | 2px | Edge of buttons and of the Your part box. |
| `queue-width` | 880px | Width of the queue at 1340px and wider. Below that the queue and the panel stack. |

**Layout**

- 1340 px and wider: the queue (880 px) on the left, the alert panel on the right, the frame above and below; the window does not scroll, the queue and the panel scroll inside. At 1920 by 1080 the inbox with A-009 open fits without any scrolling.
- Below 1340 px: the queue and the panel stack and the page scrolls.
- Below 1560 px: the panel's two columns become one.
- Below 800 px of queue width: a strip becomes a card (priority, title and id, waiting, camera, then the three checks with their labels).
- Below 1000 px: the transport controls of the unfolded bar sit in one wrapping row. The timeline's hour labels thin out below 640 px of tape width.
- Edges: 1 px for a strip, 2 px for a button and "Your part", 3 px for the open strip and the panel. Dashed means "not a live alert": explained, not confirmed by the agent, a draft, a control that is off.
- Focus: a 3 px ring in `focus`, 2 px away, with a 5 px halo in `halo`.
- Motion: none. The clock ticks, the tape advances, a strip changes in place.

## 9. Order of work

Each step ends with its tests passing and the no-overlap test green on everything built so far.

1. Scaffold: `screen/`, the settings file, `GET /api/health`, the front end with bundled fonts and `guard-screen.css`, the header and the replay bar as a shell. Set up the no-overlap test now.
2. The run model and `stateAt`, with the four moments of section 6 as tests.
3. Inbox: bays, groups, strips, the clock, play, pause, speed, next alert, the folded tape.
4. The alert panel for the four kinds; images with their fail-safe.
5. The session: the name on shift, `displayed`, `opened`, Acknowledge, the "Acknowledged, not closed" bay.
6. The close form, the mapping of 5.4, the report facts. Then the optional report draft, with a fake writer in tests.
7. Looking back and the front; Reset session.
8. The shift log; the new-alert band on every view; the sound and its switch.
9. Camera status, with a test fixture.
10. Site rules: the list, one rule, the test; the form; New rule in four steps; switch on, switch off, drop; the working copy and its reset; rule changes in the shift log; rules applied on arrival; "Suggest a rule".
11. The assistant's conversation, with a fake in tests. Ask Member 4 before the first live call.
12. The second run: the run menu, one session per run, site rules off.
13. The dark theme and the unfolded camera lanes; a polish pass against the artboards; the full test run; a README section with the exact commands to start the screen.

## 10. Acceptance checks

**The contract**

1. For every card of both runs whose first alert is a fall, a fight or a closed-zone alert, one `displayed` line exists with `replay_time` equal to that alert's `candidate.detected_at`, and the strip is on screen at that replay time whatever `perception.verification` is (confirmed, not confirmed, or none). A follow-up appears in its card's log at its own camera time. An object hint is displayed at `guard_visible`.
2. Acknowledge never ends an incident: an acknowledged card is in "Acknowledged, not closed" until a `closed` line with a name and a reason exists. The Close button is disabled without both.
3. An alert whose camera label is `not_confirmed` (A-002, A-003) and a hint the agent did not confirm (A-011 of the never-seen run) are in the queue until a person closes them.
4. In the log of A-002, pre-alert, label, alert, follow-up, update, opened, acknowledged and closed are separate entries with their own times.
5. Opening a card writes `opened` once per opening, with the replay time; `displayed` is written once per card.
6. With the camera-status fixture, the band and the hatched lane appear and the queue is unchanged. With the real `status.json` files there is no band.

**The agent layer**

7. No screen action and no rule can make a fall, a fight or an unattended object disappear or lose priority. `check_rule` refuses such a rule and the form shows its message.
8. Every explained alert is in the first bay, marked, with its source, until a person answers it. There is no separate list.
9. A rule never closes or hides an alert: after any rule change the number of cards on screen at a given replay time is the same.

**Decided for the build**

10. The recorded run folder is byte-identical before and after a session (compare hashes in a test).
11. `site_rules.real.yaml` is never written. "Reset to starter rules" restores the working copy.
12. A rule switched on at replay time T changes only alerts whose camera time is after T. After "Reset session and replay" it applies from the start, and the first shift-log entry lists it.
13. Looking back: no line is added to `session.jsonl`, Acknowledge, Close and rule editing are off, and "Return to the front" restores the screen exactly. The front never moves backwards.
14. `session.jsonl` is append-only and in replay-time order.
15. Waiting times and "Overdue" match section 6 at the four test moments.
16. With no video files on the machine, and with a source switched off, every view still works and shows labelled placeholders.
17. No request leaves the machine while the guard views run. The only outside calls are the two model calls, each behind `confirm_paid`.
18. The key is in no response of the server and in no file the browser loads.
19. Every rule change appears in the shift log with the name on shift.
20. The built views match the artboards: same words, same order, same tokens.

## 11. Tests

- **Python, with pytest**, in `screen/tests/`: the settings file; session copy, reset, and the untouched run folder; the mapping of 5.4 against a copy, including the refusals (`decide` twice, `reopen` without a reason); the update row for a rule-explained alert; rules on arrival; the cleaner with the real sentences; the media fail-safe; `confirm_paid`. Fake the report writer (`writer=`) and the assistant, as the existing tests do.
- **Front end, with Vitest:** `stateAt` at the four moments and at the edges (a card at its first second, "Being checked" to High, a target at 59 s and 61 s, looking back before and after an acknowledge, a rule switched on mid-run).
- **In the browser, with Playwright:**
  - **No overlap, on every screen and every state of section 7:** at widths 320, 360, 390, 414, 480, 540, 600, 768, 820, 1024, 1180, 1280, 1366, 1440, 1536, 1680, 1920 and 2560 px, at heights 1080 and 800, in both themes. Zero text drawn over other text or over an icon, zero text cut by a clipping box (a box that scrolls is not a fault), zero text past the right edge, no sideways scroll of the page. An ellipsis is allowed only on the second line of a strip. An open menu or dialog is checked as its own layer. Run it also with long content: the longest title and sentence of both runs, a 60-character name on shift, 30 strips in the queue. The logic is in `checks/no_overlap_check.py`; text kept for screen readers only is skipped. This test must fail the build.
  - **Accessibility:** `@axe-core/playwright` on every view in both themes with no violation; the contrast of every text and ground pair (4.5:1, or 3:1 for 24 px text, edges and marks); a keyboard-only pass through acknowledge, close, a rule test and a switch-on; focus moves into a dialog and back to its trigger. The design was checked with the A11y Enforcer skill (0 errors on all artboards, all 74 token pairs passing); run its scan on the built markup if the skill is available.
  - **The camera-status fixture**, the two runs, the two themes, the folded and unfolded bar.
  - **Nothing from the web:** block all outside requests and load every view.

## 12. Decisions already taken

So that the session does not reopen them:

- The direction is a strip board: light by default, a dark theme as a switch, the frame dark in both.
- The timeline is the bottom bar, folded to one line by default.
- "Your part" holds the guard's steps. Acknowledge is optional; the contract allows closing from open.
- Explained alerts are separate strips at the bottom of the first bay.
- "Nearby" is text lines: gap and place, never a verdict.
- New rule is its own four-step path, and live.
- One base run; rules applied on top in code; a rule applies to alerts that arrive after it is switched on.
- Guard actions are saved; the session folder is a working copy of the run folder.
- Looking back is free; acting happens only at the front.
- The report keeps facts as the default; the model text is optional.
- People at risk sort first. Waiting time is the bold figure. "Not checked" and "nothing to check" are different marks.
- A closed-zone pre-alert is shown at the camera's time as "Being checked" (rule 1). Object hints are not.
- "Not confirmed by the agent" says who decided; "not confirmed" alone is the camera chain's own label.

## 13. To settle with Member 4 at the start of the session

1. The new dependencies of section 2, and the Node version on the Mac.
2. The camera-to-source mapping and the credit line of each footage source.
3. Whether `AlertStore.update` may carry a rule's explanation on the copy (5.4), after reading `alerts.py`.
4. Whether closing a card decides its follow-up alerts with the same decision (5.4).
5. The port, and the exact commands for the README.
