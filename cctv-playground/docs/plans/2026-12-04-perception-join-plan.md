# Perception Join Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every alert in the playground comes from perception output files. Urgent kinds reach the guard at perception time, zone alerts go through the agent first, one event gives one card, and one run log gives every KPI. This plan covers sections 2, 3, 4, 5, 6 and 9 of the design, plus the Appendix A fixtures.

**Architecture:**
- `cctv_playground/perception.py` reads the hand-off folders. It turns each perception incident into a timed stream of deliveries: a first candidate at release, updates, and follow-ups (`#2`, `#3`…). Each delivery holds only what was known at its time.
- `cctv_playground/linking.py` (one event, one card) and `cctv_playground/routes.py` (shown first or agent first) decide what happens to each delivery. `AlertStore` gains append-only update rows.
- `agentlab/run_log.py` scores what the guard was shown, when it was shown, and writes `run_log.jsonl`.
- `evaluate.py` and `run_replay.py` get `--detector perception|oracle`.

**Tech Stack:** Python 3.15 (`.venv/bin/python`), pydantic-ai-slim 2.78, pytest, ffmpeg. Nothing new to install.

**Spec:** `docs/design/2026-12-04-perception-join-design.md`, the version with "Updates and follow-ups" in section 3 and the section 5 change (the report is drafted after the guard approves).

**Approved 4 December with four changes, now in this plan:**
1. Zone alerts wait for perception's first label (Task 2).
2. A label that changes to `confirmed` makes a follow-up (Task 2).
3. Two more KPIs in the Task 8 summary.
4. The files that already exist are committed before Task 1.

**Before Task 1:**
1. `git add` `scripts/run_perception.py`, `scripts/export_zones.py`, `site_profile.real.yaml`, `zones/real/` and `.gitignore`, then `git commit -m "join: site profile, zone export and perception run script"`. They are committed as they are; the run script already writes `origin` and `cost_usd` in `run.json`.
2. Save this plan as `docs/plans/2026-12-04-perception-join-plan.md` and commit it with the design doc: `git commit -m "join: design and plan"`.

## Global Constraints
- Write the tests first. All 260 existing tests keep passing. Existing test files only get new tests appended; no existing test is edited.
- No API call in any test. Every new test module that imports the agent sets `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False`. Nothing in this plan is a paid call. Ask before any paid call.
- `../../perception-prototype` is read-only. Never edit, commit or write there.
  - The fixture script runs on a scratch copy (Task 1).
  - `git -C ../../perception-prototype status --porcelain --ignored` is identical before and after.
- No imports from the perception code in `cctv_playground/`, `agentlab/` or `tests/`. Only `scripts/dump_pilot_fixtures.py` imports it, and it runs outside the tests.
- Work on branch `agent-integration`. One commit per task, with the message `join task N: <what>`. No push. No AI credit or co-author lines.
- No member names in files: write "perception" and "agent layer". No keys, videos, frames or board images are committed.
- The oracle path is unchanged:
  - `--detector oracle` is the default.
  - Oracle candidates have no `route` and `perception` and never go through linking or routes.
  - `INSTRUCTIONS` and `SAFETY_NOTE` in `agentlab/triage_agent.py` keep their text.
- Not built or changed here:
  - section 7 and section 8. Their files (`site_profile.real.yaml`, `scripts/export_zones.py`, `zones/real/`, `scripts/run_perception.py`) are committed as they are, before Task 1.
  - section 10;
  - the guard screen (`app.py` is unchanged).
- Times: everything perception gives is in video microseconds. Site time = `origin + timedelta(microseconds=t_us)`. Candidate times are ISO strings to the second, as in `OracleDetector`.

## Decisions taken here (the design leaves them to the builder)
1. The route belongs to perception candidates only. The oracle keeps its single agent route, so the stand-in results stay comparable.
2. An unknown perception class (for example `immobile`) keeps its class name as its kind, and is shown first with priority floor high. Nothing is dropped.
3. "Same type" in linking means the same perception class. A confirmed and an unconfirmed intrusion can therefore link.
4. A perception dismissal must rest on a successful `access_log`, `roster`, `ask_video` or `second_look` call in the trace. Otherwise the code escalates it with priority medium. This is the cited context of section 2.
5. A follow-up is a new alert row with `follows: <card alert id>`, so it gets its own verdict, trace and review. Updates go to the card.
6. Scoring zone kinds: `after_hours_person` and `after_hours_activity` both find `after_hours_person` and `after_hours_vehicle` labels, because perception has no vehicle class.
7. Hand-off reading: `run.json` gives `origin` (ISO, no time zone; if missing or null, the site camera's start is used) and `cost_usd` (if missing, 0). `scripts/run_perception.py` writes both. Images are at `<camera folder>/<board.path>`; the existing `.gitignore` keeps them out of git.
8. A follow-up made by a label alone (change 2) brings no new piece. Its `pieces`, used for its first seen time and for scoring, are then the latest piece known at that moment.

## Review Focus
1. **The answer that opens a fall or fight incident has `response_us` a little after `clock.incident_us`.** The first candidate must still carry its sentence. An answer is known at the earlier of its `response_us` and the `clock.incident_us` of the evidence with the same `key`. Test in Task 2.
2. **Gemini's sentences use gendered words** ("A man pushes a woman"). They are neutralised in candidates and in update rows. Pronouns stay, which is a limit of the existing `neutral()`. Test in Task 2.
3. **A perception class the playground does not know** is still shown to the guard. Test in Task 2.
4. **Triage raises an error on a shown-first alert or a follow-up.** The alert stays escalated with the guard, with state `agent failed`. An agent-first alert is escalated at priority medium. Test in Task 6.
5. **A delivery timed after the site end** is counted in `perception_alerts_not_released`, never dropped silently. Test in Task 9.

---

### Task 1: Pilot fixtures (Appendix A)

**Files:**
- Create: `scripts/dump_pilot_fixtures.py` (Appendix A, verbatim), and `tests/fixtures/perception/{incidents,status}_<source>.json`, 12 files.
- Test: `tests/test_perception_fixtures.py`

- [ ] **Step 1: Write the failing tests:**
  - `test_pilot_fixture_counts`: the classes per source are G509 `{"intrusion": 6}`, G299 `{}`, Rest_FallOnFloor `{"person_down": 2}`, Rest_SlumpOnFloor `{"person_down": 1}`, Rest_WiggleOnFloor `{"person_down": 2}` and Fight_OneManDown `{"fight": 2, "person_down": 2}`, 15 in all.
  - `test_fixtures_hold_no_local_paths`: no fixture text contains `/Users/` or a backslash. Every non-null `board.path` starts with `data/boards/`.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_perception_fixtures.py -q`. Expected: FAIL (no files).
- [ ] **Step 3:** Save the script verbatim. Run it on a scratch copy, never on the worktree. If it fails under Python 3.15, run the same command with `../../perception-prototype/.venv/bin/python`.
  ```bash
  P=../../perception-prototype; S=<scratchpad>/perception-copy
  git -C $P status --porcelain --ignored > <scratchpad>/before.txt
  mkdir -p $S/experiments && cp -R $P/src $S/ && cp -R $P/experiments/cv_filter $S/experiments/
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B scripts/dump_pilot_fixtures.py $S tests/fixtures/perception
  diff -r $P/experiments/cv_filter/pilot $S/experiments/cv_filter/pilot     # expected: no output
  git -C $P status --porcelain --ignored | diff - <scratchpad>/before.txt   # expected: no output
  ```
  The printed counts must match the design. If an answer is missing, the script stops with "not in the archive". Then stop and report: never pass a real client.
- [ ] **Step 4:** `.venv/bin/python -m pytest -q`. Expected: 262 pass.
- [ ] **Step 5:** `git commit -m "join task 1: pilot fixtures replayed from the archived answers"`

### Task 2: One incident as it was delivered (snapshot, deliveries, the `perception` field)

**Files:**
- Create: `cctv_playground/wording.py`, `cctv_playground/perception.py` (the pure functions)
- Modify: `agentlab/report_writer.py`
- Test: `tests/test_perception.py`

**Interfaces:**
- `cctv_playground/wording.py` takes over `GENDER_AGE_WORDS`, `ONE_PERSON`, `PEOPLE`, `PERSON_NOUN`, `PERSON_ADJECTIVE` and `neutral(text) -> str` from `agentlab/report_writer.py`.
  - `report_writer` imports them back under the same names (`# noqa: F401`), so its tests keep passing.
  - `GENDER_AGE` stays in `report_writer`.
- Produces, in `cctv_playground/perception.py`:
  - `US = 1_000_000`, `FOLLOW_UP_S = 120`
  - `URGENT = frozenset({"person_down", "fight", "unattended_object"})`, `ZONE = frozenset({"after_hours_person", "after_hours_activity"})`
  - `kind_of(cls: str, verification: str | None) -> str`:
    - `person_down` and `fight` map to themselves, `object_left` to `unattended_object`;
    - `intrusion` + `"confirmed"` gives `after_hours_person`; any other intrusion gives `after_hours_activity`;
    - an unknown class keeps its name.
  - `route_of(kind: str) -> str`: `"agent_first"` if the kind is in `ZONE`, otherwise `"shown_first"`.
  - `answer_time_us(answer: dict, evidence: list[dict]) -> int | None`: the earlier of `response_us` and the `clock.incident_us` of evidence items with the same `key` (Review Focus 1).
  - `state_at(incident: dict, t_us: int) -> dict` with:
    - `evidence`: items with `clock.incident_us <= t_us`;
    - `answers`: items with `answer_time_us <= t_us`;
    - `verification`: the last `notifications[kind == "label"].label` with `at_us <= t_us`, else None.
  - `ZONE_WAIT_S = 15` (the chain's request limit).
  - `release_us(incident: dict) -> int`:
    - for class `intrusion`: the first label notification's `at_us`, or `clock.incident_us + 15 s` if no label has arrived by then;
    - for any other class: `clock.incident_us`.

    Reason: the registry opens a zone alert at the rule's pre-alert, about 4 s before Gemini answers. Without the wait, every zone alert would reach the agent as `after_hours_activity` with no sentence.
  - `deliveries(incident: dict) -> list[dict]`, in time order. Each delivery is `{"type": "release" | "update" | "follow_up", "n": int, "at_us": int, "evidence": [...], "answers": [...], "label": str | None}`. It works on the incident's evidence, answers and label notifications:
    1. Group them by their own time.
    2. Everything at or before `release_us` is the release (`n = 1`).
    3. A later group is a follow-up (`n + 1`) when either:
       - it has a new evidence piece, at least `FOLLOW_UP_S` s after the last release or follow-up; or
       - its label changes to `"confirmed"`, whatever the time since the last release.
    4. Any other later group is an update, carrying the current `n`.
    5. Each delivery holds only its own new items.
  - `perception_field(incident: dict, t_us: int, origin: datetime, camera_dir: Path, pieces: list[dict]) -> dict`, with exactly these keys:
    - `id`, `cls`, `verification`, and `verdict`, `sentence` (the answer's `reason`) and `summary` from the latest answer known at `t_us`;
    - `zoom` (`board.zoom`), `image` (`str(camera_dir / board.path)` or None), `box_px` (`anchor_box_px`), `frame_size`, `whole_scene` (`full_frame`);
    - `pieces`: `[[start, end], …]` site-time ISO strings of the given evidence.

    `sentence` and `summary` pass through `neutral()`.

- [ ] **Step 1: Write the failing tests.** Hand-made incidents follow the shape of the G509 example in the perception alert format:
  - `test_kind_and_route_per_class`: the five rows of the section 2 table, plus `("immobile", None)`, which gives `"immobile"` and `shown_first` (Review Focus 3).
  - `test_state_at_cuts_the_future`: an incident with:
    - evidence at 190 s and 200 s;
    - answers responding at 194 s and 204 s;
    - a label `not_confirmed` at 194 s.

    At 190 s: 1 evidence item, 0 answers, verification None. At 195 s: 1 evidence item, 1 answer, `not_confirmed`.
  - `test_answer_known_with_its_evidence`: an answer with `response_us` 1 µs after the evidence of the same key is known at that evidence's time (Review Focus 1).
  - `test_deliveries_release_updates_follow_ups`: a `person_down` incident with evidence at 10, 20, 135 and 140 s, release at 10 s. This gives release n=1 at 10 s, an update at 20 s, a follow-up n=2 at 135 s and an update with n=2 at 140 s. A piece exactly 120 s after a release is a follow-up; one at 119.9 s is an update.
  - `test_zone_release_waits_for_the_first_label`: an intrusion with `incident_us` at 190 s:
    - with a label at 194 s, the release is at 194 s and holds the 194 s answer and the label;
    - with no label, the release is at 205 s;
    - with a first label at 207 s, the release is at 205 s and the label comes later.
  - `test_label_confirmed_after_release_makes_a_follow_up`: `not_confirmed` at release, then `confirmed` 30 s later with no new piece, gives a follow-up n=2 at that time.
  - `test_answer_or_non_confirming_label_alone_never_makes_a_follow_up`
  - `test_g509_releases_carry_label_and_sentence`: each of the 6 G509 releases has a non-null `verification` and a non-empty `sentence`.
  - `test_deliveries_lose_nothing_on_the_fixtures`, for every fixture incident:
    - the first delivery's `at_us == release_us(incident)`;
    - the times never go down;
    - the delivered evidence and answers are exactly the incident's, each once;
    - the label after the last delivery equals `verification`.
  - `test_fall_and_fight_fixtures_have_their_sentence_at_release`: for every `person_down` or `fight` fixture incident, the release's `perception_field` has a non-empty `sentence`.
  - `test_perception_field_keys_and_image`: the exact key set. `image == str(camera_dir / "data/boards/G509/<sha>.jpg")`, and `box_px`, `whole_scene` and `frame_size` come from the incident.
  - `test_sentences_are_neutral`: the reason "A man pushes a woman to the floor." gives "A person pushes a person to the floor."
- [ ] **Step 2:** Run `tests/test_perception.py`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement `wording.py`, the move in `report_writer.py`, and the functions above.
- [ ] **Step 4:** `.venv/bin/python -m pytest -q`. Expected: all pass, `tests/test_report_writer.py` included.
- [ ] **Step 5:** `git commit -m "join task 2: perception incidents as delivered: snapshot, updates, follow-ups"`

### Task 3: `PerceptionDetector` (the hand-off folder)

**Files:**
- Modify: `cctv_playground/perception.py`
- Create: `tests/perception_helpers.py`
- Test: `tests/test_perception_detector.py`

**Interfaces:**
- Consumes the Task 2 functions.
- Produces `PerceptionDetector(site: Site, run_dir: str | Path, already_fired: set[str] | None = None)`:
  - It reads `<run_dir>/<camera>/incidents.json` and `run.json`.
  - A folder that is not a site camera stops with `SystemExit("perception_runs folder <name> is not a camera of <site name>: <ids>")`.
  - It never reads `site.labels`.
  - `poll(now: datetime) -> list[dict]` returns, in time order, every delivery due by `now` and not yet in `fired`, and adds them to `fired`. Ties are ordered by camera, perception id, then n. Two shapes:
    - **Candidate** (release or follow-up):
      - `candidate_id` is `f"{camera}-{pid}"`, or `f"{camera}-{pid}#{n}"` for n ≥ 2;
      - `camera_id`, `zone` (from the site), `kind` and `route` (from `kind_of`/`route_of` with the verification at that moment);
      - `first_seen` (earliest delivered piece start) and `detected_at` (delivery time);
      - `perception` (`perception_field` with this delivery's pieces);
      - follow-ups also carry `follow_up_of: f"{camera}-{pid}"`.
    - **Update:**
      - `update_id` is `f"{camera}-{pid}@{at_us}"`, and `update_of` is `f"{camera}-{pid}"`;
      - `camera_id`, and `at` (ISO);
      - `perception`: `{"id", "pieces", "answers": [{"verdict", "zoom", "sentence", "summary"}], "verification"}`, with sentences neutralised.
  - `due_times() -> list[datetime]` (sorted, distinct), `not_released() -> list[str]` (ids still unfired), `cost_usd: float` (sum of `run.json` `cost_usd`).
- `tests/perception_helpers.py`:
  - `handoff(root: Path, cameras: dict[str, str], origins: dict[str, str] | None = None) -> Path` copies `incidents_<source>.json` into `<root>/run/<camera>/incidents.json` and writes `run.json` `{"camera", "origin", "cost_usd": 0.0}`;
  - `memory_site(cameras: dict[str, float], start="2026-01-10T02:00:00") -> Site` builds a `Site` with no video.

- [ ] **Step 1: Write the failing tests:**
  - `test_release_never_early`: at `origin + release_us - 1 µs`, the first Fight_OneManDown incident is not in `poll`; at `origin + release_us`, it is.
  - `test_poll_returns_each_delivery_once_in_time_order`: candidates and updates from three fixture cameras; `already_fired` skips them on restart.
  - `test_candidates_do_not_depend_on_labels`: the same output with a site with labels and one without.
  - `test_candidate_never_holds_later_answers`: a candidate's `perception` equals `perception_field` at its own time, and nothing of a later answer is in its JSON.
  - `test_origin_from_run_json_else_camera_start`
  - `test_unknown_camera_folder_stops`
  - `test_empty_incidents_give_nothing` (G299).
  - `test_follow_up_ids_and_link_to_first`: a hand-made long incident gives `CAM-A-X-0001`, then `CAM-A-X-0001#2`, whose `follow_up_of == "CAM-A-X-0001"`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite passes.
- [ ] **Step 5:** `git commit -m "join task 3: PerceptionDetector reads the hand-off folder"`

### Task 4: Update rows in `AlertStore`

**Files:**
- Modify: `cctv_playground/alerts.py`
- Test: `tests/test_alert_store.py`

**Interfaces:**
- `updates.jsonl` sits beside `alerts.jsonl`. It is only appended to; `alerts.jsonl` rows are never rewritten.
- `update(alert_id: str, kind: str, fields: dict, site_time: datetime) -> dict` appends `{"alert_id", "kind", "site_time", **fields}`. `kind` is one of `"agent"`, `"attach"` or `"perception"`. An unknown alert or kind raises `ValueError`.
- `all()` applies the update rows in file order:
  - `agent`: the fields replace the alert's keys, and `updated` is set to the row's site time;
  - `attach`: `fields["candidate"]` is appended to `attached`, and `title` is set to `fields["title"]`;
  - `perception`: `{"site_time", **fields}` is appended to `updates`.

  Status is computed from the merged verdict, as today.
- `handled_candidates()` also returns attached candidate ids and `update_id`s.
- `card_of(candidate_id: str) -> str | None`: the id of the alert (without `follows`) whose candidate has that id or has attached it.
- `clear()` also removes `updates.jsonl`.

- [ ] **Step 1: Write the failing tests:**
  - `test_store_without_updates_reads_as_before`
  - `test_agent_update_merges_and_later_rows_win`: `alerts.jsonl` keeps 1 line.
  - `test_attach_lists_candidates_and_marks_them_handled`
  - `test_perception_updates_listed_in_order`
  - `test_checking_alert_is_open`
  - `test_update_of_unknown_alert_raises`
  - `test_card_of_finds_own_and_attached`
  - `test_clear_removes_updates`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite passes (`test_review.py` and `test_audit.py` unchanged).
- [ ] **Step 5:** `git commit -m "join task 4: append-only update rows in the alert store"`

### Task 5: Linking (one event, one card)

**Files:**
- Create: `cctv_playground/linking.py`
- Test: `tests/test_linking.py`

**Interfaces:**
- `LINK_WINDOW_S = 60`
- `boxes_overlap(a: list | None, b: list | None) -> bool`: positive-area intersection of `[x0, y0, x1, y1]`. None is False.
- `linked(a: dict, b: dict) -> bool` (two candidates with `perception`). It needs the same camera and `abs(first_seen difference) <= 60 s`, and then one of:
  - the same `perception.cls` and exactly one `whole_scene`;
  - both kinds in `URGENT`, kinds different, and (`whole_scene` on either, or `boxes_overlap`).
- `find_card(candidate: dict, alerts: list[dict]) -> str | None`:
  - only for first candidates (no `follow_up_of`);
  - looks at alerts without `follows`, comparing against each alert's own candidate and its `attached`;
  - returns the earliest match's alert id.
- `CARD_TITLES = {"fight": "Fight", "person_down": "Person on the floor", "unattended_object": "Unattended object", "after_hours_person": "Person in a closed zone", "after_hours_activity": "Movement in a closed zone"}`, in that order.
- `title(kinds: list[str]) -> str`:
  - distinct kinds, in `CARD_TITLES` order, with unknown kinds last;
  - the first title as is, the rest lower-cased, joined with ", ";
  - an unknown kind becomes `kind.replace("_", " ").capitalize()`.

- [ ] **Step 1: Write the failing tests:**
  - `test_zoom_and_whole_scene_of_one_type_link`
  - `test_two_zooms_or_two_whole_scenes_of_one_type_do_not_link`
  - `test_fight_and_person_down_link_on_overlap_or_whole_scene`, and not when the boxes are apart.
  - `test_touching_boxes_do_not_overlap`: `[0,0,10,10]` and `[10,0,20,10]`.
  - `test_zone_and_urgent_never_link`
  - `test_60_s_links_61_s_does_not`
  - `test_other_camera_never_links`
  - `test_find_card_checks_attached_and_takes_the_first_card`
  - `test_title_fight_person_on_the_floor`: `title(["person_down", "fight"]) == "Fight, person on the floor"`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite passes.
- [ ] **Step 5:** `git commit -m "join task 5: link alerts of one event into one card"`

### Task 6: Routes and the alert record

**Files:**
- Create: `cctv_playground/routes.py`
- Modify:
  - `cctv_playground/triage_stub.py`: `AFTER_HOURS` gains `after_hours_activity`; `KIND_LABELS` gains `"fight": "Fight"` and `"after_hours_activity": "Movement in a closed zone"`.
  - `agentlab/actions.py`: `fight` maps to `NEAREST_GUARD`, `after_hours_activity` to `GUARD_ON_DUTY`.
- Test: `tests/test_routes.py`; append to `tests/test_actions.py`.

**Interfaces:**
- Consumes `AlertStore.update` and `card_of` (Task 4), `linking.find_card` and `title` (Task 5), and the candidate and update shapes (Task 3).
- `PRIORITY_FLOOR = {"person_down": "high", "fight": "high", "unattended_object": "medium"}`. An unknown shown-first kind gets `"high"`.
- `SHOWN_FIRST_NOTE = " [Rule: shown-first alerts stay with the guard; the agent adds context only.]"`
- `CONTEXT_TOOLS = ("access_log", "roster", "procedures", "ask_video", "second_look")`
- `checking_record(candidate) -> dict`:
  - `{"verdict": "escalate", "priority": <floor>, "state": "checking", "route": "shown_first", "title": title([kind]), "linked_to": None}`;
  - `evidence` is `[image]` if the file exists, else `[]`;
  - `reason` is `f"Perception: {sentence}"`, or `"Perception alert, no sentence yet."`, followed by `" The agent is checking the site context."`.
- `enforce_shown_first(candidate, verdict: dict) -> tuple[dict, list[str]]` returns the fields of the `agent` update:
  - `state: "checked"`, `verdict: "escalate"`;
  - `priority`: the higher of the agent's and the floor;
  - `reason` (plus `SHOWN_FIRST_NOTE` when the agent gave anything other than escalate);
  - `evidence`;
  - `links: [linked_to]` (or `[]`), and `agent_verdict`.

  The overrides are `["shown first"]` or `[]`.
- `handle(item, store, triage_fn, make_tools: Callable[[], AgentTools], now: Callable[[], datetime], keep: Callable[[str, dict], dict] | None = None) -> dict` returns `{"action": "update" | "attach" | "shown_first" | "agent_first", "alert_id": str}`:
  - **update item:** a `perception` row on `store.card_of(update_of)`.
  - **first candidate that `find_card` links:** an `attach` row with `title` over all of the card's kinds. No agent run.
  - **otherwise, by `route`:**
    - `shown_first`: `store.add(candidate, checking_record, [], now())`. Then the triage, with open alerts other than this one. Then an `agent` row with `enforce_shown_first` + `trace` + `context` (the successful `CONTEXT_TOOLS` steps) + `overrides`.
    - `agent_first`: `store.add(candidate, {**verdict, "state": "checked", "route": "agent_first", "title": ...}, trace, now())`.
  - A follow-up skips linking. Its alert row gets `follows: store.card_of(follow_up_of)`.
  - If `triage_fn` raises:
    - a shown-first alert gets an `agent` row `{"state": "agent failed", "reason": "Agent could not finish: <error>. The alert stays with the guard."}`;
    - an agent-first alert is stored as `escalate`, priority medium, with the reason `"Agent could not finish: <error>. Passed to a person."`.
  - `keep(candidate_id, verdict)`, when given, replaces the verdict before it is stored. `evaluate` uses it for evidence copies.

- [ ] **Step 1: Write the failing tests.** They use fake triage functions and a fake `make_tools` whose object has `trace = []`:
  - `test_shown_first_is_in_the_store_before_the_agent_runs`: the fake reads the store and sees `state == "checking"`.
  - `test_agent_cannot_dismiss_a_shown_first_alert`: fight + dismiss/low gives escalate/high; unattended_object gives medium; `agent_verdict == "dismiss"`; overrides `["shown first"]`.
  - `test_agent_link_on_a_shown_first_alert_becomes_context`: `links == ["A-001"]`, `linked_to is None`, the verdict is escalate.
  - `test_agent_first_as_today`: a dismissal stays a dismissal, with 1 alert row and no update row.
  - `test_linked_candidate_attached_without_an_agent_run`
  - `test_follow_up_gets_its_own_row_and_follows_the_card`
  - `test_update_goes_to_the_card_of_an_attached_incident`
  - `test_triage_failure_keeps_the_alert_with_the_guard` (Review Focus 4), for both routes.
  - `test_open_alerts_for_the_agent_exclude_the_card_itself`
  - `test_actions_for_fight_and_activity` (in `test_actions.py`).
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite passes.
- [ ] **Step 5:** `git commit -m "join task 6: shown-first and agent-first routes, updates and follow-ups"`

### Task 7: Agent changes and the fight rule

**Files:**
- Modify:
  - `agentlab/triage_agent.py`, `agentlab/video_check.py`
  - `cctv_playground/triage_stub.py` (`NEVER_DISMISS` gains `fight`)
  - `context/procedures.md`, plus `context/real/procedures.md` written by `make_real_site.procedures_text()`
- Test: append to `tests/test_triage_agent.py`, `tests/test_video_check.py` and `tests/test_actions.py`.

**Interfaces:**
- `PERCEPTION_INSTRUCTIONS: str`, a separate text used for candidates with `perception`. It holds these sentences verbatim (the tests flatten whitespace), and the implementer writes the rest:
  1. "The perception chain has already looked at the video. Its answer is in the task: start from it, not from ask_video."
  2. "Use ask_video or second_look only in three cases: a zone alert with no person confirmed (event type after_hours_activity), an unattended object alert, or when the perception answer and the site context disagree."
  3. "An alert marked shown first is already on the guard's screen. You cannot dismiss or delay it: give escalate, with the context you checked (access log, roster, neighbouring alerts), a priority and a reason."
  4. "person_down and fight alerts are always escalated with priority high."
  5. "Dismiss only a zone alert, and only when the access log, the roster or the video explains it. The reason cites it: the door and time of the badge, the roster entry, or what the video shows."
  6. 'The reason never mentions gender, age or ethnicity, even when the perception answer or ask_video's answer does; write "a person".'

  It keeps the tool-usage and linking paragraphs of `INSTRUCTIONS` in substance.
- `build_agent(model=BRAIN_MODEL, instructions: str = INSTRUCTIONS)`.
- `AgentTriage.perception_agent`, built with `PERCEPTION_INSTRUCTIONS`. `__call__` picks it when `"perception" in candidate`.
- `task_message`, for a perception candidate:
  - The first line is "The perception chain raised this alert. Check it and give your verdict."
  - After "Detected at", it adds:
    - `- Route: shown first (already on the guard's screen)` or `- Route: agent first (the guard sees it only if you escalate)`;
    - `- Perception: class <cls>, person check <verification or none>, model verdict <verdict or none yet>, <whole scene | zoom Zn>`;
    - `- Perception sentence: "<sentence or none yet>"`;
    - `- Perception scene summary: "<summary or none>"`;
    - for a follow-up, `- Follow-up of <follow_up_of>: the same perception alert, still active`.

  No image path and no box.
- `apply_rules`:
  - `SAFETY_NOTES = {"fight": " [Rule: fight alerts always go to a person, priority high.]"}`, used instead of `SAFETY_NOTE` for that kind.
  - For perception candidates only, a dismissal with no successful `access_log`, `roster`, `ask_video` or `second_look` step in the trace becomes escalate/medium, with `UNCITED_NOTE = " [Rule: a dismissal must rest on the access log, the roster or the video; sent to a person.]"` and the override `"uncited dismissal"`.
- `video_check.ACCEPTED_TYPES = {"after_hours_activity": ("after_hours_person", "after_hours_vehicle")}`. It is used by `escalation_reason` and `first_video_answer`.
- Rule 8, appended to `context/procedures.md`: "8. Fight: always alert, priority high, whatever the time and whoever it is. Never dismissed automatically."

- [ ] **Step 1: Write the failing tests:**
  - `test_perception_instructions_rules`: the 6 sentences.
  - `test_task_message_with_perception`: the lines above. The message has no `real`, no label note and no image path.
  - `test_perception_candidate_uses_the_perception_agent`: `triage.agent` is overridden with a model that fails the test if called, and `perception_agent` with `scripted(("OUTPUT", …))`.
  - `test_apply_rules_fight_always_high`
  - `test_uncited_dismissal_of_a_perception_alert_goes_to_a_person`, `test_cited_dismissal_stands`, and `test_oracle_dismissal_needs_no_citation`.
  - `test_activity_alert_accepts_person_or_vehicle`: in `test_video_check.py`.
  - `test_kit_and_real_procedures_have_rule_8`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Write the real procedures with `.venv/bin/python -c "import sys; sys.path[:0]=['scripts']; import make_real_site as m; open('context/real/procedures.md','w').write(m.procedures_text())"`. `git diff context/` must show only rule 8, in both files.
- [ ] **Step 4:** Full suite passes. All existing `INSTRUCTIONS` tests are unchanged.
- [ ] **Step 5:** `git commit -m "join task 7: the agent starts from the perception answer; fight rule"`

### Task 8: Scoring and the run log

**Files:**
- Create: `agentlab/run_log.py`
- Test: `tests/test_run_log.py`

**Interfaces:**
- `TOLERANCE_S = 10`
- `FINDS = {"after_hours_person": {"after_hours_person", "after_hours_activity"}, "after_hours_vehicle": {"after_hours_person", "after_hours_activity"}, "person_down": {"person_down"}, "fight": {"fight"}, "unattended_object": {"unattended_object"}}` (label type to the card kinds that find it).
- `card_rows(alerts: list[dict], stats: dict | None) -> list[dict]` builds one row per alert without `follows`, from `store.all()`.
  - Row keys: `card`, `perception_ids`, `camera`, `kind`, `kinds`, `title`, `route`, `perception_time`, `guard_visible`, `agent_s`, `verdict`, `priority`, `dismissed_by` (`"agent"` or None), `reason`, `tools`, `cost_usd`, `follow_ups`, `shown`, `matched_labels`.
  - `follow_ups` is a list, one entry per follow-up: `{alert, candidate_id, perception_time, guard_visible, agent_s, verdict, priority, dismissed_by, reason, tools, cost_usd}`.
  - `shown` is a list of `{"row": "release" | "attach" | "update" | "follow_up", "at", "visible", "spans"}`. It is what the guard was shown, when:
    - a triaged row (card or follow-up) is visible at `detected_at` if shown first; at `detected_at + agent_s` (0 if None) if agent first and it reached a person (escalate, or linked to an alert that reached a person); otherwise never;
    - an attach or update row at time `u` is visible at `max(u, V)`. `V` is the visible time of the card's latest triaged row released at or before `u`, if that row reached a person. Otherwise it is never visible.
    - `spans` are the pieces that row delivered.

  `cost_usd` is the card's agent cost plus its follow-ups', or None without stats.
- `score(rows: list[dict], labels: list[Label]) -> dict` returns `{"summary", "events", "unmatched"}`.
  - A label is found by a card on its camera when one of the card's kinds is in `FINDS[label.type]` and a `shown` span overlaps `[start - 10 s, end + 10 s]`.
  - Found entries must be visible for reached and time to alert. Time to alert is the first visible overlapping entry minus `label.start`, the minimum over cards. Matching for `matched_labels` and `unmatched` ignores visibility.
  - Each event row: `event, camera, type, first_seen, real, verdict` (of the matching card, else `"missed by perception"`), `reached_a_person, correct, time_to_alert_s, cards`.
  - Summary keys:
    - `perception_alerts` (distinct perception ids), `candidates` (first deliveries + follow-ups), `cards`, `follow_ups`, `updates`;
    - `alerts_sent_to_a_person` (triaged rows that reached a person), `alerts_reduction_pct` (1 − sent/candidates);
    - `cards_reaching_a_person` (cards whose release or any follow-up reached a person), `reduction_vs_perception_pct` (1 − cards_reaching_a_person/perception_alerts);
    - `real_events_kept_pct`, `urgent_events_kept_pct`, `missed_urgent_events` (real labels of `URGENT` types not reached), `median_time_to_alert_s`;
    - `unmatched_cards`, `agent_cost_usd`.

  There is no "false alerts" key.
- `write(path: Path, rows: list[dict]) -> None` writes JSON lines. An existing file raises `SystemExit(f"{path} already exists.")`. `read(path) -> list[dict]`.

- [ ] **Step 1: Write the failing tests:**
  - `test_label_found_within_10_s`: a gap of 9 s finds the label, 11 s does not.
  - `test_kind_and_camera_must_match`
  - `test_zone_cards_find_vehicle_and_person_labels`
  - `test_time_to_alert_shown_first_vs_agent_first`: shown first is `release − start`; agent first escalated is `release + agent_s − start`.
  - `test_label_found_through_an_update_takes_the_update_time`
  - `test_label_found_through_a_follow_up_takes_its_visible_time`
  - `test_updates_on_a_dismissed_card_are_not_shown`: the label is found but not reached. A later escalated follow-up makes the next updates visible.
  - `test_unmatched_cards_listed_apart`
  - `test_urgent_kept_and_missed`
  - `test_cards_reaching_a_person_and_reduction_vs_perception`: a dismissed card whose follow-up escalates counts once.
  - `test_card_row_keys`
  - `test_run_log_round_trip_gives_the_same_kpis`
  - `test_write_refuses_an_existing_log`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite passes.
- [ ] **Step 5:** `git commit -m "join task 8: score what the guard was shown; run_log.jsonl"`

### Task 9: `--detector perception|oracle` in `evaluate.py` and `run_replay.py`

**Files:**
- Modify: `evaluate.py`, `run_replay.py`
- Test: `tests/test_perception_run.py`

**Interfaces:**
- `evaluate.run_perception(index: str, perception_run: str | Path, triage_fn=None, keep_run: bool = False) -> dict` returns `{"summary", "events", "cards", "unmatched"}`.
  1. Loop over `detector.due_times()`. Jump the in-memory clock to each time (capped at the site end), then `routes.handle` every item from `poll`.
  2. In agent runs, `keep` copies evidence (`audit.keep_evidence`), and one `audit.verdict_entry` is written per triaged row, after its `agent` update.
  3. At the end:
     - `rows = run_log.card_rows(store.all(), stats)`, then `score(rows, site.labels)`;
     - the summary gains `perception_cost_usd` (`detector.cost_usd`), `total_cost_usd` and `perception_alerts_not_released` (`len(detector.not_released())`);
     - with a run folder, `run_log.write(run_dir / "run_log.jsonl", rows)`.
- `evaluate.main`:
  - `--detector {oracle,perception}` (default `oracle`), and `--perception-run DIR`.
  - Perception without a folder stops with "--detector perception needs --perception-run <folder>".
  - `--repeats > 1` with perception stops with "--repeats works with --detector oracle only for now."
  - `print_cards(result)` prints one line per card: id, camera, title, route, verdict, priority, perception time, guard-visible time, labels. Then a "Not matched to a label (check by eye):" list.
- `run_replay.py`: `--detector` and `--perception-run`.
  - `tick(now, detector, store, make_tools, clock_now) -> list[str]` handles one poll, through `routes.handle` for perception and through the current code for the oracle, and returns the printed lines. `main` calls it.
  - The detector gets `already_fired=store.handled_candidates()`.

- [ ] **Step 1: Write the failing tests.** A module fixture builds a site with `scripts/build_site.py` from ffmpeg colour clips, as in `conftest.site_dir`:
  - CAM-A, 60 s, gets Fight_OneManDown; CAM-B, 60 s, gets Rest_FallOnFloor; CAM-C, 1200 s, gets G509.
  - Labels are written from the fixtures' first pieces before the build: one real fight label and one look-alike `person_down` label far from any alert.
  - CAM-C's `run.json` origin is shifted so that the last G509 incident is due after the site end.

  The tests:
  - `test_stub_perception_run_end_to_end`:
    - every fight and person_down card is escalated;
    - no alert row holds a label id, a label note or `real`;
    - the summary has every Task 8 key;
    - the fight label is reached, with `time_to_alert_s` equal to its card's release minus the label start;
    - the look-alike label is correct and not reached.
  - `test_deliveries_after_the_site_end_are_counted` (Review Focus 5).
  - `test_agent_perception_run_keeps_the_run_log`: a scripted `AgentTriage` (FunctionModel outputs escalate, `FakeChecker`) with a `run_dir`:
    - `run_log.jsonl` has one line per card;
    - `audit.jsonl` has one verdict entry per triaged row;
    - `score(read(...), labels)["summary"]` equals the returned summary, apart from the perception cost keys.
  - `test_main_needs_perception_run` and `test_repeats_need_oracle`.
  - `test_run_replay_tick_with_perception`: two ticks on the stub give the expected printed lines and no duplicates.
  - `test_oracle_default_unchanged`: `evaluate.run(index)` on `site_dir` gives the same summary as `main` without `--detector`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `.venv/bin/python -m pytest -q`. Expected: all pass, 260 + new.
- [ ] **Step 5:** `git commit -m "join task 9: --detector perception in evaluate.py and run_replay.py"`

## Verification (end to end, free)
1. `.venv/bin/python -m pytest -q`: all pass, and no test touches the network.
2. Free stub run on the fixtures: build a hand-off folder with `tests/perception_helpers.handoff` into the scratchpad and the test site, then `.venv/bin/python evaluate.py --index <site>/index.json --detector perception --perception-run <run>`. The card table, the "Not matched" list and the summary print. Fight and fall cards are escalated.
3. `git -C ../../perception-prototype status --porcelain --ignored` is unchanged from before Task 1.
4. `git log --oneline` shows the two `join:` commits, then `join task 1` to `join task 9`. Nothing is pushed.
5. Final review: one fresh reviewer reads the whole branch diff against the design and this plan.

## Execution
I recommend running it natively: I implement every task in this session, then one fresh reviewer checks the whole branch. The tasks depend tightly on each other's interfaces (detector → store → routes → run log), and you review each batch.
