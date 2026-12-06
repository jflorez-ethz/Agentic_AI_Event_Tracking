# Guard screen: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development to build this plan step by step. Steps use checkbox (`- [ ]`) syntax for tracking. In this build the implementer of a step does not commit: the main session reviews the diff and makes the one commit of the step.

**Goal:** A screen for a control-room guard that replays one recorded run on a clock, lets a person acknowledge and close alerts, and lets a person write, test and switch on site rules.

**Architecture:** A small Python server (FastAPI, bound to `127.0.0.1`) reads the recorded run files, builds one "run model" per session and calls the existing modules as they are. A React front end draws the screen from one pure function, `stateAt(model, events, t)`. Guard actions are appended to a session log; decisions are written to a working copy of the run folder, never to the recorded run.

**Tech stack:** Python 3.15 with FastAPI and uvicorn; Node 26 with Vite, React, TypeScript, Vitest, Playwright, `@axe-core/playwright`, `@fontsource/barlow`, `@fontsource/barlow-semi-condensed`.

**Spec:** `screen/design/guard-screen-build-brief.md` (the brief) and `screen/design/build-notes.md` (the notes; where the two differ, the notes win). The artboards in `screen/design/artboards/` are the reference for markup, words and layout.

## Global constraints

- Branch `guard-screen` from `agent-integration` at `fcad25a`. No push.
- All new code is in `cctv-playground/screen/`. Outside it, only these may change: a section added to `README.md`, lines added to `.gitignore`, a new `requirements-screen.txt`, files under `docs/`.
- No existing Python module, test or prompt changes. `.venv/bin/python -m pytest tests -q` gives **723 passed** at every commit.
- No paid model call. Tests never call a model: a test module that can reach an agent sets `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False`. Never read or print `.env`.
- Never commit videos, frames, keys, `runs/`, `site_real/`, `never_seen/` or `node_modules`. `../../perception-prototype` is read-only. Nothing is written outside `cctv-playground/`.
- One commit per step of section 9 of the brief, named `screen step N: <what>`. No AI credit and no co-author line.
- No team member's name in any file: write Member 1 to Member 5.
- Plain English in everything a person reads: short sentences, no jargon.
- The server binds to `127.0.0.1` only and never sends the key or an absolute path to the browser.
- The built screen matches the artboards: same words, same order, same tokens. Every colour is a token of `guard-screen.css`. No number or sentence about an alert is typed into the front end: each comes from a run file through the rules of section 6 of the brief.
- Tests use the sample under `screen/sample/` only, never `runs/`, `site_real/` or `never_seen/`.
- The fast test set runs after every step. The full no-overlap matrix runs at the end of steps 3, 10 and 13. Both fail on a fault.

## Review focus

Inputs the brief implies and no listed check exercises. Each has a test in the step named.

1. A follow-up alert arrives after its card was closed (A-004 after the guard confirmed A-001). The card must come back into the queue; nothing may arrive unseen. Test in step 2 (`stateAt`), and in step 6 (the second close decides only the new alert).
2. The browser sends an action with a replay time behind the front, or a rule change while looking back. The server refuses it and adds no line. Test in step 5 and step 7.
3. A run folder or a media file is missing on a fresh clone. Every view still loads from the sample, and images show labelled placeholders. Test in step 1 (settings fall back) and step 4 (media).
4. A camera sentence still holds a code such as `t3` or `Z1` after cleaning. No sentence is shown. Test in step 2 (the cleaner, on every real sentence of both runs).
5. A request names a card, a rule, a run or a camera that does not exist, or a path with `..`. The server answers with a plain error and reads no file outside the run. Test in step 4 (media) and step 5 (events).

## File structure

```
screen/
  __init__.py
  settings.yaml                 runs, footage sources, targets, port
  design/                       the hand-off folder, as received
  sample/<run id>/run/          text files of the run (no evidence/), paths cut to file names
  sample/<run id>/index.json    the site index without labels
  sample/assistant-example.json the recorded conversation, turns only
  tools/make_sample.py          rebuilds the sample from the live folders
  server/
    __main__.py                 python -m screen.server
    app.py                      create_app(settings, ...): every route
    config.py                   settings file, live folder or sample
    runfiles.py                 one recorded run and its site, read once
    cleaner.py                  camera sentences
    checks.py                   the three check cells and "What was checked"
    rules.py                    working copy, rules over time, rules on arrival, tester as JSON
    model.py                    the run model sent to the browser
    session.py                  session folder, session.jsonl, the front
    actions.py                  the mapping of section 5.4
    report.py, assistant.py     the two paid paths, each behind confirm_paid
    media.py, status.py         images with their fail-safe; camera status
  tests/                        pytest: test_screen_*.py, conftest.py, fixtures/
  web/
    package.json, vite.config.ts, playwright.config.ts, index.html
    src/main.tsx, App.tsx, api.ts
    src/styles/guard-screen.css (copy of the design file), app.css (additions, tokens only)
    src/state/types.ts, time.ts, stateAt.ts, panel.ts, words.ts, fixtures/*.json, *.test.ts
    src/replay/useReplay.ts
    src/frame/ (Header, Bands, ReplayBar, Tape, Lanes)
    src/inbox/ (Queue, Strip, Panel and its sections, CloseForm, Report)
    src/log/ShiftLog.tsx
    src/rules/ (RulesList, RuleOpen, RuleForm, NewRule, Wishes, Assistant)
    src/ui/ (Icon, Dialog, Menu)
    tests/ (Playwright: overlap.ts, states.ts, no-overlap.spec.ts, a11y.spec.ts, flows.spec.ts, offline.spec.ts)
```

## Contracts shared by all steps

### Times

- In the run model every time is a whole number of seconds since the run start (`run.start`, ISO). A time with a fraction is cut down to the second, except the time the agent's context reaches a shown-first alert, which is rounded up (see Decisions).
- In `session.jsonl` and in the API, `replay_time` and `front` are ISO site times to the second, for example `2018-03-11T13:59:55`.
- `src/state/time.ts`: `clock(model, s) -> "13:59:55"`, `toS(model, iso) -> number`, `toIso(model, s) -> string`, `span(s) -> "3 min 10 s" | "9 min" | "2 s"`, `spanTenths(17.34) -> "17.3 s"` (one decimal, `.0` dropped).

### The run model (`GET /api/session` → `model`)

```ts
type Mark = "found" | "nothing" | "not_checked" | "none";      // tick, cross, ring, dash
type Standing = "high" | "medium" | "low" | "explained" | "not_confirmed";
interface Check { label: string; mark: Mark; word: string; note: string }
interface Alert {
  id: string; follow_up: boolean; kind: string; title: string; hint: boolean;
  first_seen: number; detected_at: number; piece_s: number | null;
  person_check: "confirmed" | "not_confirmed" | "unverified" | null;
  sentence: string | null;                 // for the strip: the camera's summary, cleaned; null when a code is left
  saw: string | null;                      // for the panel: what the camera saw in that piece
  path: "shown" | "agent" | "hint" | "rule"; // shown at once; checked by the agent first; object hint; explained by a rule
  standing: Standing; resolved_at: number;   // what it becomes, and when
  agent: { s: number; tools: string[]; failed: boolean; context_at: number | null } | null;
  rule: { id: string; name: string; words: string; cited: string; reads: string } | null;
  marks: { always_alert: { id: string; name: string } | null;
           priority: { id: string; from: string; to: string } | null;
           instruction: { id: string; text: string } | null;
           look: { id: string; name: string } | null };
  checks: Check[];                          // Roster, Badge log, Video, in this order
  extra_checks: Check[];                    // a rule's own row, for example Time
  checked_intro: string | null;
  video: { tool: "ask_video" | "second_look"; from: number | null; to: number | null; text: string } | null;
}
interface Card {
  id: string; camera: string; area: string; group: "risk" | "zone" | "object";
  appears_at: number; target_s: number | null;
  procedure: { lead: string; text: string };
  alerts: Alert[];                           // the card's own alert, then its follow-ups
  attached: { at: number; sentence: string | null }[];
  updates: { at: number; sentence: string | null; report: boolean }[];  // report: the camera's answer, not only a new piece
  media: { still: { at: number; ok: boolean; reason: string | null };
           clip: { from: number; to: number | null; ok: boolean; reason: string | null };
           credit: string | null };
}
interface Camera { id: string; area: string; doors: string[]; neighbors: string[];
                   degraded: [number, number][]; not_judged: [number, number][] }
interface RunModel {
  run: { id: string; name: string; line: string; start: string; duration_s: number;
         site_records: boolean; rules_on: boolean };
  targets_s: Record<string, number>; nearby_window_s: number;
  cameras: Camera[]; cards: Card[];
}
```

### Session events (one JSON line each in `session.jsonl`)

Every line: `type`, `replay_time`, `wall_time`, `by`. Then:

| type | fields |
|---|---|
| `session_start` | `run`, `rules: [{id, name, rule}]` (the active rules, each whole) |
| `displayed` | `card` |
| `opened`, `acknowledged` | `card` |
| `closed` | `card`, `alerts`, `what` (`real`, `false_alarm`, `confirm`), `reason`, `note`, `decisions: [{alert, decision, audit_ts}]` |
| `reopened` | `card`, `alerts`, `reason`, `decisions` |
| `rule_created`, `rule_edited`, `rule_switched_on` | `rule_id`, `name`, `rule` (whole), `from_alert` when it has one |
| `rule_switched_off`, `rule_dropped` | `rule_id`, `name` |
| `rules_reset` | `rules: [{id, name, rule}]` |
| `report_drafted` | `card`, `flags` |
| `on_shift_changed` | `name`, `was` |

The rules active at a replay time T are read from these lines alone: `session_start` and `rules_reset` set the list; `rule_switched_on` adds or replaces one; `rule_edited` replaces one that is active; `rule_switched_off` and `rule_dropped` remove one. A change at T applies to alerts whose camera time is after T.

### API

Bodies and answers are JSON. An error is `{"error": "<plain words>"}` with a 4xx or 5xx code. `run` is a run id of the settings file.

| Call | Body or query | Answer |
|---|---|---|
| `GET /api/health` | | `{"ok": true}` |
| `GET /api/settings` | | `{runs: [{id, name, line, cameras, cards, minutes, rules_on, default}], sources, start_command}` |
| `GET /api/session` | `run` | `{run, started, on_shift, front, events, model}` |
| `POST /api/session/start` | `{run, name}` | the session |
| `POST /api/session/reset` | `{run}` | the session, new, same name |
| `POST /api/session/on-shift` | `{run, name, replay_time}` | `{on_shift, front, events}` (new lines only) |
| `POST /api/session/front` | `{run, replay_time}` | `{front, events}`: writes the `displayed` lines that are due |
| `POST /api/events` | `{run, type, card, replay_time}` (`opened`, `acknowledged`) | `{front, events}` |
| `POST /api/cards/{id}/close` | `{run, what, reason, note, replay_time}` (`what`: `real`, `false_alarm`, `confirm`, `not_right`) | `{front, events, report}` |
| `GET /api/cards/{id}/report-facts` | `run` | the facts laid out as the report template |
| `POST /api/cards/{id}/report-draft` | `{run, confirm_paid}` | the draft and the checker's flags |
| `GET /api/rules` | `run` | `{rules_on, why_off, rules: [{rule, plain, test}], wishes, before, after, alerts, names}` |
| `POST /api/rules/check` | `{run, rule}` | `{ok, problems, rule, plain}` |
| `POST /api/rules/test` | `{run, rule}` or `{run, only}` | the tester's report |
| `POST /api/rules/save` | `{run, rule, replay_time, from_alert}` | the rules, and the new events |
| `DELETE /api/rules/{id}` | `run`, `replay_time` | the rules, and the new events |
| `POST /api/rules/reset` | `{run, replay_time}` | the rules, and the new events |
| `POST /api/rules/wish` | `{run, text, needs}` | the rules |
| `POST /api/assistant/turn` | `{run, text, confirm_paid}` | `{reply, proposals, wishes, cost_usd}` |
| `GET /api/assistant/example` | | `{started, model, turns, requests, cost_usd}` |
| `GET /api/media/{camera}` | `run`, `card`, `kind` (`still`, `clip`) | the file, or 404 with `{reason}` |

### Addresses and test aids in the front end

- Views by hash: `#/inbox`, `#/log`, `#/rules`, `#/rules/R-001`, `#/rules/R-001/edit`, `#/rules/new/1` to `/4`, `#/rules/wishes`.
- Query aids, used by the Playwright tests and for demos: `run=<id>`, `t=13:59:55` (moves the front there and pauses), `look=13:53:20`, `open=A-009`, `theme=dark`, `bar=open`.
- Remembered in the browser: `gs.theme`, `gs.images`, `gs.sound`, `gs.bar`.

---

## Step 1: Scaffold

**Files:** create `screen/__init__.py`, `screen/settings.yaml`, `screen/tools/make_sample.py`, `screen/sample/**`, `screen/server/{__init__,__main__,app,config}.py`, `screen/tests/{__init__,conftest,test_screen_config,test_screen_sample,test_screen_health}.py`, `screen/web/**` (scaffold), `requirements-screen.txt`; add lines to `.gitignore`.

**Interfaces produced:**

- `config.load_settings(path=None, root=None) -> Settings`. `Settings.runs: list[RunConfig]`, `Settings.sources`, `Settings.targets_s`, `Settings.nearby_window_s`, `Settings.port`, `Settings.data_dir` (default `runs/screen`), `Settings.root`. `RunConfig`: `id`, `name`, `folder`, `index`, `site_records`, `rules`, `perception`, `site_profile`, `default`, `from_sample` (true when the live folder is missing and the sample is used), `camera_source: dict[camera id -> source name]`.
- `app.create_app(settings: Settings, *, report_writer=None, assistant_factory=None) -> FastAPI`. It serves `screen/web/dist` when the folder exists.
- `python -m screen.server [--settings FILE] [--port N] [--data-dir DIR]`: binds `127.0.0.1`, uses the port of the settings file or the next free one, prints the address.
- `screen/settings.yaml` as in section 5.1 of the brief, with the three sources and the credit lines of the notes (`meva`, `caucafall`, `aboda`), `cameras:` under each source, `port: 8787`, and per run `site_profile` (demo run: `site_profile.real.yaml`).
- The sample: `python screen/tools/make_sample.py` copies `alerts.jsonl`, `updates.jsonl`, `audit.jsonl`, `run_log.jsonl` and the `<candidate>.json` files of each run, cuts every absolute path to its file name, writes the index without `labels` (never-seen index: `file` cut to its name), and writes `assistant-example.json` from `runs/rules/20261204-185059/conversation.json` with `started`, `model`, `turns` (person, assistant), `requests`, `cost_usd` only.
- Front end: Vite, React and TypeScript in `screen/web`; fonts from `@fontsource` at weights 400, 500, 600, 700; `src/styles/guard-screen.css` copied from `screen/design/guard-screen.css`; the header and the replay bar as a shell with the markup of `Inbox-Light.html`; Light and Dark work and are remembered.
- `screen/web/tests/overlap.ts`: `checkOverlap(page) -> {overlaps, clipped, off, ellipsis, pageScrollX}`, the logic of `screen/design/checks/no_overlap_check.py` unchanged. `states.ts`: the list of screens and states, each `{name, path, setup?}`; later steps add to it. `no-overlap.spec.ts` runs every state at the widths, heights and themes of the environment (`WIDTHS`, `HEIGHTS`, `THEMES`; default 360, 768, 1280, 1920 at 1080, light) and fails on any overlap, cut text, text past the right edge or sideways scroll, and on an ellipsis outside `.fact.two`.
- npm scripts: `test` (Vitest), `test:browser` (Playwright fast set), `test:overlap:full` (18 widths, heights 1080 and 800, both themes), `build`.
- Playwright starts the server itself with `screen/tests/fixtures/settings.test.yaml` (sample only) and a data folder under `screen/web/test-results/`.

- [ ] **1.1 Tests first (pytest):** `test_screen_config.py`: the settings file loads; a missing live folder falls back to the sample and sets `from_sample`; every camera of both sample indexes has a source; a source with `used: false` is reported for its cameras. `test_screen_sample.py`: no file under `screen/sample/` holds an absolute path (`/Users/`, `/var/`, `/private/`, `/home/`, a drive letter), image data (`data:image`, a base64 run of 200 characters or more), or a key (`sk-ant`, `API_KEY`), and none is larger than 100 kB except the run text files listed. `test_screen_health.py`: `GET /api/health` is `{"ok": true}`; `GET /api/settings` holds no absolute path and no key; the server module refuses a host other than `127.0.0.1`.
- [ ] **1.2** Run them, see them fail, then build the server part until they pass.
- [ ] **1.3 Tests first (browser):** `no-overlap.spec.ts` with the state `shell`; `a11y.spec.ts`: axe finds no violation on the shell in both themes; `offline.spec.ts`: with every request to another host blocked and counted, the shell loads and the count is zero.
- [ ] **1.4** Build the front-end shell until they pass. `npm run build` works.
- [ ] **1.5** Verify: `.venv/bin/python -m pytest tests -q` (723 passed), `.venv/bin/python -m pytest screen/tests -q`, `npm test`, `npm run test:browser`.

## Step 2: The run model and `stateAt`

**Files:** create `screen/server/{runfiles,cleaner,checks,rules,model}.py`, route `GET /api/session` in `app.py`, `screen/tests/test_screen_{cleaner,checks,model,rules_arrival,fixtures}.py`, `screen/tools/make_fixtures.py`, `screen/web/src/state/{types,time,stateAt,panel,words}.ts`, their tests, `screen/web/src/state/fixtures/*.json`.

**Interfaces produced:**

- `cleaner.clean_sentence(text) -> str | None`.
- `rules.RuleBook(run, events)`: `active_at(t_iso) -> list[rule]`; `decide(candidate) -> dict` (the answer of `SiteRules.decide` for the rules active at the candidate's `detected_at`); `starter_events(run) -> list[event]` (a `session_start` with the working copy's active rules, used before a session exists).
- `model.build_model(run: RunFiles, events: list[dict], settings) -> dict`, the run model above.
- `stateAt(model, events, t, open?) -> ScreenState` and `panelAt(model, events, t, cardId) -> PanelState` in TypeScript, pure. `ScreenState`: `count`, `summary`, `groups` (first bay), `acknowledged` (second bay), `closed`, `marks`, `lanes`, `newHigh`, `cameraNotes`, `nextAt`, `previousAt`, `cards` (by id: standing, since, waiting, overdue, bay), `panel`.
- Fixtures written by `make_fixtures.py` from the sample: `base-starter.json`, `base-r004-start.json`, `base-r004-midrun.json` (R-004 switched on at 13:53:00), `base-r001-off.json`, `never-seen.json`. `test_screen_fixtures.py` fails when a committed fixture differs from what the server builds.

**Rules built here** (section 6 of the brief; the choices are under Decisions):

- When a card is on screen, by path: `shown` at `detected_at`, high at once; `agent` at `detected_at` as "Being checked" until `resolved_at`; `rule` at `detected_at`, explained at once; `hint` at `resolved_at`.
- A card's standing is the highest of its open, resolved alerts (high, medium, low, then explained and not confirmed). Its waiting time counts from the moment it reached that standing.
- A card is closed when every alert that has arrived is in a `closed` line. A later follow-up opens it again.
- Overdue: a sent alert, not acknowledged, waiting longer than its target.
- Order: the groups of the brief; inside a group longest waiting first, "Being checked" last; an object strip hangs under an earlier open object strip of the same camera in the same bay.
- The second line of a strip holds at most two parts, in this order: "Again on this camera, … later.", the source of an explanation, the count line, the camera's sentence.

- [ ] **2.1 Tests first (pytest):** the cleaner on every sentence of both sample runs (none keeps a code; the listed examples of the brief give the listed results); the check cells of A-001, A-002, A-003, A-007, A-009 of the base run and A-002, A-011 of the never-seen run, as on the artboards; the model's times for the four moments (A-002 `detected_at` 13:51:23 and `resolved_at` 13:51:40; A-001 explained by R-001 at 13:50:11, and at 13:50:16 by the agent with R-001 off; A-011 of the never-seen run not confirmed at 12:01:54); rules on arrival (R-004 from the start explains A-003 and A-007; switched on at 13:53:00 it explains A-007 only; `always_alert` wins; a priority rule never goes below the floor; an instruction is carried; R-003 is noted and changes nothing); the number of cards is the same under any rule set.
- [ ] **2.2** Build the server part until they pass. Write the fixtures.
- [ ] **2.3 Tests first (Vitest):** the four moments of section 6 of the brief, with the exact strips, waiting times, "Overdue" and summary lines; the edges of section 11 (a card at its first second, "Being checked" to High, a target at 59 s, 60 s and 61 s, looking back before and after an acknowledge, a rule switched on mid-run); a follow-up after a close (Review focus 1); "Not right" moves a card to its kind's group at its kind's priority and starts its waiting time; the lifeline and the log of A-002 hold pre-alert, label, alert, follow-up, update, opened, acknowledged and closed as separate entries with their own times.
- [ ] **2.4** Build `stateAt` and `panelAt` until they pass.
- [ ] **2.5** Verify as in 1.5.

## Step 3: Inbox

**Files:** create `screen/web/src/replay/useReplay.ts`, `src/inbox/{Inbox,Queue,Strip}.tsx`, `src/frame/{Header,ReplayBar,Tape}.tsx` (from the shell), `src/ui/Icon.tsx`; extend `tests/states.ts`, `tests/flows.spec.ts`.

**Consumes:** `GET /api/session`, `stateAt`, `time.ts`.

**Produces:** `useReplay(model) -> {front, view, playing, speed, play, pause, setSpeed, nextAlert, jumpTo}` (seconds); the Inbox view with the markup of `Inbox-Light.html` (bays, group heads, column heads, strips, legend, the empty states of `Quiet.html`), the header clock, the count in the navigation, Pause and Play, the speed button (1, 4, 16 times), Next alert, and the folded tape with its marks, the done line, the now line and the axis labels. The query aids `t`, `open`, `theme`, `bar` work.

- [ ] **3.1 Tests first (browser):** at `?t=13:59:55` the first bay lists A-008, A-010, A-002, A-003, A-007, A-009, A-001 in this order with the words of `Inbox-Light.html` (waiting times, "Overdue", the three cells, the summary line "5 high, 1 medium, 1 explained by records", the count 7 in the navigation); at `?t=13:50:05` the words of `Quiet.html`; Play advances the clock, Pause stops it, the speed button cycles 1, 4, 16; Next alert moves the clock to the next card's first appearance; on the never-seen run at `?t=12:03:30` there are 17 strips and three hang under an earlier strip.
- [ ] **3.2** Add the states `inbox-1359`, `inbox-quiet`, `inbox-1351-being-checked`, `inbox-never-seen-1203`, `inbox-long-content` (the longest title and sentence of both runs, 30 strips, by answering `GET /api/session` in the test) to `states.ts`.
- [ ] **3.3** Build until the tests pass. Verify as in 1.5, then run `npm run test:overlap:full`.

## Step 4: The alert panel and images

**Files:** create `screen/server/media.py`, route `GET /api/media/{camera}`, `screen/tests/test_screen_media.py`, `src/inbox/Panel.tsx` and its sections (`Lifeline`, `YourPart`, `Checked`, `Nearby`, `Figures`, `AlertLog`, `RuleBox`, `SuggestRule`); extend `states.ts`, `flows.spec.ts`, `a11y.spec.ts`.

**Consumes:** `panelAt`, the card's `media`.

**Produces:** the panel of `Inbox-Light.html`, `Alert-Fall.html`, `Alert-FollowUps.html`, `Alert-Explained-Rule.html`, `Alert-Explained-Agent.html` for the four kinds (fall or fight, closed zone, object, explained), with the closed-zone lifeline wording of section 6 of the brief; the open strip is `aria-current` and joined to the panel by the 3 px edge; the buttons of "Your part" are drawn and do nothing yet; images with the credit line, and the four image states of `Guard-States.html`.

`media.find(run, card_id, kind) -> Path | reason`: the still is the alert's `perception.image` under the repo root; the clip is the card's evidence clip under the live run folder, else the camera's file of the live index. Reasons: `source_off` (the source has `used: false` or `show_images: false`), `missing` (no file on this machine), `hidden` (the request says `images=off`). A file is served only when its resolved path is inside the repo root.

- [ ] **4.1 Tests first (pytest):** with the sample only, every card's still and clip answer `missing` and the model says so; a source with `show_images: false` answers `source_off`; an unknown camera, card or run answers 404 with a plain error; a card whose stored path holds `..` is refused; a file placed in a temp run folder is served.
- [ ] **4.2 Tests first (browser):** opening A-009, A-010, A-002 and A-001 shows the title, tag, pills, lifeline, procedure line, "What was checked" rows, Nearby lines and log entries of the matching artboard; the Images switch shows "Camera images are hidden. Switch Images on in the header to see them."; with no file the placeholder reads "No image. The video file of this camera is not on this machine. Everything else on the card is from the run files."
- [ ] **4.3** Add the states `alert-object`, `alert-fall`, `alert-followups`, `alert-explained-rule`, `alert-explained-agent`, `alert-images-off`, `alert-none-open` to `states.ts`. Build. Verify as in 1.5.

## Step 5: The session

**Files:** create `screen/server/session.py`, routes `POST /api/session/start`, `/on-shift`, `/front`, `POST /api/events`, `screen/tests/test_screen_session.py`, `src/ui/Dialog.tsx`, `src/frame/NamePrompt.tsx`; change `useReplay.ts`, `YourPart.tsx`, `Queue.tsx`.

**Produces:**

- `session.Session(settings, run)`: `folder` (`<data_dir>/sessions/<run id>/`), `copy` (`folder/run`, a full copy of the run folder), `started`, `on_shift`, `front`, `events()`, `start(name)`, `advance(replay_time)`, `append(type, replay_time, **fields)`, `set_name(name, replay_time)`.
- `advance(T)`: for every card whose `appears_at` is after the old front and at or before T, in time order, one `displayed` line at the card's own time, once per card; then the front is T. The front never goes back.
- `append` refuses a `replay_time` before the front with a 409 and the words "This is before the front (HH:MM:SS). Nothing was logged."; it first advances to `replay_time`.
- "Who is on shift?" (`Guard-States.html`) when the session is not started; "Start the shift" starts it and the replay. The name in the header changes the name.
- Opening a card writes `opened`. Acknowledge (button and key A) writes `acknowledged` with the name; the card moves to "Acknowledged, not closed" with the strip of `Alert-Close.html`.

- [ ] **5.1 Tests first (pytest):** starting a session copies the run folder and writes `session_start` with the active rules and the name; playing to the end writes one `displayed` line per card, at `detected_at` for a fall, a fight and a closed-zone alert and at `guard_visible` for an object hint, in both runs, whatever `perception.verification` is (acceptance 1); `session.jsonl` only grows and is in replay-time order; an event before the front is refused and adds no line; `opened` is written once per opening; an unknown card or type is a plain error; the recorded run folder has the same hashes before and after (acceptance 10).
- [ ] **5.2 Tests first (browser):** the name prompt takes the focus and gives it back; after Acknowledge the card is in the second bay and the first bay's count is one less; the key A does nothing while a field has the focus; a keyboard-only pass opens a card and acknowledges it.
- [ ] **5.3** Add the states `name-prompt`, `alert-acknowledged`, `strip-agent-adding-context`, `strip-agent-did-not-answer`. Build. Verify as in 1.5.

## Step 6: Close, the mapping of 5.4, the report

**Files:** create `screen/server/{actions,report}.py`, routes `POST /api/cards/{id}/close`, `GET .../report-facts`, `POST .../report-draft`, `screen/tests/test_screen_{actions,report}.py`, `src/inbox/{CloseForm,Report}.tsx`; change `session.py` (`advance` writes the rule's update row), `YourPart.tsx`.

**Produces:**

- `actions.close_card(session, model, card_id, what, reason, note, replay_time) -> list[event]`. For every alert of the card that has arrived, is resolved and has no decision in the copy, in order, `review.decide(copy, alert_id, decision, reason, reviewer)` with the decision that the stored verdict allows:

  | `what` | stored verdict `escalate` | stored verdict `dismiss` |
  |---|---|---|
  | `real` | `approve` | `reopen` |
  | `false_alarm` | `dismiss` | `confirm` |
  | `confirm` (reason "Explanation confirmed") | `dismiss` | `confirm` |
  | `not_right` | none | `reopen` |

  It writes one `closed` line (or `reopened` for `not_right`) with each decision and the `ts` of its audit entry. An alert that already has a decision is listed with `decision: null`. A close needs a name, a reason, and a note when the reason is "Other, see the note". It is refused while an alert of the card is still being checked.
- `session.advance` also writes, for each alert that a rule explains and that arrives, one row with `AlertStore(copy).update(alert_id, "agent", fields, site_time)`: `verdict: dismiss`, `priority: low`, `state: explained`, `explained_by: rule`, `rule_id`, `rule_name`, `rule_words`, `rule_evidence`, `reason`, and `by_screen: true`. Once per alert.
- `report.facts(session, card_id) -> dict` from `report_writer.collect_facts`, laid out as `context/report_template.md`. `report.draft(session, card_id, writer) -> dict`: calls `report_writer.write_report(copy, alert_id, writer=..., force=True)` through a writer that keeps the returned draft, stores the draft and the flags in `folder/drafts/<card>.json`, writes `report_drafted`. At a close with `what: real` the stored draft is rendered again with `render_markdown` and kept in `folder/reports/<card>.md`; no second call. The route refuses without `confirm_paid: true`.
- The close form, the reason lists, "Close A-008 with the same reason", the report draft and its three states (`Alert-Close.html`, `Guard-States.html`). Keys C and N.

- [ ] **6.1 Tests first (pytest), the mapping:** each row of the table against a session on the sample; A-002 closes A-002 and A-005 as one, in order; A-001 under R-001 gets its update rows on arrival and `confirm` then works; under R-004, A-003 (recorded `escalate`) can be confirmed and reopened; `decide` twice is refused and reported; `reopen` without a reason is refused; a close after "Not right" calls nothing and writes `closed`; a follow-up that arrives after a close is decided by the next close (Review focus 1); `closed` and `reopened` carry the audit `ts`; the recorded run folder is unchanged.
- [ ] **6.2 Tests first (pytest), the report:** the facts of A-009 hold the fields of the template; a draft without `confirm_paid` is refused and calls nothing; with a fake writer (`FunctionModel`, as `tests/test_report_writer.py`) the draft is stored, `report_drafted` is written, and the close renders the report with the decision and the action; a failing writer gives a plain reason and leaves the facts.
- [ ] **6.3 Tests first (browser):** the Close button is off without a reason; a real incident and a false alarm each close a card; "Confirm and close" and "Not right, treat as an alert" work on A-001; the draft states are drawn by answering the draft route in the test; a keyboard-only pass closes a card.
- [ ] **6.4** Add the states `alert-close-form`, `alert-closed`, `report-false-alarm`, `report-after-draft`, `report-draft-failed`, `alert-not-right`. Build. Verify as in 1.5.

## Step 7: Looking back, the front, Reset session

**Files:** route `POST /api/session/reset`; change `session.py`, `useReplay.ts`, `Tape.tsx`, `ReplayBar.tsx`, `Bands.tsx`, `Panel.tsx`; extend tests.

**Produces:** a click on the tape ahead of the front moves the front; a click on a mark behind the front, a drag back or "Previous alert" looks back and pauses; the band, the two flags on the tape and "Return to the front" of `Looking-Back.html`; Acknowledge, Close and the rule controls are off while looking back, with the line "Off while looking back. Return to the front to act."; nothing is posted while looking back. "Reset session" asks first (`Guard-States.html`), deletes `<data_dir>/sessions/<run id>/` and starts a new session with the same name.

- [ ] **7.1 Tests first (pytest):** reset deletes the folder, makes a new copy and writes `session_start`; the front of the new session is the run start; a session of another run is untouched.
- [ ] **7.2 Tests first (browser):** looking back at 13:53:20 with the front at 13:59:55 shows the words of `Looking-Back.html`; the number of lines of `session.jsonl` is the same before and after looking back (Review focus 2, acceptance 13); "Return to the front" gives the same queue as before; the reset dialog takes the focus and gives it back.
- [ ] **7.3** Add the states `looking-back`, `reset-dialog`. Build. Verify as in 1.5.

## Step 8: Shift log, the new-alert band, sound

**Files:** create `src/log/ShiftLog.tsx`, `src/state/shiftLog.ts` and its test, `src/frame/sound.ts`; change `Bands.tsx`, `Header.tsx`.

**Produces:** `shiftLog(model, events, t) -> LogRow[]` (pure): newest first, the rows of `Shift-Log.html` (alerts shown, explained, follow-ups, opened, acknowledged, closed, every rule change with the name, the session start with the active rules); filters All, Alerts, Your actions, Rule changes, Cameras. The new-alert band on every view (`role="alert"`): it lists the alerts that became High since the guard's last action; "Open A-010" opens the card; "Hide this notice" hides it until the next one; with several it reads "2 new high alerts." and names the newest; one short tone unless Sound is off.

- [ ] **8.1 Tests first (Vitest):** the log of the base run at 14:02:40 has the rows of `Shift-Log.html` in the same order; each filter keeps its kinds; a rule change carries the name.
- [ ] **8.2 Tests first (browser):** the band shows on the Inbox, the Shift log and Site rules; it does not replace the open alert; Hide hides it until the next high alert; with Sound off the band says "The sound is off."
- [ ] **8.3** Add the states `shift-log`, `band-two-new-high-sound-off`. Build. Verify as in 1.5.

## Step 9: Camera status

**Files:** create `screen/server/status.py`, `screen/tests/fixtures/perception-status/<camera>/status.json`, `screen/tests/test_screen_status.py`; change `model.py`, `Bands.tsx`, `Lanes.tsx`; a run `status-fixture` in `settings.test.yaml`.

**Produces:** `status.read(run) -> dict[camera -> {degraded, not_judged}]` from `<perception>/<camera>/status.json` (`degraded[].from_us`, `to_us`; `not_judged[].start_us`, `end_us`; microseconds from the camera's start), as seconds since the run start. The band of `Camera-Status.html` (`role="status"`), "Show cameras", the hatched part of the lane and the word "Degraded" or "Not judged" in the Analysis column. The fixture: CAM-06 degraded from 13:57:17, CAM-07 not judged from 13:58:58.

- [ ] **9.1 Tests first (pytest):** with the fixture the model holds the two periods; with the real files of `perception_runs/dev-01` it holds none; a missing or broken `status.json` gives none and no error.
- [ ] **9.2 Tests first (browser):** on the run `status-fixture` at 13:59:55 the band names CAM-06 and CAM-07 and the queue is the same as on the base run; on the base run there is no band (acceptance 6).
- [ ] **9.3** Add the state `camera-status`. Build. Verify as in 1.5.

## Step 10: Site rules

**Files:** change `screen/server/rules.py` (working copy, plain words, tester as JSON, save, drop, reset), routes `GET /api/rules`, `POST /api/rules/{check,test,save,reset,wish}`, `DELETE /api/rules/{id}`, `screen/tests/test_screen_rules.py`; create `src/rules/{Rules,RulesList,RuleOpen,RuleForm,NewRule,Wishes}.tsx`; change `shiftLog.ts`, `SuggestRule.tsx`.

**Produces:**

- The working copy `<data_dir>/rules.working.yaml`, made from the starter file when missing. Every change is written with `site_rules.save_rules` on the working copy and adds one rule line to `session.jsonl` with the name on shift. `site_rules.real.yaml` is never written.
- `rules.plain(rule) -> {does, alerts, where, only_when, look, words}` from `site_rules.describe`, one field per line of the card.
- `rules.test(run, data, only=None) -> dict`: `rules_tester.try_rules` on `rules_tester.recorded(<recorded run>)`, as JSON.
- A change is refused while looking back (the request's `replay_time` is before the front).
- The views of `Rules-List.html`, `Rule-Open.html`, `Rule-Edit.html`, `NewRule-1-Describe.html` (the form; the conversation box is step 11), `NewRule-2-Draft.html`, `NewRule-3-Test.html`, `NewRule-4-SwitchOn.html`, `Rules-Wishes.html`, and the states of `Rules-States.html`. An edit of an active rule stays in the form until it is tested and switched on. "Suggest a rule" opens New rule with the alert's camera area, kinds and time filled in and saves a draft. "Reset session and replay" after a switch-on.
- After a rule change the front end loads the session again; alerts already in the inbox do not change.

- [ ] **10.1 Tests first (pytest):** the starter file on the base run explains A-001, A-004, A-006 by R-001 and saves 3 agent calls; R-002 and R-003 match nothing; the car-park rule (area Car park, Sunday 13:00 to 15:00, explain) passes the check, explains A-003 and A-007, warns "It explains 2 alerts that the recorded run sent to the guard: A-003, A-007.", and sent to the guard goes from 8 to 6; a rule that explains a fall is refused with the message of `check_rule`; save, switch on, switch off, drop and reset each write the working copy and one rule line with the name; the starter file has the same hash afterwards (acceptance 11); a rule switched on at T changes only alerts after T, and after a reset the first line lists it (acceptance 12); the number of cards on screen at a replay time is the same after any rule change (acceptance 9); a change behind the front is refused.
- [ ] **10.2 Tests first (browser):** the list shows the three starter rules with the words of `Rules-List.html`; the four steps make R-004 from A-003 and switch it on, the tick is required when the test warned, and after "Reset session and replay" A-003 and A-007 are explained by rule R-004 (`Inbox-After-Rule.html`); switch off, drop and reset ask first where the artboard does; the shift log lists each change with the name (acceptance 19); a keyboard-only pass runs a rule test and a switch-on.
- [ ] **10.3** Add a state for each artboard and each box of `Rules-States.html`. Build. Verify as in 1.5, then run `npm run test:overlap:full`.

## Step 11: The assistant's conversation

**Files:** create `screen/server/assistant.py`, routes `POST /api/assistant/turn`, `GET /api/assistant/example`, `screen/tests/test_screen_assistant.py`, `src/rules/Assistant.tsx`.

**Produces:** `assistant.Desk(session, run, factory=None)`: keeps one `rules_assistant.Session` per screen session (rule file: the working copy; `say` and `ask` collect and never block); `turn(text) -> {reply, proposals: [{rule, plain, test}], wishes, cost_usd}`. A proposal is saved only by the person, through `POST /api/rules/save` as a draft; a wish through `POST /api/rules/wish`. The route refuses without `confirm_paid: true`. The conversation box, "Ask the assistant" with its cost line, the running and failed states, and the recorded example of `NewRule-1-Describe.html`.

- [ ] **11.1 Tests first (pytest):** a turn without `confirm_paid` is refused and calls nothing; with a scripted `FunctionModel` (as `tests/test_rules_assistant.py`) a turn returns the reply and one proposal with its test, and writes nothing to the rule file; a failed turn gives a plain reason; the example holds the two recorded turns and calls nothing.
- [ ] **11.2 Tests first (browser):** the example opens and closes; a turn answered in the test shows the reply and a proposal that goes to step 2 as a draft; the failed state keeps the typed text.
- [ ] **11.3** Add the states `assistant-idle`, `assistant-running`, `assistant-failed`, `assistant-proposal`. Build. Verify as in 1.5.

## Step 12: The second run

**Files:** create `src/ui/Menu.tsx`; change `Header.tsx`, `App.tsx`, `Rules.tsx`; extend tests.

**Produces:** the run menu of `Guard-States.html` when two runs are listed, plain text with one; each run has its own session; on a run without site records the navigation item reads "Site rules, off for this run" and the view says why (`Rules-States.html`); the header and the panel of `Second-Run.html` ("What to do.", "No roster").

- [ ] **12.1 Tests first (pytest):** the two sessions have their own folders and logs; the never-seen run has `rules_on: false` and its rule routes refuse with a plain reason; with one run in the settings the answer of `GET /api/settings` lists one.
- [ ] **12.2 Tests first (browser):** the menu opens as its own layer, switches the run and gives the focus back; at 12:03:30 the queue has the 17 strips of `Second-Run.html` with "1 high, 15 medium, 1 not confirmed by the agent"; A-011 stays in the queue until a person closes it (acceptance 3).
- [ ] **12.3** Add the states `run-menu-open`, `second-run`, `rules-off-for-run`. Build. Verify as in 1.5.

## Step 13: Dark theme, camera lanes, polish, README

**Files:** create `src/frame/Lanes.tsx` (if not there); change styles and components where an artboard differs; add `README.md` section "The guard screen"; `screen/tests/test_screen_acceptance.py`.

**Produces:** the unfolded bar of `Inbox-Dark.html` and `Quiet.html` (lanes per camera, bars, marks, ticks, "Previous alert", the speed group, "Fold to one line"); marks closer than 14 px fan out; the contrast check of `screen/design/checks/contrast_audit.py` as a Playwright test on every state in both themes; a pass over every artboard comparing words and order; the README section with the exact commands for a first start, a normal start, the tests and the full no-overlap run.

- [ ] **13.1 Tests first:** `contrast.spec.ts`; the states `inbox-dark-lanes`, `quiet-lanes`; `test_screen_acceptance.py`: no response of any route holds the key's value or an absolute path (acceptance 18, with a made-up key in the environment); every guard view loads with all outside requests blocked (acceptance 17).
- [ ] **13.2** Build and polish. Run everything: the 723 existing tests, `pytest screen/tests`, `npm test`, `npm run test:browser`, `npm run test:overlap:full`.
- [ ] **13.3** Code review of the whole branch (superpowers:requesting-code-review), fixes, then the last commit.

## Decisions as built

Choices taken where the brief and the notes are silent, or where two sources differ. Added to as the build goes.

1. **Ledger.** The step ledger is kept in the session's scratch folder, not under the repo root, because nothing may be written outside `cctv-playground/`.
2. **Who commits.** Implementers do not commit. The main session reviews each diff and makes the one commit of the step.
3. **`displayed` is written by the server.** The browser reports the front; the server writes one `displayed` line per card at the card's own time. So each card gets exactly one line, in order, whatever the browser sends.
4. **The session starts with the name.** `session_start` is written when the guard presses "Start the shift", so it carries the name. A reset keeps the name.
5. **Whole seconds.** A time with a fraction is cut down to the second (13:59:42.69 is 13:59:42), which gives the waiting times of section 6 of the brief. The time the agent's context reaches a shown-first alert is rounded up (13:59:55.82 is 13:59:56), which gives the artboards.
6. **A follow-up after a close.** A camera alert that joins a closed card opens the card again. The next close decides only the alerts that have no decision yet.
7. **A card's standing.** The highest standing of its open alerts. In both recorded runs every follow-up has its card's verdict, so this changes nothing there.
8. **The second line of a strip holds two parts at most.** This matches every strip of the artboards (A-001 shows the source and the count, and no sentence).
9. **The camera's sentence.** `perception.summary`, else `sentence`, as the brief says. The artboards show the `sentence` for A-009 of the base run; the built screen shows the summary.
10. **"The last at".** The count line gives the time the last alert of the card got its standing.
11. **Nearby and "Again on this camera"** use the difference of the two camera times (`detected_at`), which gives every gap on the artboards.
12. **Checks of a card.** The strip and "What was checked" show the checks of the alert that gives the card its standing. A follow-up's own check is one entry in the log.
13. **Words the artboards paraphrase.** Where an artboard rewrites a model's sentence (the agent's reading of a clip, a second look), the built screen shows the recorded sentence as it is.
14. **Media reasons.** `source_off`: the source has `used: false` or `show_images: false`. `missing`: no file. `hidden`: the request says the Images switch is off.
15. **Looking back pauses the replay.** The front stays where it is, so no alert can arrive unseen behind the band.
16. **A new high alert** is one that became High since the guard's last logged action. "Hide this notice" is kept in the browser.
17. **Low priority.** A priority rule may set a closed-zone alert to low. It is drawn without colour, with a hollow mark and the word "Low".
18. **Two sentences from the camera.** The strip shows the camera's summary of the scene (decision 9). "The camera saw" in the panel, a joined camera alert and a camera update show the camera's sentence about that piece, as the artboards do.
19. **Camera updates.** An update row is either a new piece or the camera's answer about one. "This camera's last report" is the last answer. Only an answer with a verdict has a sentence. Updates in the same second are one log entry; more than five entries become one line with the number of rows.
20. **The video word of an object hint follows the agent's verdict.** The agent may dismiss a hint only when the object is gone or its owner is back. So a hint sent to the guard reads "Object there", and a hint it did not confirm reads "Object gone".
21. **A camera that no source lists is still shown,** with no credit line and no images. Leaving a camera out of the settings file must never make its alerts disappear.
22. **Acknowledge stays until a close.** An acknowledged card stays in the second bay when a follow-up joins it. An acknowledge from before a close, or from before "Not right", does not carry over.
23. **Test-first in step 2.** The run model and the state function were drafted before their tests were run. Each test was then checked by breaking the line it covers (31 breaks, all caught after three tests were added).
24. **A run read from the sample has no footage.** It answers `missing` for every image, even when the files are on the machine. The sample stands in for a run that is not there, and the tests must give the same result on every machine. The live run folder shows its images.
25. **Only pictures and clips are served.** The media route serves a `.jpg`, `.jpeg`, `.png` or `.mp4` file whose resolved path is inside `cctv-playground/`, and nothing else.
26. **A real clip and the captions rule.** A `<video>` fails the captions rule of the accessibility check. The footage has no sound. Step 13 settles how the clip is marked up.
27. **Reset and the name.** A reset keeps the name on shift. A reset that sends `"name": null` leaves the session not started; the browser tests use it to reach the name prompt.
28. **Every POST names its run.** A request body without `run` is refused with a plain sentence. `GET` calls use the default run when none is named.
29. **With `t=` in the address and no session yet,** the replay starts from that time once the shift is started.
30. **What the guard may answer.** A sent alert is closed as a real incident or as a false alarm. An explained alert, or a hint the agent did not confirm, is confirmed or said to be not right. The server refuses the other pairs, a close while an alert of the card is still being checked, a second close, and an acknowledge of an explained, acknowledged or closed card.
31. **Reasons.** The two lists of reasons are in `screen/server/actions.py` and reach the browser through `GET /api/settings`. The reason select starts on "Choose a reason", so Close stays off until a person has chosen one.
32. **The note** is stored apart in the session line and joined to the reason for `review.decide` ("Other, see the note: ...").
33. **`--no-model`.** A server started with this switch refuses the report draft, and later the assistant's turn, before a key is loaded. The browser tests always start their server with it.
34. **Paid calls made by mistake on 6 December.** While step 6 was built, a browser test let nine report drafts through to the real model (claude-haiku-5-5, $0.0092 in all; the rows are in `runs/usage.jsonl`). The cause: a test left a request without an answer, and removing its stand-in sent it on to the server. Decision 33 is the fix. The test server could reach a model before that; it cannot now.
35. **The draft answer carries its session line** (`front`, `events`), so the browser's log has `report_drafted` without loading the session again.
36. **"Previous alert" is on the folded bar too.** The artboard shows it on the unfolded bar only. The tape is a pointer shortcut, so the keyboard needs the button to look back.
37. **Dragging on the tape.** A drag that starts behind the front looks back and returns to the front when it passes it. It never moves the front. A press ahead of the front moves the front forward.
38. **The reset dialog** puts the focus on Cancel first, the choice that changes nothing.
39. **Returning to the front** reports the front once, so a card that appeared in the meantime gets its `displayed` line.
40. **A report draft waits its turn.** It goes through the same queue as the other calls, so the log stays in order. While a draft is being written, later lines wait for it.
41. **The shift log lists a pre-alert too.** A closed-zone alert has one row when it is shown as a pre-alert and one when the agent's result is in. The artboard was drawn before pre-alerts were shown at the camera's time.
42. **Order inside one second of the log:** the later cause is on top. A joined camera alert sits above the alert it joined.
43. **Hiding the new-alert notice** lasts until the next new high alert, and is forgotten after a reset. The tone plays for a new high alert even when the notice is hidden, never on load, never while looking back.
44. **Opening a card from the log or from the notice** writes an `opened` line, as a click on a strip does.
45. **A long name on shift** wraps in the header instead of pushing it past the window.
46. **Camera status times.** A status file gives microseconds from the start of the camera's own recording. The screen adds the camera's start in the site index to get site time. A period without an end runs to the end of the run. A broken status file gives no period and no error.
47. **The band's "Show cameras"** only unfolds the bar. The bar's own button folds and unfolds it. Both are remembered.
48. **The test settings list a third run,** `status-fixture`: the base sample with the camera-status fixture as its perception folder. The settings file of the screen itself is unchanged.
49. **One working copy of the rules** per data folder: `runs/screen/rules.working.yaml`. It is written through a temporary file, so a failed write leaves the old file. A session's first line lists the working copy's active rules.
50. **Which line a rule change writes.** A new rule: `rule_created`. A status that becomes active: `rule_switched_on`. A status that leaves active: `rule_switched_off`. Other fields changed: `rule_edited`. Nothing changed: no line and no write.
51. **A suggested rule** takes the alert's area, both closed-zone kinds, its weekday, and the hours from one hour before the alert's hour to two hours after it. A second suggestion that would be the same rule answers the first draft. So A-007 gives A-003's draft.
52. **Reset to starter rules** puts the starter file back as it is. Wishes in the working copy go with it.
53. **While looking back** the rule views show a box and no form, and the test of an opened rule still runs, because it only reads.
54. **After "Switch on the edited rule"** the screen shows that rule's own page, where its words are.
55. **The tick before a warned switch-on** names the alerts and the place: "I have looked at A-003 and A-007. This activity is normal in the car park at that time."
56. **The full no-overlap run** needs a longer time limit than Playwright's 30 seconds for each test; the npm script sets it.
57. **The assistant on the screen.** One conversation is kept for one screen session; a reset or a new shift starts a new one. The assistant reads the run's own site and records, and the working copy of the rules as it is at each turn. It saves nothing: "Use this draft" is the person's act and writes `rule_created` with the name on shift.
58. **Only the latest answer's drafts are shown.** A draft that is used or dropped leaves the page. A draft whose id is taken by then gets the next free id when it is saved.
59. **"Stop"** drops the answer on the page. The call itself is not undone: a real call that was already sent is still paid.
60. **The cost shown by the existing assistant.** `rules_assistant.Session.turn` counts the earlier answers of a conversation again from the second turn on, so its `requests` and `cost_usd`, and its rows in `runs/usage.jsonl`, run high in a long conversation. That module is not changed here. The page does not show these numbers.
61. **A file written outside the folder by mistake.** While step 11 was built, a subagent copied one of its own source files to `/tmp/_a.py` and deleted it in the same session.
62. **The run menu** hangs under the header as its own layer and closes with Escape, Tab or a press outside; the focus goes back to its button. Choosing a run keeps the view, drops `t`, `look` and `open` from the address, pauses the run that was left, and shows the other run at its own front.
63. **"What was checked" lists Roster, Badge log, Video,** in the order of the strip's three cells. The artboards order these rows in three different ways.
64. **A card opened by the address** (`open=`) writes no `opened` line. A click on a strip or on a link does.
65. **The unfolded bar** lists Previous alert, Pause or Play, Next alert, in the artboard's order. A press or a drag on a camera lane does what it does on the folded tape.
66. **The screen-reader sentence of the lanes** is made from the marks: per camera the number of high, medium, being checked, explained and ahead. The artboards' sentences were written by hand.
67. **The new-alert notice for a screen reader** says the alert's own time ("New high alert at 13:59:53.") and does not change while the seconds count up on screen.
68. **A clip's captions.** The `<video>` carries one captions track that says "This recording has no sound." The footage has none.
69. **Two columns at exactly 1560 px.** The design stylesheet makes the panel one column at 1560 px and narrower; the brief says below 1560 px. An added rule keeps two columns at 1560 px.
70. **The panel at 1920 by 1080.** The open A-009 panel fits without scrolling only after the left column's gaps were tightened a little at that size. The cause is decision 13: the recorded sentence of the video check is longer than the artboard's. A longer recorded sentence would make the panel scroll.
71. **The pass against the artboards** was a comparison of markup and words by program, read through afterwards. It is not a pixel comparison. What differs is listed in the hand-over report: words that come from the run files, the decisions above, and mock-up text in square brackets.
72. **A temp folder outside the project.** While step 13 was built, one exploratory snippet made its data folder with the system's temp-folder call instead of a folder under `screen/web/.test-data`. It held a few session files of the sample run.
73. **Code review of the whole branch (6 December).** One important finding and ten small ones; none critical. Fixed: an alert that a guard acknowledged as a pre-alert and that the agent then explained stayed in the second bay (now an explained or not-confirmed card is never counted as acknowledged, on the server and on the screen); a close now holds the session's lock from its first decision to its line, and a decision that fails for any reason is written down; a report draft no longer holds the lock while the model writes; a rule suggestion, the report facts and the report draft are refused for a card that is not on screen yet; the name on shift is one line of plain text and cannot be changed while looking back; a card appears with the first of its alerts; a recorded dismissal of a fall or a fight is never trusted.
74. **The server and the screen are tested on the same cases.** `screen/tools/make_fixtures.py` writes sixteen sequences of session lines with what the server says each card is; the front-end test `stateCases.test.ts` feeds them to `stateAt` and must get the same.
75. **The cost log.** A paid call is logged in `runs/usage.jsonl` by the existing module. It is the one file the screen's server writes outside `runs/screen/`.

### Fix batch 1 (after the build)

The owner uses the screen in a laptop window, 1260 to 1512 px wide and 700 to 980 px high. From here on 1260x700, 1280x720, 1440x900 and 1512x982 are first-class sizes in every fix and test, and 1920x1080 keeps fitting as before.

76. **Fix 3: the icon.** The browser asks for `/favicon.ico` by itself on every page load, and the server answered 404. The page now names an icon, `screen/web/public/favicon.svg`: a light triangle on the frame colour, with the values of the frame tokens (a file outside `src/`, so the token test does not read it). `tests/console.spec.ts` loads seven views and fails on any console error.
77. **Fix 1: no empty space to scroll.** The cause, measured at 1260x700: the long views (shift log, site rules) were a flex column, and below 1340 px, where the stage takes its height from its content, the browser measured a box that sizes itself by its own width (the log table, a card) at no width at all. The log table with three rows was 1680 px high, and Wishes had 103 px of empty space at its end. These views are now a one-column grid. The design's floor of 760 px (`.gs.fit{min-height}`) is removed, so a short window is not given empty space. Text kept for screen readers no longer reaches past the end of a box that scrolls (it stretched the page by 59 px at 1440x900 with A-009 open).
78. **The scroll check.** `tests/scroll.ts` runs on every state and size of the no-overlap run. When the page scrolls, `main` may end at most 40 px after its last drawn content; every box that scrolls may end at most 40 px after its own last content; and a bordered box counts only down to its content when it is more than 40 px taller than that (otherwise an empty bordered box would count as content).
79. **Sizes in the no-overlap run are pairs.** The fast run: 360x800, 1260x700, 1280x720, 1440x900, 1512x982 and 1920x1080, light theme. The full run: the 18 widths at heights 1080 and 800, plus the four laptop sizes, in both themes.
80. **Fix 2: one scroll bar at a time.** The cause, measured at 1512x982 with the close form open: text kept for screen readers inside the panel sat at its place far below the fold and stretched the page to 1222 px while the panel scrolled too. Fix 1's rule (the stage, the queue and the panel hold what is placed inside them) already removed it, so fix 2 adds no style: it adds the check that, when the page scrolls, nothing inside `main` scrolls as well, tests at the four laptop sizes, and the state `alert-close-form-laptop` (a long note). A text field that scrolls inside its own rows, and a dialog over the page, do not count as a second scroll bar. Any box that scrolls must be positioned, or the leak comes back; the check would find it.
81. **Fix 4: the guard's note and the model's summary.** The report's facts gain the row "Guard's note" under "Decision": empty ("Set when you close") until the card is closed, then the note of its latest close, or "No note." when it had none (also after "Confirm and close"). An acknowledged or reopened card has no note yet. Before any draft the report shows no "Summary" box and no "Checks" box; for "A real incident" one line stands beside "Draft the report": "Optional: draft a summary with the model, about 1 cent." After a draft: "Summary, written by the model", then "Checks". The timeline keeps its line "Closed by NAME: REASON (NOTE)."
82. **Fix 5: after a close.** When the guard closes the open card (a real incident, a false alarm, or "Confirm and close"), the panel scrolls to its top and a block sits directly under the panel's head: a row with the line "Closed by NAME at HH:MM:SS: REASON." (with the note in brackets when there is one, as in the report's timeline) and the button "Next alert: A-010, Person on the floor"; the report follows directly under that row. "Next alert" opens the first strip of "Not acknowledged", else the first of "Acknowledged, not closed", and writes `opened` like a click; with none left it is off, with "No other alert is waiting." beside it. The focus goes to the line. A card that is only shown as closed (opened later, or after a look back) gets the block but not the scroll or the focus. The header's pill "Closed by ..." stays.
83. **"Next alert" beside the line, not under the report.** The brief of the fix put it after the report, about 500 px down, out of sight at the laptop sizes. It sits on the line's row instead and wraps under the line when the panel is narrow.
84. **A flaky test steadied.** "keys alone go through the four steps to the switch-on" pressed Enter on a step's button before the rule's test had answered, while the button was still off; it failed about 3 times in 10. It now waits until the button is on, as a person would (12 runs of 12 pass).
85. **Fix 6: the alert panel on a laptop.** The panel is a column: a body that scrolls, and a bar at the bottom. Its two columns come from its own width (a container query: two columns from 700 px of content width), no longer from the design's 1560 px window rule. To give it that width the queue shrinks, from 880 px down to 420 px at the least, while the panel starts from 780 px; at 1920x1080 the queue keeps 880 px, and it keeps 880 px when no card is open. At 1340 px the queue is 512 px and the panel has two columns. "Nearby" moved under "Log of this alert". While the close form is open, "Close this alert", "Cancel" and the server's refusal sit in the bar, outside the scrolling body (the button stays the form's submit through the `form` attribute); this is where the panel scrolls inside, 1340 px and wider. The report folds behind "Report draft": folded while the form is open, open after a close. The one-sentence "No report" block of a false alarm does not fold. The rule that tightened the left column at 1920x1080 is no longer needed and is gone.
86. **Fix 7: below 1340 px, opening a card shows it.** The cause: below 1340 px the design stacks the queue above the panel, so an opened card sat under the queue, off the screen. Now the queue and the panel sit side by side whenever the window is at least 1100 px wide and the stage (the window less the header, the bands, the replay bar and its padding) is at least 320 px high; the window does not scroll and each scrolls inside. The screen measures the frame for this (a band, the unfolded replay bar or a wrapping header all count), so the switch is made in code, with 8 px of slack so it does not flicker at the edge. The queue is 880 px wide at most and 420 px at least; with a card open it gives the panel at least 780 px when it can (two columns from 1339 px). Otherwise (narrower than 1100 px, or a window too short) the open card takes the stage alone and the page scrolls: "Back to the queue" comes first in the panel, closes the card, writes nothing, and puts the focus on that card's strip (the first strip, else the queue's heading, for a card that left the queue). A card that opens alone gets the focus on its title. The 1340 px threshold of fix 6 is gone from the code.
87. **Fix 8: the header in one row.** The header needed about 1600 px for one row, so it wrapped to two rows (112 px) at 1512 px and narrower. Below 1700 px the header's gaps, paddings and type are tighter (buttons 14 px, the clock 24 px instead of 30); at 1700 px and wider the design's values stay. The header is now one row, 60 px, at 1260, 1280, 1440, 1512 and 1920 px. One visible label is shortened, and only where it does not fit: below 1300 px the chip "Replay, not live" reads "Not live"; a screen reader always hears the whole. No control is removed and no accessible name changed. At 1260 px about 39 px are left: a name on shift of about 22 characters or more, or a three-digit Inbox count, wraps the header there.
88. **Fix 9: a reason beside every button that is off.** Every button that can be off says why, linked with `aria-describedby`: a short line beside it ("Type a name first.", "Type what is normal on this site first.", the first thing missing before "Close this alert", "Write why it is not right first.", "Tick the box first.", "The rule is not allowed. See why above."), last in its row of buttons so it wraps under them on a narrow panel. Where a line already says why (looking back, a result being awaited, a test running), the button points to it. The replay bar and the header have no room for a line: "Previous alert", "Next alert" and the name on shift while looking back carry the reason as a description for screen readers and as a tooltip. A closed card's unused step buttons point to a new line, "This alert is closed." Buttons that are off only while a request is on its way (a few milliseconds) get no line. The accessibility run now fails on any off button with no reason, on every state.
89. **Fix 10: the Shift log's right edge.** The table stops at the design's 1360 px; its head (title, sentence, filters) filled the stage, so above 1392 px the filters ended past the table (32 px at 1440, 104 px at 1512, 512 px at 1920). On the Shift log only, the head now stops at 1360 px too. The Site rules views use the same head without such a table and keep it full width.
90. **Fix 11: the open alert does not jump.** With fixes 1, 2 and 7 the queue and the panel scroll inside at the laptop sizes, so a queue change no longer moves the panel. What still moved it was the new-alert band (52 px) coming and going above the stage: a new alert pushed the note field down, and Acknowledge (a guard action, which ends the "new" notice) pulled the panel up. The screen now measures the bands before each paint while a card is open in the Inbox. When a band goes, an empty strip under the bands keeps its height, so nothing below moves (scrolling cannot make up for it when the panel is at its top). When a band comes, that kept space is used first and the rest is scrolled away inside the queue and the panel, or in the window where the page scrolls. The kept space is given back when another card opens, no card is open, the view changes or the window is resized. The browser's own scroll anchoring is off while an alert is open, so the window is not scrolled twice. After Acknowledge (the button or the key A) the focus goes to "Close with a reason", without scrolling; after a close it goes to the "Closed by" line. The keys A, C and N do nothing while the close form or the "Not right" form is open, wherever the focus is.

### Fix batch 2

91. **Item 11 of batch 2** was fix 11 of batch 1 (`ffc17d8`); nothing more was built for it.
92. **Fix 12: only the screen's own page may use the server.** A page of another website could reset a session with a POST sent as `text/plain` (the browser sends that without asking the server), and the server answered any Host name, so a web name pointed at 127.0.0.1 reached it. A check now runs on every request before any route and before the page's own files (`screen/server/own_page.py`), in this order: a Host other than `127.0.0.1:<port>` or `localhost:<port>` gets 400 "This screen answers only at 127.0.0.1 or localhost on its own port."; an Origin header other than `http://127.0.0.1:<port>` or `http://localhost:<port>` (any method) gets 403 "This screen answers only its own page."; a POST or DELETE that is not `application/json` (parameters such as a charset are fine) gets 415 "Send the request as JSON." The answers have the shape of every other refusal, `{"error": sentence}`, so the page shows them. `<port>` is the port the server really took (`create_app(..., port=)`, passed by `__main__`). So a refused request to a paid route never loads the key or reaches a model; tests prove it for both. The page's rule drop (a DELETE) now says JSON too. The Vite dev server's proxy changes the Host to the server's and replaces the Origin only when it is the dev page's own, so `npm run dev` keeps working and a foreign Origin is still refused.
93. **Fix 13: after "Reset session and replay", the rule's effect is on screen at once.** The button in step 4 of New rule passes the rule's id. After the reset, once the new session's model has loaded (never the model from before), the screen finds the first card that rule explains (the smallest on-screen time), moves the replay forward to that time the way "Next alert" does (the front passes the earlier cards and writes their `displayed` lines), pauses there, and shows the Inbox with that card's strip centred in view and its button focused. The card is not opened, so no `opened` line is written. A rule that explains no alert starts the replay at the start, playing, as before. The plain Reset session of the replay bar is unchanged. The test of the earlier step that expected the replay to play from the start after this reset now expects it paused at the rule's first alert.
94. **Fix 14: the end of the recording.** It did not exist: the replay stopped at the end of the run and said nothing. Now, when the front has reached the end and the guard is not looking back, the replay bar (folded and unfolded) says "End of the recording" and offers "Replay from the start". Play is off there, and the line is its reason. "Replay from the start" opens the existing Reset session dialog: the front never moves back, so replaying the run is a new session, and the dialog says what is cleared before anything is. In the folded bar the tape gets narrower while the line shows, so the bar stays one row from 1260 px. The unfolded bar grows by one row at the end (175 to 223 px), because its column of buttons has no room for the line; the lanes keep their width.
95. **Fix 15: the cost count of the rules assistant** (`agentlab/rules_assistant.py`, the one change outside `screen/`, allowed for this item only, with its test file). A turn counted every model answer in the messages it captured, and that list starts with the conversation's earlier turns, so from the second turn on the earlier answers were counted again: in `requests`, in `cost_usd` and in the row of `runs/usage.jsonl`. A turn now counts only the answers after the history it started with; a failed turn still counts the answers it made before it failed. No prompt and no wording changed. Three new tests with a fake model measured the fault first (two turns gave 3 requests instead of 2). The report writer and the triage agent pass no earlier history, so they do not have this fault. The rows already in `runs/usage.jsonl` from earlier conversations are left as they are.
96. **The end-of-recording tests wait for the fonts.** In the end-of-batch run, one of them failed once (1 of 1130) at 1280x720 with the bar unfolded: the line was measured 680 px below its button. Until the fonts are in, the header is two rows (112 px); with the bar grown at the end (223 px) and the new-alert band (52 px) the stage is then under its 320 px floor, so for that moment the page scrolls as a whole, as fix 7 means it to. The tests now measure once the fonts are loaded, as the no-overlap run does. The failure could not be made to happen again on demand (300 runs of the group passed before the change), so the change is the likely cause, not a proven one. On a real page the fonts come from the screen's own files and arrive at once.

### Addition 1: pictures on a card, and the Cameras view

97. **Add 4: a fourth reason, `unplayable`.** A file that is on the machine but cannot be used now says so: it is outside the project folder (an absolute path, a path with `..`, a link that leads out), or it is a picture or a video in a format a browser cannot show here (`.avi`, `.mov`, `.mkv`, `.bmp` and the like; only `.jpg`, `.jpeg`, `.png` and `.mp4` are served, as decision 25 says). A file that is not there is still `missing`, whatever its format. A file that is not a picture or a video at all (a `.txt`) is not a candidate and gives `missing`. A clip that plays wins over one that does not; a picture in an alert's evidence list (a fall lists its board picture) is not a clip. Each reason has its own sentence (`screen/web/src/ui/placeholder.ts`); the sentences of `hidden`, `source_off` and `missing` are unchanged. When a file the model said was there does not show, the screen asks the server for its first byte: a 404 gives the server's reason, a file that comes back means the browser could not show it (`unplayable`). A run read from the sample still answers `missing` (decision 24). Two tests of the build were changed to this meaning: the list of reasons has four words, and the stored path that leads outside answers `unplayable` when the file is there. The tests' small copy of a run (`make_root`) now names a live index under its own folder, so no test reaches the real `site_real/` through it.
98. **Add 1: a clip shows a real picture before Play.** The clip loads its first details at once (`preload="metadata"`, no longer `"none"`) and, still paused, moves to the moment the alert is about: the time the camera flagged it (`media.still.at`, the time of the still), counted from the clip's first picture. The server now says where each clip starts on the run's clock (`media.clip.start`, seconds since the run start, `null` when not known): a clip the recorder made gives it in its name (`CAM-05_20180311-135845_135915.mp4` starts at 13:58:45, the pattern the report writer already reads); the camera's own recording gives its camera's `start` in the site index (it may be before the run: NS-122 starts at 11:59:50). When the moment is before the clip, after its end, or its start is not known, the clip shows its first picture. The clip is muted. Two tests of the build served a picture as the clip; with the clip now loading, the screen rightly called it unplayable, so they now serve the test clip of decision 99 for the clip.
99. **The test clip.** No dataset video in a test, and no video committed: `screen/web/tests/footage.ts` makes a grey ramp with ffmpeg under `screen/web/.test-data/video/` (git-ignored), 160x90, 10 pictures a second, h264, with brightness 16 + 3 per second, so a test reads the time of the picture shown from its grey. The tests that need it are skipped, with the reason, on a machine without ffmpeg.
100. **Add 2: no still, a clip that plays: a frame of the clip in the still's place.** It is taken at the time the camera flagged (the still's own time). The screen loads the clip in a video that is never on the page, moves it there, draws that one picture and lets the video go; the picture is shown with the line "A frame from the clip at 12:00:40." under it, and its text for screen readers says the same. When that time is before the clip or after its end, the clip's first picture is taken and the line says so ("A frame from the clip at 13:58:55, its first picture."); with the clip's start not known, "A frame from the start of the clip." This is done for a still that is `missing` or `unplayable`, never for one that is hidden or whose source is off. While the frame is taken the place says "Taking a frame from the clip."; when the clip cannot be played, the still's own sentence stays. With Images off nothing is taken and the server is asked for nothing.
101. **Add 5: `screen/tools/convert_videos.py`.** A run's entry in `screen/settings.yaml` may name `videos`, an index file inside the project; the never-seen run names `never_seen/videos/index.json` (git-ignored with `never_seen/`). The script reads the run's site index and, with ffmpeg, writes one mp4 per camera beside that index: h264, yuv420p, no sound track, a key picture every second (so the screen can move inside a clip quickly), the moov box at the front, and videos wider than 960 px scaled down to 960 (the four MEVA videos of that run are 1920x1080; `--width` changes it). Each video is written to a `.part.mp4` first and renamed when ffmpeg is done, so a failed conversion leaves no half file. Then it writes the index: the site index's cameras, each with `file` set to the new file name and `converted_from` set to the old file name, and no labels and no absolute path. A camera whose video is not on the machine is skipped and named. It asks once before it overwrites anything ("3 files are there already ... Type yes to go on"); anything but yes writes nothing; `--yes` answers for you. Without ffmpeg it stops and says how to install it. It prints every file it wrote. On the screen, a camera's own recording comes from this index when the file is there, and from the run's own index otherwise. The script was not run on the real videos here; the README gives the command.
102. **Add 3: neither still nor clip: the camera's own recording.** The clip of a card was already the camera's own recording when no clip was made for the alert; with decision 101 that recording is playable for the never-seen run too. The server now says so (`media.clip.own`), so the still's place, filled by decision 100, reads "A frame from the camera's own recording at 12:00:20." for the fight A-001 of the never-seen run, and the clip beside it opens at 12:00:20, paused (decision 98). The alert's time is the time the camera flagged it, as for every other card; for that fight it is 12:00:20, 14 s before the pre-alert. Until the videos are converted, both places of that card say why: no still on this machine, and a video that is outside the project folder or in a format a browser cannot play.
103. **Add 6: the Cameras view.** A fourth view after Site rules (`#/cameras`): one tile per camera of the run, in the order of the run model, each with the camera id, its area, the replay time, the alert line and the credit of its source. The video comes from the camera's own recording (decision 101's `videos` index first, then the live index, then the index in use) through `/api/media/{camera}?kind=camera`, which needs no card and serves only files inside the project. The model gives each camera `video: {ok, reason, start, duration}` and `credit`.
104. **The wall fits the window.** From 900 px wide and where every tile still gets a picture at least 90 px high, the screen picks the number of columns that gives the biggest picture for the room left between the header and the replay bar, after the words of a tile (counted for the tile's width, so a long credit line takes two or three lines). Then the page does not scroll: 7 cameras take 4 by 2 at 1920x1080, 1440x900 and 1260x700; 15 take 5 by 3 at 1920x1080 and 1440x900 (`tests/cameras.spec.ts` checks no scroll at these and the laptop sizes). Below that the tiles keep 16:9 and the page scrolls as the other views do. The rows never get less than the words of a tile need, so no word is ever cut.
105. **Sync.** Every 200 ms, and at once when the replay changes, each tile is set to the replay clock (less the start of its recording). Paused or looking back: the video is paused on the clock's picture. Playing: it plays at the replay's speed and is moved when it is more than 0.25 s off, a little ahead at a high speed for the time the move takes. At 4 and 16 times, when the browser refuses that speed, or a tile is still more than 0.5 s off three times after its first second, the tile is paused and moved to the clock at each step, and says "Shown in steps: this browser cannot play it smoothly at 16 times." A new speed, a pause or a play tries smooth playback again. Before the recording starts or after it ends, the tile holds its first or last picture and says when the recording starts or ended. Measured on the demo run with its seven real videos: within 0.04 s at 1 and 4 times, and 0.2 s at 16 times.
106. **The media route answers in pieces.** A browser opens at most six connections to one server, and a video keeps its connection for as long as the answer lasts: with whole answers the seventh tile never loaded. An open range of an mp4 (`bytes=N-`) is now answered with 2 MB at most, and the video asks for the next piece. A closed range and a picture are answered as asked. This is the same route as a card's clip, so a clip gets pieces too.
107. **Alerts and status on a tile.** A camera with an open card has the border, mark and word of its strip (never colour alone), the title, the card's id and ", and N more" when it has more open cards; the most urgent one is shown (by its standing, as the queue orders them), counting acknowledged cards that are not closed. The title is a button whose click area covers the whole tile, and only these tiles take the focus; a click or Enter opens the card in the Inbox and logs "opened", as a click on the strip does. A camera status problem shows under the picture: "Degraded since 13:57:17: its picture cannot be judged." or "Not judged since 13:58:58: an alert here may be missed."
108. **Safeguards.** The Images switch hides every picture and the screen asks the server for no video. Source off, a missing file, a file in another format or outside the project, and a sample run (no file) give decision 97's sentences, worded for a tile. Videos are always muted and have no controls of their own: the replay bar drives them. The never-seen run uses the same view; until its videos are converted every tile says why it has no picture.
109. **The header with four views.** "Cameras" makes the header about 45 px wider. Below 1340 px its buttons have 5 px at their sides instead of 8, and its three blocks 8 px between them instead of 12, so the header stays one row from 1260 px for both runs, with every word shown. One older test changed: the count of header controls goes from 9 to 10 (`tests/flows.spec.ts`, "every control of the header is there"), because the brief adds a tenth.
110. **Browser tests for the Cameras view** (`tests/cameras.spec.ts`) use the ramp of decision 99, 240 s long, for every camera, with one recording that starts 30 s late, and read the clock through `window.__guardScreenClock` (the replay's exact time, a test aid). The Cameras states also join the shared state list, so the overlap, scroll, accessibility and contrast runs check them at every size.
