# Perception Join, Session 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix what the first joined agent run (`runs/triage/20261204-105733`) showed:
- the agent misread perception's words;
- it added conditions of its own to procedure 1;
- the hall's records did not match its footage;
- object hints were never delivered;
- `--repeats` was refused with perception;
- two scoring words were wrong.

**Architecture:**
- The agent's task and `PERCEPTION_INSTRUCTIONS` explain perception's image regions. They name the closed zone from a site profile given with `--site-profile`, and state procedure 1 as written.
- `PerceptionDetector` also reads `status.json` and `calls.json`, and turns object hints into agent-first `unattended_object` candidates.
- `apply_rules` lets a hint be dismissed only after a `second_look`.
- `run_log.score` gains "no alert" and "absorbed".
- `evaluate.py` repeats perception runs and prints the time to alert.

**Tech Stack:** Python 3.15 (`.venv/bin/python`), pydantic-ai-slim, pytest, ffmpeg. Nothing new to install.

**Spec:**
- `docs/design/2026-12-04-perception-join-design.md`, `docs/plans/2026-12-04-perception-join-plan.md` (session 1);
- the six items of the session 2 request (4 December).

**Approved 4 December with two changes, now in this plan:**
1. Hint candidates are not perception alerts (decision 6, Task 4).
2. A late hint of a group makes a follow-up (decision 3, Task 3).

**Before Task 1:** save this plan as `docs/plans/2026-12-04-perception-join-session2-plan.md`, then `git commit -m "join s2: plan"`.

## What the run showed (the evidence for each item)
- **A-001 (CAM-03, Hall)** was escalated because "the roster does not say whether cleaners may enter Z1" and "only one swipe is recorded for two staff". Z1 is a zoom of perception's image, and "forbidden zone" is perception's name for the closed zone. The second reason is a condition procedure 1 does not have. (Items 1 and 2.)
- **The hall footage** shows a seated event of about 15 people, but the roster says 2 cleaning staff. (Item 3.)
- **CAM-05:** `status.json` holds one `object_hint` (window 53, piece 13:58:50 to 13:59:00, "A bag is left unattended…"), and the real `unattended_object` label starts at 13:58:57. No candidate was made. (Item 4.)
- **CAM-01-3** (look-alike: the weekend guard's car at 13:54:19) is found only through updates of A-002, which was escalated for the red pickup. Today it scores as wrong. (Item 6.)

## Global Constraints
- **Tests are written first.** All 375 existing tests keep passing. Existing test files only get new tests appended, and no existing test is edited, with two exceptions:
  - Item 3: a test asserting the old hall roster or badge text may be edited. None is expected: `test_real_site.py` asserts "roster" in the CAM-03 note and 3 roster rows, and both still hold.
  - `tests/test_perception_run.py::test_repeats_need_oracle` is deleted and replaced in Task 6 (approved 4 December).
- **No API call in any test.** Every new test module that imports the agent sets `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False`. Nothing in this plan is a paid call. Ask before any paid call.
- **Read-only inputs:**
  - `../../perception-prototype` is read-only. Nothing in this plan reads it.
  - `perception_runs/` is read, never written.
  - No imports from the perception code.
- **Git:** work on branch `agent-integration`. One commit per task, with the message `join s2 task N: <what>`. No push. No AI credit or co-author lines.
- **No member names** in files, no keys, and no videos, frames or board images are committed.
- **The oracle path is unchanged:**
  - `INSTRUCTIONS` and `SAFETY_NOTE` keep their text;
  - `task_message` for oracle candidates is unchanged;
  - `evaluate.run` results are unchanged. Only the printed table gains a column, for both detectors.
- **Not changed here:**
  - `app.py`, `run_replay.py`, `scripts/run_perception.py`, `scripts/export_zones.py`, `site_profile.real.yaml` and the design doc;
  - the session-1 summary key set. An existing test pins the exact keys, so no summary key is added.
- **Times:** hint times are video microseconds, and site time is `origin + t`. This is the same rule as session 1.

## Decisions taken here (the request leaves them to the builder)
1. **The profile** is given with `evaluate.py --site-profile <file>`.
   - Without it, the task says the closed zone is not named.
   - A profile that names a camera the site does not have stops the run.
2. **"This zone" in procedure 1** is the camera's zone: the task's `zone` and the roster's `zones` column. The closed zone is part of it, so a roster entry for "Hall" covers "Hall floor and stands".
3. **Hint timing.**
   - A hint holds no piece span. Its span comes from `calls.json` (`calls[].start_us/end_us`, matched by `key`).
   - A hint is known at its `t_us`.
   - Hints on one camera form one group when consecutive piece starts are at most 60 s apart. The groups are chained, like perception's own 60 s gap for zone alerts.
   - The group's candidate is released 30 s after the first hint's piece ends, with every hint of the group known by then.
   - A later hint of the group whose `t_us` is `FOLLOW_UP_S` (120 s) or more after the last candidate released for that group is a **follow-up** (`<id>#2`, `#3`…). It is triaged again with a new second look, like zone follow-ups.
     - Like the release, it waits until 30 s after its own piece ends, so its second look sees those 30 s.
     - It holds every hint of the group known by then.
   - Any other later hint is an update on that card, at its own `t_us`, carrying the current candidate number.
   - On the real G299 timing, no group lasts long enough to make a follow-up (the latest update comes 53 s after its release). The follow-up test therefore uses the G299 hints re-timed to one 200 s chain.
4. **The hint candidate:**
   - id `<camera>-hint-<first window, 4 digits>`, and `#n` for a follow-up;
   - kind `unattended_object`, route `agent_first`, `perception.cls == "object_hint"`.

   Hints never link, and nothing links onto a hint card: a fall next to a hint must get its own shown-first card.
5. **Dismissing a hint.** A hint dismissal must rest on a successful `second_look` in the trace; otherwise the code escalates it at priority medium. The instructions say to call `second_look` first, because an `ask_video` on an object kind uses the strong model, and `second_look` is then refused.
6. **Hints in the KPIs.** Hint candidates are not perception alerts.
   - `perception_alerts` stays the count of distinct perception incidents, so the baseline of `reduction_vs_perception_pct` is what the perception chain alone would show the guard.
   - Hint cards still count in `candidates`, `cards`, `alerts_sent_to_a_person` and `cards_reaching_a_person`. The reduction can therefore go down when a hint reaches a person.
   - No summary key is added.
   - `score()` sees only run-log rows, whose keys are pinned by an existing test. It recognises a hint by the id format this plan defines: `perception.is_hint_id`.
7. **"absorbed"** applies to a look-alike when every visible entry that overlaps it is an `update` row. Attach, release and follow-up rows do not count.
   - The event row has verdict `"absorbed"`, `reached_a_person` True and `correct` None.
   - A real event is never absorbed.
   - The median time to alert is unchanged.
8. **"no alert"** is the verdict of a look-alike that no entry overlaps. A real event with none stays `"missed by perception"`.
9. **Regenerating the real site.** Item 3 is regenerated without re-encoding the sequence videos, because the perception run was made on the current site videos.
   - `site_real/index.json` is not rebuilt. Its CAM-03 note stays old until the next build.
   - Triage and scoring never read notes.

## Review Focus
1. **A fall on a camera with an open hint card** (within 60 s, on the whole scene) gets its own shown-first card. It is never attached to the agent-first hint card. Test in Task 3.
2. **The agent calls `ask_video` before `second_look` on a hint**, so the second look is refused, and then dismisses. The alert goes to a person. Test in Task 4.
3. **A run folder with no `status.json`**, or one with no hints (pilot fixtures, older runs), gives the same deliveries as before and no error. A hint with no call in `calls.json` stops with a message naming the camera and the key. Tests in Task 3.
4. **A hint released after the site end** is counted in `perception_alerts_not_released`. Test in Task 3.
5. **A real event found only through updates** is never absorbed: it keeps its verdict and counts as kept. Test in Task 5.

---

### Task 1: The hall's records match its footage (item 3)

**Files:**
- Modify: `scripts/make_real_site.py`, `context/real/roster.csv`, `context/real/access_log.csv`, `site.real.yaml` (regenerated)
- Test: append to `tests/test_real_site.py`

**Interfaces:**
- The first `ROSTER` row becomes exactly:
  `13:00,15:00,Hall booking (event of about 20 people),Event booking,Hall,The event organiser opens the hall door; guests enter with the organiser`
- The first `ACCESS_LOG` row becomes `13:41:05,Hall door,B-1107,Event organiser,granted`.
- `CONTEXT_LOOKALIKES[(G330, 0.0)]` becomes `"hall booked on the roster for an event of about 20 people, 13:00-15:00; organiser badge at the hall door 13:41:05"`.
- Split out of `main()`, which calls them with unchanged output:
  - `probe_offsets(paths: list[str]) -> list[float]` = `sequence_offsets([probe(ROOT / p)["duration"] for p in paths], GAP_S, LEAD_S)`. It probes and never encodes.
  - `write_context(ctx: Path = ROOT / "context" / "real") -> None`
  - `write_site_yaml(cfg: dict) -> None`

- [ ] **Step 1: Write the failing tests**
  - `test_hall_is_booked_for_an_event`:
    - `ROSTER` has 3 rows;
    - the Hall row has `(start, end, zones) == ("13:00", "15:00", "Hall")` and "about 20 people" in `who`;
    - no row of `ROSTER` or `ACCESS_LOG` contains "Clean".
  - `test_hall_badge_is_the_event_organiser`: the 13:41:05 row has door `Hall door`, holder `Event organiser` and result `granted`.
  - `test_hall_lookalike_note_names_the_booking`: the first CAM-03 label note from `site_config(...)` contains "event of about 20 people" and "organiser".
  - `test_committed_real_context_matches_the_script`: the files in `context/real/` equal `ROSTER`, `ACCESS_LOG` and `procedures_text()`.
- [ ] **Step 2:** `.venv/bin/python -m pytest tests/test_real_site.py -q`. Expected: the 4 new tests FAIL.
- [ ] **Step 3:** Edit the script, then regenerate without encoding:
  `.venv/bin/python -c "import sys; sys.path[:0]=['scripts']; import make_real_site as m; m.write_context(); m.write_site_yaml(m.site_config(m.probe_offsets(m.CAUCAFALL), m.probe_offsets(m.G421)))"`
  - `git diff --stat` must list only the script, the test, the two CSV files and `site.real.yaml`.
  - `git diff site.real.yaml` must show only the CAM-03 note line.
  - If anything else changed, stop and report.
- [ ] **Step 4:** `.venv/bin/python -m pytest -q`. Expected: all pass.
- [ ] **Step 5:** `git commit -m "join s2 task 1: the hall is booked for an event; organiser badge"`

### Task 2: Perception's words and procedure 1 in the agent's task (items 1 and 2)

**Files:**
- Create: `cctv_playground/site_profile.py`
- Modify: `agentlab/triage_agent.py`, `evaluate.py`
- Test: `tests/test_site_profile.py` (new); append to `tests/test_triage_agent.py` and `tests/test_perception_run.py`

**Interfaces:**
- In `site_profile.py`:
  - `load_profile(path: str | Path) -> dict`, read with YAML. With no `cameras` list it raises `SystemExit(f"{path} is not a site profile: no cameras list.")`.
  - `closed_zones(profile: dict, camera_id: str) -> list[str]`: the `zones[].name` of that camera, in order. It is `[]` for a camera with no zones or not in the profile.
  - `check_profile(profile: dict, site: Site) -> None`. If the profile names cameras that are not in the site, it raises `SystemExit(f"The site profile names cameras that are not in {site.name}: {', '.join(ids)}")`.
- `PERCEPTION_INSTRUCTIONS` gains these sentences verbatim. The six sentences already tested are unchanged.
  - After the paragraph "The perception chain has already looked at the video…":
    - S7: "Z1, Z2 and Z3 in perception's answer are zooms on the places it flagged in its image, and V is the whole scene; t1, t2 and t3 are three instants of its 10-second piece. They are regions of perception's image, not zones of the site."
    - S8: '"Forbidden zone" is perception\'s name for the camera\'s closed zone, which the task names when the site profile gives it. The closed zone is part of the camera\'s zone.'
  - Under "Your verdict", right after the existing dismiss item:
    - S9: "Apply procedure 1 as written: a roster entry for this zone at this time, or a valid badge at a door of this zone in the previous 10 minutes, explains people in a closed zone."
    - S10: "Add no conditions of your own (for example one badge swipe per person) unless what perception reports clearly contradicts the record."
- `perception_lines(candidate, zones: list[str] | None = None)` adds two lines after the existing ones (and after the follow-up line). The parameter is `zones`, so it does not shadow the imported `closed_zones`.
  - always: `- Perception's image: Z1 to Z3 are zooms on the places it flagged, V is the whole scene, t1 to t3 three instants of its piece; none of them is a site zone.`
  - for kinds in `perception.ZONE` only, one of:
    - with zones: `- Closed zone on this camera: <names joined by "; ">, part of the zone <zone>. Perception calls it "the forbidden zone".`
    - profile given, no zone: `- Closed zone on this camera: none in the site profile.`
    - no profile (`None`): `- Closed zone on this camera: not named (no site profile). Perception's "forbidden zone" is the camera's closed zone, part of the zone <zone>.`

  The new lines must not contain the substring "real" (an existing test checks the whole message).
- `task_message(candidate, now, camera, open_alerts, zones: list[str] | None = None)` passes `zones` to `perception_lines`.
- `AgentTriage(..., profile: dict | None = None)`. `__call__` passes `closed_zones(self.profile, candidate["camera_id"])` when a profile is set, else `None`.
- `evaluate.py`:
  - a new flag `--site-profile FILE`, and `make_agent(model, run_dir=None, profile=None)`;
  - `main` loads the profile and runs `check_profile` against `load_site(args.index)` before any run.

- [ ] **Step 1: Write the failing tests:**
  - `test_closed_zones_of_the_real_profile`: on `site_profile.real.yaml`:
    - CAM-03 gives `["Hall floor and stands"]`;
    - CAM-01 gives `["Loop and access road"]`;
    - CAM-04 and `"CAM-99"` give `[]`.
  - `test_profile_with_an_unknown_camera_stops`: `check_profile` on a `memory_site({"CAM-A": 60})`.
  - `test_not_a_profile_stops`
  - `test_perception_instructions_name_regions_and_procedure_1`: S7 to S10 are in `_flat(PERCEPTION_INSTRUCTIONS)`.
  - `test_task_message_explains_regions_and_names_the_closed_zone`:
    - `PCAND` with `["Yard"]`, with `[]` and with `None` gives the three exact closed-zone lines;
    - `FIGHT` has the region line and no "Closed zone" line;
    - `"real" not in msg`.
  - `test_agent_triage_passes_the_profile_zones`: an `AgentTriage(profile={"cameras": [{"id": "CAM-B", "zones": [{"name": "Yard"}]}]}, run_dir=tmp_path)`, with a scripted `perception_agent`. Its run file's `task` contains `- Closed zone on this camera: Yard, part of the zone`.
  - `test_main_site_profile_must_match_the_site` (in `test_perception_run.py`): `--site-profile site_profile.real.yaml` on the perception test site stops with the `check_profile` message.
- [ ] **Step 2:** Run the new tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite passes, with the existing perception-task tests unchanged.
- [ ] **Step 5:** `git commit -m "join s2 task 2: the agent reads perception's regions and the closed zone; procedure 1 as written"`

### Task 3: Object hints become candidates (item 4, detector side)

**Files:**
- Modify: `cctv_playground/perception.py`, `cctv_playground/linking.py`
- Append to `tests/perception_helpers.py`
- Test: `tests/test_object_hints.py` (new)

**Interfaces:**
- In `perception.py`:
  - `HINT_CLASS = "object_hint"`, `HINT_WAIT_S = 30`, `HINT_GROUP_S = 60`
  - `is_hint(candidate: dict) -> bool`: `perception.cls == HINT_CLASS`.
  - `object_hints(status: dict, calls: list[dict]) -> list[dict]`:
    - the `secondary` entries of kind `object_hint`, each as `{**hint, "start_us", "end_us", "frame_size"}` from the call with the same `key`;
    - sorted by `start_us`;
    - a hint with no call raises `ValueError(f"object hint {key} has no call in calls.json")`.
  - `hint_groups(hints: list[dict]) -> list[list[dict]]`: chained groups, where consecutive `start_us` are at most `HINT_GROUP_S` apart.
  - `is_hint_id(candidate_id: str) -> bool`: True when the id ends in `-hint-` and 4 digits, with an optional `#n` after them.
  - `hint_deliveries(group: list[dict]) -> list[dict]`: `[{"type": "release" | "update" | "follow_up", "n": int, "at_us": int, "hints": [...]}]`, in time order.
    - The release (n = 1) is at `group[0]["end_us"] + HINT_WAIT_S` and holds every hint with `t_us <=` that time.
    - A later hint with `t_us - last >= FOLLOW_UP_S * US` (where `last` is the at_us of the last release or follow-up) opens a follow-up (n + 1) at its `end_us + HINT_WAIT_S`. The follow-up holds it and every later hint with `t_us <=` that time.
    - Every other hint is an update at its `t_us`, carrying the current n.
  - `hint_field(pid: str, hints: list[dict], origin: datetime, camera_dir: Path) -> dict` has the same key set as `perception_field`:
    - `id=pid`, `cls=HINT_CLASS`, `verification=None`, `box_px=None`;
    - `verdict`, `zoom` (the hint's `region`), `sentence` and `summary` (neutralised), and `image` (`board.path`), all from the latest hint by `t_us`;
    - `frame_size` from the call;
    - `whole_scene` is `region == "V"`;
    - `pieces` are the given hints' spans.
- `PerceptionDetector` also reads `<camera>/status.json` if present, and the `calls` list of `calls.json` (`[]` if the file is missing). A `ValueError` from `object_hints` becomes `SystemExit(f"{camera}: {err}; it cannot be timed.")`.
  - The hint candidate has:
    - `candidate_id = f"{camera}-{pid}"`, with `pid = f"hint-{window:04d}"` from the group's first hint;
    - `kind="unattended_object"`, `route="agent_first"`, `zone`;
    - `first_seen` (the first piece start) and `detected_at` (the release);
    - `perception=hint_field(...)`.
  - A hint follow-up has `candidate_id = f"{camera}-{pid}#{n}"` and `follow_up_of = f"{camera}-{pid}"`, and the same other fields, from its own hints.
  - A hint update has:
    - `update_id = f"{candidate_id}@{t_us}"`, `update_of = candidate_id`, `camera_id`, `at`;
    - `perception = {"id", "pieces", "answers": [{"verdict", "zoom", "sentence", "summary"}], "verification": None}`.
  - Hint items join `_items` with sort key `(due, camera, pid, n)`. `not_released()` covers their releases.
- `linking.find_card` returns None for a hint candidate, and skips cards whose candidate is a hint.
- `tests/perception_helpers.py` gets `hint_files(camera_dir: Path, source: str = "G299") -> None`. It writes:
  - `status.json`, a copy of `status_<source>.json`;
  - `calls.json`, `{"calls": [{"key", "window", "start_us": window * 10 s, "end_us": start + 10 s, "frame_size": [1920, 1080]}]}`, one call per hint.

G299's 12 hints have piece starts at 330, 660, 840, 880, 950, 970, 990, 1030, 1100, 1110, 1120 and 1130 s.

- [ ] **Step 1: Write the failing tests:**
  - `test_g299_hints_group_into_five_candidates`: the group sizes are `[1, 1, 2, 4, 4]`.
  - `test_hint_release_30_s_after_the_piece_and_later_hints_are_updates`:
    - the releases are at 370, 700, 880, 990 and 1140 s, holding `[1, 1, 1, 2, 3]` hints;
    - the updates are at 893.723, 1005.285, 1043.369 and 1143.184 s.
  - `test_g299_late_hints_stay_updates`: on the real G299 timing there is no follow-up. Each update comes less than 120 s after its group's release.
  - `test_late_hint_of_a_group_is_a_follow_up`: the first 5 G299 hint entries re-timed to piece starts 0, 50, 100, 150 and 200 s (windows 0, 5, 10, 15, 20), with `t_us = end + 3 s`, form one group:
    - release n=1 at 40 s with 1 hint;
    - updates at 63 and 113 s;
    - follow-up n=2 at 190 s, because the hint at 163 s comes 123 s after 40 s, holding that hint;
    - an update with n=2 at 213 s.

    One more case: a hint at exactly 120 s after the last release is a follow-up, and one at 119.9 s is an update.
  - `test_detector_hint_follow_up_ids`: the re-timed group in a detector gives `CAM-X-hint-0000` and `CAM-X-hint-0000#2`, with `follow_up_of == "CAM-X-hint-0000"`. Its update after the follow-up has `update_of == "CAM-X-hint-0000"`.
  - `test_is_hint_id`: `CAM-05-hint-0053` and `CAM-05-hint-0053#2` are hints; `CAM-05-0001` and `G509-0001` are not.
  - `test_60_s_chains_61_s_does_not`: hand-made hints.
  - `test_detector_hint_candidate_shape` (camera `CAM-X`, origin = camera start):
    - `CAM-X-hint-0033`, `unattended_object`, `agent_first`;
    - `first_seen` +330 s and `detected_at` +370 s;
    - `perception` with `cls` `object_hint`, `verdict` `OBJECT_LEFT`, `zoom` `Z2`, `whole_scene` False, `box_px` None and pieces `[[+330, +340]]`;
    - its `image` is under the camera folder;
    - update `CAM-X-hint-0084@893723000` with `update_of` `CAM-X-hint-0084`.
  - `test_hint_sentences_are_neutral`: the window-99 update reads "as the person walks away".
  - `test_no_status_or_no_hints_changes_nothing` (Review Focus 3): a `handoff` without `status.json`, and one whose `status.json` has `"secondary": []`, give the same `poll` output.
  - `test_hint_without_its_call_stops` (Review Focus 3): `SystemExit` with the message "CAM-X: object hint G299|pilot|330000000|v3 has no call in calls.json; it cannot be timed."
  - `test_hint_after_the_site_end_is_not_released` (Review Focus 4): on a 360 s site, `not_released()` contains `CAM-X-hint-0033`.
  - `test_fall_never_lands_on_a_hint_card` (Review Focus 1):
    - `find_card` of a whole-scene `person_down` against an open hint card is None;
    - `find_card` of a hint against an open `person_down` card is None.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** The full suite passes, and the session-1 detector tests are unchanged.
- [ ] **Step 5:** `git commit -m "join s2 task 3: object hints from status.json become agent-first candidates"`

### Task 4: The agent checks a hint with a second look (item 4, agent side)

**Files:**
- Modify: `agentlab/triage_agent.py`, `agentlab/run_log.py` (`perception_alerts` only)
- Test: append to `tests/test_triage_agent.py` and `tests/test_run_log.py`; `tests/test_object_hints.py`

**Interfaces:**
- `PERCEPTION_INSTRUCTIONS` gains S11 verbatim, under "Your verdict" after S10: "The one exception is an object hint (perception class object_hint): an object perception saw outside its object rule. Call second_look first, at the time the task gives, not ask_video, and ask whether the object is still there with no one attending it. Escalate only if it is; otherwise dismiss, and cite in the reason what the second look showed."
- For hints, `perception_lines` adds:
  `- Object hint: perception saw an object that may be left unattended in its piece <first start HH:MM:SS>-<last end HH:MM:SS>, outside its object rule. Call second_look on <camera> around <detected_at − 15 s, HH:MM:SS> first, and ask whether the object is still there with no one attending it.`
  The look then covers the 30 s from the piece end to now.
- `HINT_NOTE = " [Rule: an object hint is dismissed only after a second look; sent to a person.]"`.
- `run_log.score`: `perception_alerts` counts distinct `perception_ids` that are not `is_hint_id`. Every other count is unchanged (decision 6).
- In `apply_rules`, before the uncited-dismissal rule: if `is_hint(candidate)`, the verdict is dismiss, and there is no `second_look` step with `ok` in the trace, the verdict becomes escalate/medium. `HINT_NOTE` is added and the override is `"hint without second look"`.

- [ ] **Step 1: Write the failing tests:**
  - `test_perception_instructions_object_hint`: S11.
  - `test_task_message_for_a_hint`: the exact hint line for a hint candidate (piece 13:58:50 to 13:59:00, detected 13:59:30, so "around 13:59:15").
  - `test_hint_dismissal_needs_a_second_look` (Review Focus 2):
    - the traces `[]`, `[roster, access_log]` and `[ask_video ok, second_look failed]` each give escalate/medium, the note, and overrides `["hint without second look"]`;
    - the trace `[second_look ok]` keeps the dismissal.
  - `test_hint_escalation_is_kept`
  - `test_hint_cards_are_not_perception_alerts` (`test_run_log.py`): a run with one escalated `person_down` incident (`CAM-A-F1`) and one escalated hint (`CAM-A-hint-0033`, agent first) gives:
    - `perception_alerts == 1`;
    - `cards_reaching_a_person == 2`, `cards == 2`, `candidates == 2`;
    - `reduction_vs_perception_pct == -100.0`.
  - `test_stub_run_scores_a_hint_card` (`test_object_hints.py`). The site is one camera, `CAM-H`, from a 1200 s lavfi colour clip, with G299 hints and two labels:
    - a real `unattended_object` at 335 to 345 s;
    - a look-alike `unattended_object` at 600 to 605 s.

    Then:
    - 5 hint cards, `agent_first`, all escalated (stub, medium), and `perception_alerts == 0`;
    - the real label is reached with `time_to_alert_s == 35.0`;
    - the look-alike's verdict is `"no alert"`. This test is added in Task 5, after that rule exists.
  - `test_scripted_agent_cannot_dismiss_a_hint_without_a_second_look`: an `AgentTriage` with a scripted dismiss on this site gives the hint card escalate/medium, and the run log row says the same.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite passes.
- [ ] **Step 5:** `git commit -m "join s2 task 4: an object hint is dismissed only after a second look"`

### Task 5: Scoring words: "no alert" and "absorbed" (item 6)

**Files:**
- Modify: `agentlab/run_log.py`, `evaluate.py` (`print_table`, `aggregate`, `print_aggregate`)
- Test: append to `tests/test_run_log.py` and `tests/test_object_hints.py`

**Interfaces:**
- In `run_log.score`, each hit keeps its row type.
  - With no hit, the verdict is `"missed by perception"` if `label.real`, else `"no alert"`.
  - A look-alike whose visible hits are all `"update"` rows is absorbed: `verdict="absorbed"`, `reached_a_person=True`, `correct=None`.
  - The summary keys and their values are unchanged.
- `print_table`: the `ok` column prints `yes` / `NO` / `-` (`-` when `correct` is None).
- `aggregate`: per event, `correct` counts True, `of` counts values that are not None, and a new `absorbed` counts None.
- `print_aggregate` prints `c/of`, followed by ` (+k absorbed)` when k > 0.

- [ ] **Step 1: Write the failing tests** (with the module's existing `Run` helper):
  - `test_lookalike_with_no_alert_says_no_alert`: correct and not reached.
  - `test_real_event_with_no_alert_is_missed_by_perception`
  - `test_lookalike_found_only_through_updates_is_absorbed`:
    - a card escalated at release for a real label at 0 to 10 s;
    - an update at 200 s with a piece over a look-alike at 200 to 205 s;
    - the look-alike gives absorbed, correct None and reached.
  - `test_lookalike_found_by_a_follow_up_is_not_absorbed`: an escalated follow-up over the look-alike gives escalate, correct False.
  - `test_real_event_found_only_through_updates_is_never_absorbed` (Review Focus 5): its verdict is escalate, correct True, and it counts in `real_events_kept_pct`.
  - `test_aggregate_counts_absorbed_apart`: True, None and False give correct 1, of 2, absorbed 1.
  - `test_print_table_marks_absorbed_with_a_dash`
  - In `test_object_hints.py`: the look-alike assertion of `test_stub_run_scores_a_hint_card` (`"no alert"`).
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full suite passes. `test_label_found_within_10_s` still gives "missed by perception" for its real label.
- [ ] **Step 5:** `git commit -m "join s2 task 5: look-alikes with no alert say so; absorbed apart from right and wrong"`

### Task 6: `--repeats` with perception; time to alert per event (item 5)

**Files:**
- Modify: `evaluate.py`
- Test: `tests/test_perception_run.py` (delete `test_repeats_need_oracle`, append the new tests)

**Interfaces:**
- `run_repeats(index, n, make_triage, delay_s=10.0, on_run=None, keep_run=False, perception_run: str | Path | None = None)`:
  - with `perception_run`, run i is `run_perception(index, perception_run, make_triage(i), keep_run)`;
  - the same perception folder is read every time, and only the triage is new.
- `main`:
  - the refusal "--repeats works with --detector oracle only for now." is removed;
  - for each run, `show` prints `=== run i/n ===`, `print_table` and, for perception, `print_cards`;
  - then `print_aggregate`, and `--json` writes `{"runs", "aggregate"}`;
  - agent runs go to `<stamp>-r<i>`, as with the oracle.
- `aggregate` events gain `times_to_alert_s`, one value per run (None when the event was not reached).
- `print_table` gets a column `to alert s` between `to person` and `ok`. It is right-aligned with 1 decimal, or `-`. The agent columns stay aligned: the pad grows by the column's width.
- `print_aggregate` gets a column `to alert s` listing the per-run times, such as `35.0, 36.2, -`.

- [ ] **Step 1: Write the failing tests:**
  - `test_repeats_with_perception_reuse_its_output`:
    - `run_repeats(index, 2, lambda i: None, perception_run=run)` gives 2 runs with equal summaries;
    - the SHA-256 of every file in the perception folder is the same before and after;
    - `aggregate["repeats"] == 2`.
  - `test_agent_repeats_with_perception_keep_separate_run_logs`: two scripted `AgentTriage`s with `run_dir` r1 and r2. Each folder has its own `run_log.jsonl`, and the stats never mix.
  - `test_main_perception_repeats`: the arguments `--detector perception --perception-run … --repeats 2 --json …` give the keys `{"runs", "aggregate"}`, and the printout has "=== run 2/2 ===", "Across 2 runs" and "Not matched to a label".
  - `test_print_table_shows_time_to_alert`: the stub perception run prints `to alert s` in the header and `f"{tta:.1f}"` on the fight label's line.
  - `test_print_aggregate_lists_times`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement, and delete `test_repeats_need_oracle`.
- [ ] **Step 4:** `.venv/bin/python -m pytest -q`. Expected: all pass.
- [ ] **Step 5:** `git commit -m "join s2 task 6: --repeats with --detector perception; time to alert per event (replaces test_repeats_need_oracle, approved)"`

## Verification (end to end, free)
1. `.venv/bin/python -m pytest -q`: all pass, and no test touches the network.
2. Free stub run on the demo site:
   `.venv/bin/python evaluate.py --index site_real/index.json --detector perception --perception-run perception_runs/dev-01 --site-profile site_profile.real.yaml`
   - CAM-05 has an "Unattended object" card from the hint: agent first, perception time 13:59:30.
   - The CAM-05 object label is reached, with its time to alert in the new column.
   - Look-alikes with no card print "no alert".
3. `git log --oneline` shows `join s2: plan`, then `join s2 task 1` to `task 6`. Nothing is pushed.
4. Final review: one fresh reviewer reads the session 2 diff against this plan.
5. **Not in this plan (paid, ask first):** the second joined agent run:
   `evaluate.py --index site_real/index.json --detector perception --perception-run perception_runs/dev-01 --triage agent --site-profile site_profile.real.yaml --repeats 3`

## Execution
Native, as in session 1. I implement every task in this session, then one fresh reviewer checks the whole branch. The tasks share interfaces (detector, rules, scoring, evaluate), and you review each batch.
