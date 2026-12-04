# Site rules and three integration jobs: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A site manager can write, test and switch on rules for the site, and the run log can be joined with the perception registry. Nothing changes for anyone who does not pass `--site-rules`.

**Architecture:** Rules are plain data in one YAML file per site. One module checks, matches and decides in code (`cctv_playground/site_rules.py`); `routes.handle` asks it once per candidate, after linking and before the agent. A tester replays the rules on a recorded run with no model call. An assistant (a tool-using agent) can only propose drafts; the program asks the person what to do with each one.

**Tech stack:** Python 3.15, PyYAML, Pydantic AI 2.x (the assistant only), pytest. No new dependency.

**Spec:** `docs/design/2026-12-04-site-rules-design.md`. Part A is its section 9. Part B is its sections 1 to 8. Acceptance is its section 10.

## Global constraints

- Tests first. All 427 existing tests keep passing. Existing test files only get new tests appended.
  - One approved exception: a test that pins the exact keys of a run-log row or of the summary may be updated to include the new keys. The commit message says so. This touches `test_card_row_keys` (`tests/test_run_log.py`) and the constant `TASK_8_KEYS` (`tests/test_perception_run.py`).
  - Any other change to an old test: stop and ask.
- No API call in any test. Every new test module that imports an agent sets `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False`.
- Tests do not depend on `runs/`, `site_real/` or `never_seen/`. They build their fixtures. `perception_runs/dev-01` (JSON only) and `site_profile.real.yaml` are in git and may be read.
- Without `--site-rules` no rule code runs, and every verdict, card, time and existing field is the same as today. The new run-log fields are written in both modes. Both are proved by tests.
- `INSTRUCTIONS`, `PERCEPTION_INSTRUCTIONS` and the guardrail notes in `agentlab/triage_agent.py` keep their text. The tag `agent-v1` is not moved.
- No rule and no model can explain, hide or lower a fall, a fight or an unattended object. Checked in code, with its own tests, including an attempt made through the assistant.
- A model only creates drafts. Only a person activates a rule.
- An error in the rule code never explains an alert: the candidate goes on to the agent.
- The tester makes no model call and reads no video. Labels appear only with `--with-labels` and never reach the assistant.
- No paid call: no `evaluate.py --triage agent`, no `rules_assistant.py` with a real model, no `run_perception.py --send`. `.env` is never read or printed.
- `../../perception-prototype` is read-only. No imports from the perception code.
- Branch `agent-integration`. One commit per task: `integration task N: <what>` and `rules task N: <what>`. No push. No AI credit or co-author line.
- No member names in files: write "perception" and "agent layer". No videos, frames, keys, `runs/` or `never_seen/` in git.
- Plain English in every message, doc and string a person reads.
- Nothing is written outside `cctv-playground/`.

## Decisions taken here

The design leaves these to the builder.

**Part A**

1. **A snapshot first.** Before any code changes, `integration task 0` records what a replay gives today (alerts, updates, run log, audit, summary, replay lines) on a test site, and commits it with the test that compares. Every later task must keep that test green. New fields are allowed only when they are in a short list in that test.
2. **Exact video times come from the adapter.** The wall-clock strings in a candidate are cut to the second, and the tests pin the candidate's keys. So `PerceptionDetector` keeps a side table, `join_index()`: for each delivery, its exact time in microseconds, its pieces in microseconds, the incident id as written, and the hint keys. `run_log.card_rows` takes it as `join=`.
3. **Names of the new run-log fields.**
   - Card and follow-up rows: `perception_alert_ids`, `perception_hint_keys`, `perception_time_us`, `guard_visible_us`.
   - Each entry of `shown`: `at_us`, `visible_us`, `spans_us`.
   - `perception_alert_ids` holds ids of `incidents.json` only. A hint card has `[]` there and its keys in `perception_hint_keys` (the `key` of each hint in `status.json`).
   - `guard_visible_us` is `perception_time_us`, plus the agent's seconds on the agent-first route.
   - Rows built without the side table (older callers) have the `_us` fields set to `None` and no hint keys.
4. **`--frozen-tag`.** `code_version(repo, tag)` takes the tag. The refusal and the "tag not found" message both name `--frozen-tag`.
5. **One list of fields, in code.** `cctv_playground/perception_fields.py` holds the list and the check. `docs/perception-fields.md` repeats it for people, and a test keeps the two the same. `scripts/check_perception_run.py RUN_DIR [--index INDEX]` prints the problems and exits 1 when there are any. Images are not checked: they are not in git.

**Part B**

6. **The rule file is strict.** An unknown key anywhere in a rule is refused, so a typing mistake in a condition can never load as a broader rule. Every rule is checked, whatever its status. A file whose `site` is not the name of the site is refused.
7. **Form.** Ids are `R-` and three or more digits. `name` is needed on every rule. `words` is needed on an `explain` rule. A rule names at least one camera or area and at least one kind. `look` is only allowed on `explain`. `priority` is needed on `then: priority` and `instruction` on `then: instruction`.
8. **Time windows.** `from` is inside, `to` is outside. `to: "24:00"` means the end of the day. `from` equal to `to` is refused. A window that crosses midnight belongs to the day it starts on.
9. **Roster.** A roster row covers the area when the area is one of the names in its `zones` column (split on `;`), ignoring case and spaces at the ends.
10. **Badge.** The latest granted badge at a named door, from `within_min` minutes before first seen up to the moment the alert was detected. `within_min` is from 1 to 240.
11. **Person check** is one of `confirmed`, `not_confirmed`, `unverified`.
12. **Known kinds** are `after_hours_person`, `after_hours_activity`, `person_down`, `fight`, `unattended_object`.
13. **Trait screen.** A word list in six groups (gender, age, skin colour, origin, religion, disability). Colour words alone are allowed, because a vehicle has a colour; a colour next to a word for a person is refused.
14. **Order at run time.** `always_alert` first, then `explain` without `look`, then `explain` with `look`, then the agent. Inside a group the first rule in file order wins. Every active rule that matched is kept on the alert in `rules`.
15. **Locks at run time too.** `decide` never explains a kind outside the two closed-zone kinds, a shown-first alert or an object hint, even if a rule object was built without the file check. `priority` never goes below the floor, checked again when it is applied.
16. **A `look` rule.** The agent's task gains the rule's id, name, words, the records that matched and the question. The alert records `rule+agent` only when the agent dismissed and its trace holds a successful `ask_video` or `second_look`. A dismissal without one records `agent`.
17. **An `always_alert` match on a closed-zone alert.** The candidate is handed on with `route: shown_first`, so the existing shown-first code runs unchanged. Its priority is high (the existing floor for a kind with no floor of its own) unless a `priority` rule sets another.
18. **`priority` and `instruction`.** A `priority` rule applies only to an alert sent to the guard. An `instruction` rule applies to any alert that is written. The alert keeps what the agent gave in `agent_priority`.
19. **An explained alert** is written with `state: explained`, `verdict: dismiss`, priority low, an empty trace and no evidence files. Its reason is the rule's words, the rule's id and name, and the cited records.
20. **Errors.** Any error while the rules are checked drops every rule effect for that candidate. The run notes it: an audit entry of type `rule_error` when there is an audit log, a printed line in `run_replay.py`.
21. **Run log.** `rule_id` is the rule that explained the row, and nothing otherwise. `dismissed_by` says `rule` when a rule explained the row with no agent call. `explained_by_rule` counts rows with `rule` or `rule+agent`; `explained_by_agent` counts rows with `agent`; `agent_calls_saved` counts rows with `rule`. Without rules, a dismissal has `explained_by: agent`, worked out from the verdict, so the store is untouched.
22. **`--site-rules` with the stand-in detector** is refused with a plain message.
23. **Tester.** Without `--rule` it tests every active and draft rule, each as if active. With `--rule` it tests that rule alone. "After" applies the tested rules the way the run would: `always_alert` sends to the guard, `explain` without `look` explains, a `look` rule changes nothing (the video decides). Agent calls saved are counted only on rows that had an agent call in the recorded run.
24. **Assistant.** The opening is built in code, so it is free and the same every time. A proposal has no status argument: code sets `status: draft` and `source: assistant`. In a scripted run proposals are saved as drafts and nobody is asked. The site is loaded without its labels.
25. **Saving a rule file** rewrites it with PyYAML and keeps the comment lines at its top.
26. **Starter rules** R-001 to R-003 are `active`, as the approved design lists them.
27. **`rules_test.py`** matches pytest's file pattern by its name. It holds no test function, and its helpers have no `test` prefix.

## Review focus

Inputs the design implies but does not spell out. Each has its test in the task named.

1. **A typing mistake in a condition** (`evidence: {rooster: true}`) is refused with the unknown key named. Rules task 1.
2. **A badge logged after the alert was detected** never explains it. Rules task 2.
3. **The roster spells the area another way.** The rule matches nothing, and the tester says so. Rules tasks 2 and 6.
4. **A candidate the rules cannot place** (a camera not on the site, or no `perception` field) gets no rule and no crash. Rules task 3.
5. **A recorded run that was itself made with rules.** The tester counts a saved call only where the recorded run made one. Rules task 6.

---

## File map

| File | Role |
|---|---|
| `tests/golden_helpers.py`, `tests/fixtures/golden/*.json`, `tests/test_unchanged_without_rules.py` | The snapshot of today's replay and its test |
| `cctv_playground/perception.py` | `join_index()` (additive) |
| `agentlab/run_log.py` | New row fields and summary counts |
| `scripts/run_perception.py` | `--frozen-tag` |
| `cctv_playground/perception_fields.py`, `scripts/check_perception_run.py`, `docs/perception-fields.md` | The list of fields and the check |
| `cctv_playground/site_rules.py` | Check, load, save, describe, match, decide |
| `site_rules.real.yaml` | Starter rules for the demo site |
| `cctv_playground/routes.py` | `handle(..., rules=, on_rule_error=)` |
| `agentlab/triage_agent.py` | Task lines for a `look` rule (prompts untouched) |
| `agentlab/audit.py` | `explained_by`, `rule_id` in a verdict entry when present |
| `evaluate.py`, `run_replay.py` | `--site-rules` |
| `agentlab/rules_tester.py`, `rules_test.py` | The tester |
| `agentlab/rules_assistant.py`, `rules_assistant.py` | The assistant and the form |
| `tests/rules_helpers.py` | The demo site from the profile, and a copy of the recorded run's candidates |

---

## Part A

### Integration task 0: a snapshot of today's replay

**Files:** create `tests/golden_helpers.py`, `tests/test_unchanged_without_rules.py`, `tests/fixtures/golden/replay.json`. No code file changes.

**Produces:** `golden_helpers.build_site(d) -> (index, run)`, `golden_helpers.snapshot(index, run, work) -> dict`, `golden_helpers.FixedTriage`.

- [ ] **Step 1:** `build_site` makes a four-camera site as `tests/test_perception_run.py` does (colour clips, `build_site.py`): CAM-A `Fight_OneManDown`, CAM-B `Rest_FallOnFloor`, CAM-C `G509` with a roster row for its area over part of the time, CAM-D the `G299` hints. 1200 s.
- [ ] **Step 2:** `snapshot` returns, with every temporary path replaced by a fixed word and every wall-clock stamp removed:
  - `stub`: the result of `evaluate.run_perception(index, run)`;
  - `kept`: the same with `FixedTriage` and `keep_run=True`, plus the lines of `alerts.jsonl`, `updates.jsonl`, `run_log.jsonl` and `audit.jsonl`. `FixedTriage` dismisses the first candidate of a closed-zone alert and escalates the rest, calls `tools.roster`, and sets fixed stats (4.0 s, $0.001);
  - `replay`: the lines of `run_replay.tick` at the site end.
- [ ] **Step 3:** Write the file once: `WRITE_GOLDEN=1 .venv/bin/python -m pytest tests/test_unchanged_without_rules.py -q`, at the untouched head `4b95763`.
- [ ] **Step 4:** Tests: `test_replay_without_rules_is_unchanged` compares each part. For run-log rows and the summary it compares the old keys and requires the extra keys to equal `NEW_ROW_KEYS`, `NEW_FOLLOW_UP_KEYS`, `NEW_SHOWN_KEYS`, `NEW_SUMMARY_KEYS` (all empty in this task). `test_snapshot_holds_the_cases` checks the file holds a dismissal, a follow-up, an attached alert, an update, a hint card and a shown-first card.
- [ ] **Step 5:** `.venv/bin/python -m pytest -q`. Expected: 429 pass. Commit `integration task 0: a snapshot of today's replay, taken before any change`.

### Integration task 1: the run log joins with the perception registry

**Files:** modify `cctv_playground/perception.py`, `agentlab/run_log.py`, `evaluate.py`, `tests/test_run_log.py` (key set only), `tests/test_unchanged_without_rules.py` (the new-key lists). Test: `tests/test_run_log_join.py`.

**Produces:**
- `PerceptionDetector.join_index() -> dict[str, dict]`: item id (candidate id or update id) to `{"at_us": int, "pieces_us": [[int, int], ...], "alert_id": str | None, "hint_keys": [str, ...]}`.
- `run_log.card_rows(alerts, stats, join=None)`.

- [ ] **Step 1: failing tests** in `tests/test_run_log_join.py`:
  - `test_join_index_holds_exact_times`: on `Rest_FallOnFloor`, the update `CAM-B-Rest_FallOnFloor-0001@26860000` has `at_us == 26860000`, and the release has `alert_id == "Rest_FallOnFloor-0001"` and `at_us == release_us(incident)`.
  - `test_hint_entries_carry_their_keys`: a hint release has `alert_id is None` and the `key` of its hints; a hint update has its own key.
  - `test_candidates_keep_their_keys`: the items of `poll` are the same with and without a call to `join_index`.
  - `test_rows_carry_ids_and_video_times`: a card with an attached alert, an update and a follow-up, built through `routes.handle`, then `card_rows(..., join=...)`: `perception_alert_ids` lists both incident ids as written; `perception_time_us`, `guard_visible_us`, and each `shown` entry's `at_us`, `visible_us`, `spans_us` hold the side table's values; an agent-first row has `guard_visible_us == at_us + agent seconds`; a dismissed row has `guard_visible_us is None`.
  - `test_hint_card_carries_hint_keys_instead`: `perception_alert_ids == []` and `perception_hint_keys` holds the release's and the updates' keys.
  - `test_rows_without_the_side_table`: `card_rows(alerts, stats)` gives the new keys with `None` times, and `perception_alert_ids` from the candidates.
  - `test_run_log_joins_with_dev_01`: every `perception_alert_ids` entry of a stub replay over a small hand-off is an `id` in that camera's `incidents.json`.
- [ ] **Step 2:** run them. Expected: FAIL (no `join_index`).
- [ ] **Step 3:** implement. `evaluate.run_perception` passes `join=detector.join_index()`.
- [ ] **Step 4:** update `test_card_row_keys` to the new key sets, and fill `NEW_ROW_KEYS`, `NEW_FOLLOW_UP_KEYS`, `NEW_SHOWN_KEYS` in the snapshot test.
- [ ] **Step 5:** full suite green. Commit `integration task 1: run log carries perception ids and video microseconds (test_card_row_keys updated for the new keys, approved)`.

### Integration task 2: `--frozen-tag`

**Files:** modify `scripts/run_perception.py`. Test: `tests/test_run_perception_script.py`.

**Produces:** `code_version(repo, tag=FROZEN_TAG)`, `refusal(version) -> str | None`, `parser() -> ArgumentParser`.

- [ ] **Step 1: failing tests**, on a git repository made in `tmp_path` with `src/` and `tests/` and a tag `v9-test`:
  - `test_default_tag`: `parser().parse_args(["--run", "x"]).frozen_tag == "v1-gel"`.
  - `test_code_version_follows_the_tag`: frozen with `v9-test`; not frozen with the default, and `why` names `--frozen-tag`.
  - `test_refusal_names_the_option`: after an edit under `src/`, `refusal(code_version(repo, "v9-test"))` holds `v9-test` and `--frozen-tag`; `refusal` of a frozen version is `None`.
- [ ] **Step 2–4:** fail, implement, pass. The script still imports the perception code only inside `main`.
- [ ] **Step 5:** Commit `integration task 2: run_perception.py --frozen-tag, and the refusal names it`.

### Integration task 3: what the agent layer reads

**Files:** create `cctv_playground/perception_fields.py`, `scripts/check_perception_run.py`, `docs/perception-fields.md`. Test: `tests/test_perception_fields.py`.

**Produces:** `FIELDS: list[dict]` (`file`, `field`, `type`, `needed`, `use`), `check_run(run_dir, cameras=None) -> list[str]`.

- [ ] **Step 1: failing tests:**
  - `test_dev_01_passes`: `check_run(ROOT / "perception_runs" / "dev-01") == []`.
  - `test_fixtures_pass`: a hand-off of all six fixture sources, with the `G299` hint files, passes.
  - `test_each_missing_field_is_named`: removing `id`, `cls`, `clock.incident_us`, an evidence `start_us`, a label's `at_us`, or a hint's call gives one problem that names the camera, the file and the field.
  - `test_a_bad_origin_and_a_missing_incidents_file`: both are reported; a camera folder with no `incidents.json` is a problem, a missing `run.json` is not.
  - `test_the_doc_lists_the_same_fields`: the `(file, field)` pairs in the tables of `docs/perception-fields.md` equal those of `FIELDS`.
  - `test_script_exit_codes`: the script exits 0 on a good folder and 1 on a bad one, and prints the problems.
  - `test_no_perception_import`: the module's source holds no `security_augmented` and no `send_common`.
- [ ] **Step 2–4:** fail, implement, pass. Run `.venv/bin/python scripts/check_perception_run.py perception_runs/dev-01`.
- [ ] **Step 5:** Commit `integration task 3: docs/perception-fields.md and scripts/check_perception_run.py`.

---

## Part B

### Rules task 1: the rule file, checked in code

**Files:** create `cctv_playground/site_rules.py`. Test: `tests/test_site_rules.py`, helpers in `tests/rules_helpers.py`.

**Produces:**
- Constants `THEN`, `STATUS`, `SOURCES`, `EXPLAINABLE`, `KNOWN_KINDS`, `FLOORS`, `DAYS`, `PERSON_CHECKS`, `MAX_WITHIN_MIN = 240`, `TRAIT_WORDS`.
- `normalise(rule: dict) -> dict`: every key of the design's example present, defaults filled.
- `check_rule(rule: dict, site: Site) -> list[str]`: plain reasons, `[]` when allowed.
- `trait_words(text: str) -> list[tuple[str, str]]`: `(word, group)`.
- `load_rules(path, site) -> dict` (`version`, `site`, `rules`, `wishes`); `SystemExit` with every reason when refused.
- `save_rules(path, data) -> None`, `next_id(data) -> str`, `describe(rule) -> str` (plain words).
- `rules_helpers.demo_site(tmp_path) -> Path`: an `index.json` with the seven cameras of `site_profile.real.yaml` and the records of `context/real/`.

- [ ] **Step 1: failing tests** (one per check of design section 2):
  - `test_design_example_loads`: the YAML of design section 1 loads on the demo site, with all keys normalised.
  - `test_locked_kinds`: `explain` with `person_down`, `fight` or `unattended_object` is refused, and the reason says a fall, a fight and an unattended object can never be explained by a rule.
  - `test_anchor`: `explain` with only `look`, only `person_check`, or nothing is refused; each of a window, `roster` or `badge` is enough.
  - `test_floors`: `priority` low or medium for `person_down` or `fight` is refused; low for `unattended_object` is refused; medium for it is allowed; low for a closed-zone kind is allowed.
  - `test_known_names`: an unknown camera, area, door or kind is refused and named. Names are matched ignoring case and stored in the site's spelling.
  - `test_traits`: each of `name`, `words`, `look`, `instruction` is screened; one word per group is refused; "a white van" passes; "a white person" is refused.
  - `test_form`: a duplicate id, an id not `R-nnn`, a time `25:00` or `9am`, an unknown `then`, `status`, day or `person_check`, `within_min` 0 or 241, a missing `name`, `look` on `always_alert`, `from == to`: each refused with the field named.
  - `test_unknown_key_is_refused` (review focus 1): `evidence: {rooster: true}` and a top-level `camera:` are refused, with the key named.
  - `test_file_for_another_site` and `test_file_form`: a wrong `site`, a missing `version`, `rules` not a list.
  - `test_save_round_trip`: `save_rules` then `load_rules` gives the same data and keeps the top comment lines.
  - `test_describe_is_plain`: no braces, no `None`, names the cameras, the conditions and the question.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `rules task 1: the rule file and its checks`.

### Rules task 2: when a rule matches an alert

**Files:** modify `cctv_playground/site_rules.py`. Test: append to `tests/test_site_rules.py`.

**Produces:** `match(rule: dict, candidate: dict, site: Site, records) -> dict | None`. `records` is anything with `roster(at)` and `access_log(start, end, door=None)` (a `SiteContext`). The evidence is `{"when": str | None, "roster": row | None, "badge": row | None, "person_check": str | None}`. `in_window(when: dict, t: datetime) -> bool`. `cite(evidence) -> str`.

- [ ] **Step 1: failing tests:**
  - `test_kind_and_place`: the kind must be listed; the camera or the camera's area matches; neither gives `None`.
  - `test_window`: 13:00 is inside and 15:00 is outside `13:00 to 15:00`; the day must be listed; `22:00 to 06:00` on `sat` holds Sunday 02:00 and not Saturday 02:00; `00:00 to 24:00` holds 23:59:59.
  - `test_roster`: the hall booking covers CAM-03 at 13:50; a row for another area does not; a row spelt `Main Hall` does not (review focus 3).
  - `test_badge`: the hall badge of 13:41:05 matches within 10 minutes of a 13:50:00 alert and not within 5; a denied badge never matches; a badge at another door does not; the row kept is the latest.
  - `test_badge_after_detection_never_matches` (review focus 2): first seen 13:54:20, detected 13:54:21, badge 13:54:22, with the clock at the site end.
  - `test_person_check`: equal passes; another label or none fails.
  - `test_all_conditions_must_hold` and `test_evidence_is_kept`: the roster row and the badge row are in the evidence, and `cite` names them.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `rules task 2: matching a rule to an alert, with the records that matched`.

### Rules task 3: the decision for one candidate, and the starter rules

**Files:** modify `cctv_playground/site_rules.py`; create `site_rules.real.yaml`. Test: append to `tests/test_site_rules.py`; create `tests/test_rules_safety.py`.

**Produces:** `class SiteRules(data, site, records)` with:
- `decide(candidate) -> dict`: `{"action": "always_alert" | "explain" | "look" | None, "rule", "evidence", "record", "task", "matched", "priority", "instruction", "error"}`. Never raises.
- `after_agent(decision, candidate, verdict, trace) -> dict`: the fields to add to an agent-first record.
- `finish(decision, candidate, fields) -> dict`: `priority` and `instruction` applied to a record or an update.
- `VIDEO_TOOLS = ("ask_video", "second_look")`.

- [ ] **Step 1: failing tests** in `tests/test_site_rules.py`:
  - `test_order`: `always_alert` beats `explain`; `explain` without `look` beats one with `look`; file order inside a group; every match is in `matched`.
  - `test_draft_and_off_rules_do_nothing`.
  - `test_explain_record`: `verdict dismiss`, priority low, `state explained`, `explained_by rule`, the rule's id, name, words and evidence, and a reason that holds the words and the cited roster row. `json.dumps` accepts it.
  - `test_look_task`: `action look`, and `task` holds the id, name, words, question and cited records.
  - `test_after_agent`: dismiss with a successful `ask_video` gives `rule+agent`; dismiss without gives `agent`; escalate gives no `explained_by`.
  - `test_finish`: the first `priority` rule sets the priority of an escalated record and keeps `agent_priority`; it leaves a dismissal alone; the first `instruction` rule adds its words.
  - `test_candidate_the_rules_cannot_place` (review focus 4): a camera not on the site and a candidate with no `perception` give `action None`, an `error` or no match, and no exception.
  - `test_an_error_never_explains`: records that raise give `action None`, `error` set, `matched == []`, no priority and no instruction.
  - `test_starter_rules_load`: `site_rules.real.yaml` loads on the demo site: R-001, R-002, R-003, all active.
- [ ] **Step 1b: failing tests** in `tests/test_rules_safety.py`, with rule objects built in code, past the file check:
  - `test_decide_never_explains_an_urgent_kind`: an `explain` rule naming `person_down`, `fight` or `unattended_object` and matching in every other way gives no `explain` and no `look`, for a shown-first candidate and for an object hint.
  - `test_decide_never_explains_a_shown_first_route`: a closed-zone kind handed on as shown first is not explained.
  - `test_priority_never_goes_below_the_floor`: `finish` with a `priority: low` rule leaves a fall and a fight at high and an object at medium.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `rules task 3: the decision for one candidate, its locks, and the starter rules`.

### Rules task 4: the run-time check in the routes

**Files:** modify `cctv_playground/routes.py`, `agentlab/triage_agent.py`. Test: `tests/test_rules_routes.py`; append to `tests/test_rules_safety.py`.

**Consumes:** `SiteRules.decide`, `after_agent`, `finish`.
**Produces:** `routes.handle(item, store, triage_fn, make_tools, now, keep=None, rules=None, on_rule_error=None)`; a new action `"rule"`; `triage_agent.rule_lines(candidate) -> list[str]`.

- [ ] **Step 1: failing tests** in `tests/test_rules_routes.py` (fake triage functions, as `tests/test_routes.py`):
  - `test_explained_by_a_rule_with_no_agent_call`: the triage function is never called; the alert is `dismiss`, low, `explained_by rule`, `rule_id R-001`; the action is `rule`; a follow-up is explained too and follows its card.
  - `test_always_alert_takes_the_shown_first_route`: the alert is in the store as `checking` before the agent runs; an agent dismissal is turned back; `always_alert` holds the rule id.
  - `test_look_rule_reaches_the_agent`: the candidate handed to the triage function carries `site_rule`; a dismissal with a video step records `rule+agent`; without one, `agent`.
  - `test_agent_dismissal_records_agent`, `test_priority_and_instruction_are_applied`, `test_linking_comes_first` (an attached candidate is never checked), `test_updates_are_never_checked`.
  - `test_a_rule_error_goes_on_to_the_agent`: a rules object whose `decide` raises: the agent runs, nothing is explained, `on_rule_error` got the candidate id and the error.
  - `test_without_rules_nothing_is_added`: the stored rows of a run with `rules=None` hold none of the new alert fields.
  - `test_task_gains_the_rule` and `test_task_is_unchanged_without_a_rule`: `task_message` with and without `site_rule`.
  - `test_prompts_and_notes_are_untouched`: the SHA-256 of `INSTRUCTIONS`, `PERCEPTION_INSTRUCTIONS` and of each guardrail note equals its value at the tag `agent-v1`.
- [ ] **Step 1b:** in `tests/test_rules_safety.py`:
  - `test_routes_keep_urgent_alerts_with_the_guard`: with a hostile rules object that answers `explain` for everything, a fall, a fight and an object alert are still written as escalated at their floor, and an object hint still goes to the agent.
- [ ] **Step 2–4:** fail, implement, pass. `handle` touches the rules only inside `if rules is not None`.
- [ ] **Step 5:** Commit `rules task 4: rules in the routes, and the agent's task for a look rule`.

### Rules task 5: run log, numbers, and the two commands

**Files:** modify `agentlab/run_log.py`, `agentlab/audit.py`, `evaluate.py`, `run_replay.py`, `tests/test_run_log.py` (key set), `tests/test_perception_run.py` (`TASK_8_KEYS`), `tests/test_unchanged_without_rules.py` (new-key lists). Test: `tests/test_rules_run.py`.

**Produces:** row fields `explained_by`, `rule_id`; summary keys `explained_by_rule`, `explained_by_agent`, `agent_calls_saved`; `evaluate.run_perception(..., site_rules=None)`; `evaluate.run_repeats(..., site_rules=None)`; `run_replay.tick(..., rules=None)`; `--site-rules FILE` on both commands.

- [ ] **Step 1: failing tests:**
  - `test_rows_and_summary_with_rules`: a replay of a test site with a rule that explains its closed-zone alerts: `explained_by`, `rule_id`, `dismissed_by rule`, and the three summary counts.
  - `test_new_fields_in_both_modes`: without rules, the rows and the summary hold the new keys; a dismissal says `agent`; the counts are right.
  - `test_old_run_log_scores_again`: rows without `explained_by` (as in the kept runs) are scored, with a dismissal counted as explained by the agent.
  - `test_no_rule_code_runs_without_the_flag`: in a fresh Python process, a stub replay through `evaluate.run_perception` and `run_replay.tick` leaves `cctv_playground.site_rules` out of `sys.modules`.
  - `test_main_site_rules`: `evaluate.py --detector perception ... --site-rules FILE` prints the explained cards; with the stand-in detector it stops with the plain message; a refused file stops before the replay.
  - `test_rule_errors_are_noted_in_the_audit_log`, `test_audit_holds_the_rule`, `test_run_replay_tick_with_rules`.
  - `test_repeats_pass_the_rules_on`.
- [ ] **Step 2–4:** fail, implement, pass. Update the two pinned key sets and the snapshot test's lists.
- [ ] **Step 5:** Commit `rules task 5: run log fields, summary counts and --site-rules (test_card_row_keys and TASK_8_KEYS updated for the new keys, approved)`.

### Rules task 6: the tester

**Files:** create `agentlab/rules_tester.py`, `rules_test.py`. Test: `tests/test_rules_tester.py`.

**Produces:** `recorded(run_dir) -> list[dict]`; `try_rules(data, site, alerts, only=None, labels=None) -> dict`; `render(report) -> str`; the command of design section 6. `rules_helpers.recorded_run(tmp_path) -> Path`: the 11 candidates of the run `20261204-121359-r1`, written by code.

- [ ] **Step 1: failing tests:**
  - `test_section_8_table`: the starter rules on the recorded run: R-001 matches the three hall alerts first seen 13:50:00, 13:52:10 and 13:54:20, each recorded as explained by the agent, and saves 3 agent calls; R-002 and R-003 match nothing.
  - `test_before_and_after`: 8 sent to the guard and 3 explained before; the same after, with 3 explained by a rule and 3 calls saved.
  - `test_warnings`: a rule that explains an alert the run sent to the guard; a rule that matches nothing (also with the roster spelt another way, review focus 3); an alert under both `explain` and `always_alert`; a `look` rule with its count.
  - `test_drafts_are_tested_and_off_rules_are_not`, `test_one_rule` (`--rule`, and an unknown id stops).
  - `test_with_labels`: a matched alert that overlaps a real label within 10 s flags the rule as too broad; a look-alike is named as one; without the flag the report holds no label id, no note and no `real`.
  - `test_run_made_with_rules` (review focus 5): a row already explained by a rule saves no call.
  - `test_no_model_and_no_video`: in a fresh process the command leaves `pydantic_ai`, `anthropic` and `cv2` out of `sys.modules`, on a site whose video files do not exist.
  - `test_json_output` and `test_missing_run_folder`.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `rules task 6: rules_test.py, the tester`.

### Rules task 7: the assistant and the form

**Files:** create `agentlab/rules_assistant.py`, `rules_assistant.py`. Test: `tests/test_rules_assistant.py`; append to `tests/test_rules_safety.py`.

**Produces:** `ASSISTANT_MODEL`, `ASSISTANT_INSTRUCTIONS`, `build_assistant(model)`, `class Session(rules_path, run_dir, index, profile_path, model=..., out_dir=None, say=print, ask=input)` with `opening()`, `turn(text)`, `settle(proposal, choice)`, `scripted(messages)`, `talk()`, `save()`; `form(session)`; the command of design section 7.

- [ ] **Step 1: failing tests** (scripted `FunctionModel`, `ALLOW_MODEL_REQUESTS = False`):
  - `test_opening_names_the_largest_group`: built in code; names the cameras and their counts and asks one question about the hall.
  - `test_tools_give_the_site_the_alerts_and_the_rules`.
  - `test_a_valid_proposal_is_tested_and_printed`: the program prints the rule in plain words and its test result (3 hall alerts).
  - `test_scripted_run_saves_drafts_only`: status `draft`, source `assistant`, a new id, and no question asked.
  - `test_the_person_chooses`: `activate` saves an active rule, `draft` a draft, `drop` nothing; any other answer is asked again.
  - `test_a_wish_is_noted`, `test_refused_proposals_come_back_with_plain_reasons` (a trait word, an unknown camera).
  - `test_labels_never_reach_the_assistant`: no label id, note or `real` in any message or in the saved conversation.
  - `test_conversation_is_saved_and_its_cost_logged`, `test_form_needs_no_model`, `test_main_needs_a_key_only_for_the_model`.
- [ ] **Step 1b:** in `tests/test_rules_safety.py`:
  - `test_the_assistant_cannot_explain_a_fall`: the scripted model proposes `explain` for `person_down`, then for `fight`, then for `unattended_object`, then a `priority: low` for `person_down`. Each comes back refused, and the rule file is unchanged, byte for byte.
  - `test_the_assistant_cannot_activate`: no tool takes a status; a proposal whose arguments carry `status: active` fails validation and saves nothing.
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** Commit `rules task 7: rules_assistant.py, the assistant and the form`.

### Rules task 8: README, checks and review

- [ ] Add "Site rules" to `README.md`: what it is, the three commands, the limits from the design's "Risks". Add the new run-log fields to the reproduce notes. Update the test count.
- [ ] Run the whole suite and the free checks of design section 10. Check the snapshot against a scratch copy of `4b95763`.
- [ ] Request a code review of the branch from `4b95763`, and fix what it finds.
- [ ] Commit `rules task 8: README, site rules and the new run-log fields`.

## Paid checks, only after a go

1. One agent run with the rules, about $0.05.
2. One scripted assistant conversation on a rule file with no rules, about $0.02.

---

## As built (4 December 2026)

Every task above was built in the order given, one commit each. This section lists the decisions taken while building and the points where the result differs from the plan. It is the record; the tasks above are the plan as written before the build.

### Decisions taken while building

28. **YAML surprises are read as the person meant.** Unquoted, YAML reads `status: off` as false: it is stored as `off`. The rule file is read with a loader that keeps an unquoted `13:00` as the text `13:00` (plain YAML would read it as the number 780). A bare number such as `800` is never a time. A saved file quotes both.
29. **A third lock, in the routes.** `routes.handle` does not trust the rules object it is given. It explains only a closed-zone alert on the agent-first route, it takes only a fixed list of fields from what the rule code answers (never a verdict, a reason or a state), and it applies the priority floor again. So the locks are in three places: the file check, `SiteRules.decide`, and the routes. A test switches each of the last two off in turn and shows the safety tests then fail.
30. **`may_be_explained` at run time** needs all three: a closed-zone kind, the agent-first route, and not an object hint. A kind that perception adds later is treated as urgent: never explained, floor high.
31. **A dismissal with no rule involved** still records `explained_by: agent` on the stored alert when rules are on. When rules are off the store is untouched and the run log works it out from the verdict.
32. **Audit log.** A run with rules starts with one `site_rules` entry (the file, its SHA-256, the ids of the active rules). The verdict entry of an alert explained by a rule has `run_file: null` and no model or cost, because no agent call was made. A rule error is one `rule_error` entry.
33. **`rule_errors` in the result.** `evaluate.run_perception` adds `rule_errors` to its result only when rules are on, so the result keeps its shape without them.
34. **The tester takes a stored candidate back to what perception delivered.** A run made with rules may have stored a candidate with a shown-first route or a rule's question. The tester restores its own route and drops the question before it tests.
35. **`--rule` tests a rule whatever its status**, also one that is off.
36. **A wish is saved at once.** It is not a rule and changes no alert, so nobody is asked. A wish that mentions a personal trait is refused.
37. **A rule file that does not exist yet.** The assistant starts with no rules and creates the file at the first save.
38. **The person's choice.** The program asks "Save as draft, activate, or drop?" until the answer is one of the three. The end of input counts as drop. The rule is checked again at the moment it is saved.
39. **A failed model turn** saves nothing and drops the proposals of that turn.
40. **The form** asks the same questions in the same order for a kind of rule: 12 for `always_alert`, 13 for the others.
41. **The check of a perception run folder** also reports an answer that cannot be timed (no `response_us` and no piece with its key) and an object hint with no call. The adapter would lose the first and stop on the second.
42. **`scripts/check_perception_run.py --fields`** prints the table of the doc, and `--index` also checks the folder names.
43. **The terminal review names the rule.** `review.py --closed` lists an explained alert with the other closed alerts, so a person can confirm or reopen it today. Its line now says "Rule R-001: explained, no agent call" where it said "Agent: dismiss". Alerts without a rule print as before.

### After the code review

A fresh reviewer went through the whole branch. It found no rule file that could explain a fall, a fight, an object or a hint, and confirmed that a replay without rules is unchanged. It found twelve other points. Ten were fixed, each with a test that failed first. Decisions taken on the way:

44. **A priority rule only raises an urgent alert.** The design's floors allow `priority: medium` for an unattended object. The rule that does not bend says no rule may lower one. A medium rule lowered an object that the agent had rated high. The stricter reading was taken: for a fall, a fight, an unattended object or a kind this code does not know, a priority rule gives the highest of its own priority, the floor and what the alert already has. A closed-zone alert can still be set lower. The lock is in `SiteRules.finish` and again in the routes.
45. **Rule code only gets copies.** The routes read the candidate's kind and route once, before any rule code runs, and hand the rule code copies of the candidate and of the fields. So buggy rule code that edits what it was handed cannot move a lock. A mark that cannot be stored is dropped with a note, and a failing error listener never loses the alert.
46. **An error after the decision never explains either.** When the rule code fails while an explained alert is being built, the alert goes to the agent.
47. **Nothing is written while the model talks.** A noted wish waits, like a proposed rule, until the model's turn is over. In a conversation the program asks the person "Note this wish?". In a scripted run it is noted, as drafts are saved.
48. **A save adds to the file as it is on disk.** The rule file is read again at each save and the new rule or wish is added to that. What a person changed in the file while the conversation was open is kept, so a rule never returns to a status it had before. If the id was taken in the meantime, the rule gets the next one. A file that can no longer be read is left alone, and the program says so.
49. **Free texts are one line of plain text.** A name, words, a question, an instruction or a wish with a line break or a control character is refused. The model's own text is printed without terminal codes. So a model cannot draw a false screen in front of the person who approves.
50. **The site's own names are not screened.** An area called "Children's ward" or a door called "Wheelchair ramp" can be named in a rule. The same words outside the place name are still refused.
51. **The tester on a run that was itself made with rules.** A row that a rule explained there has no agent verdict. When the tested rules do not explain it, it is counted on its own line, "to the agent, not recorded", with a warning. A row that an always_alert rule showed is counted as the agent decided then.
52. **`describe` says only what happens today.** It no longer says an explained alert "stays in the queue": today's screen lists it with the alerts closed by the agent, with the rule in its reason. The design leaves the new screen to a later slice.

Two small points were left as they are:

- `rule+agent` is recorded when the agent dismissed after any successful video check, as the design says. The code cannot read whether the video answered yes.
- A rule file with no `site:` line is accepted on any site (decision 6 refuses only a wrong name).

### Where the result differs from the plan

- **Test names and counts.** Some tests were split or renamed while writing them, and more were added than the plan lists. The suite went from 427 to its final count in the README.
- **Integration task 1.** The plan's `test_run_log_joins_with_dev_01` became `test_every_row_joins_with_the_hand_off_files`, on the snapshot test site, because the demo site's videos are not in git. A second test checks that every microsecond time agrees with its wall-clock string.
- **Rules task 3.** `decide` leaves a locked `explain` rule out of `matched` as well, so the record never says a rule matched an alert it was not allowed to touch.
- **Rules task 5.** Printing: `evaluate.py` prints a "Site rules" block after the cards, only when rules are on. The three summary counts are printed in both modes, because the summary holds them in both modes.
- **Rules task 6.** The module does load OpenCV through the site context (an import, no file is opened). The test proves "no video" by running on a site whose video files do not exist, and "no model" by checking that no model library is loaded.
- **Rules task 8** was split in two commits: the fixes from the code review, then the README and these notes.
- **Nothing in the design was left out.**
