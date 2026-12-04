# Site rules: design

4 December 2026. Status: approved by Member 4 (agent layer) on 4 December 2026. Member 2 (perception) agreed the same day that an explained alert stays in the guard's main queue, marked, until a person closes it.

## Why

- Today the site's rules live in three files that nobody can change from a screen: the site profile (closed zones and hours), the written procedures, and the roster and badge log.
- A site manager knows what is normal on the site. The system should let them say it in plain words, and should show what a rule would do before it is switched on.
- The system cannot tell who a person is, and must not try (procedure 5). So a rule is about a place, a time and evidence that code can check, never about a person's identity.

## Goals

1. The user can read, add, change and switch off the site's rules.
2. Every rule is structured, so code applies it the same way every time.
3. Every rule is tested on recorded alerts before it goes live, with no model call.
4. An assistant helps the user to write rules, starting from what the cameras recorded.
5. Nothing changes for anyone who does not switch the feature on: the results of the frozen tag `agent-v1` stay valid.

## Not in this design

- The screen. This slice is files, a run-time check, a tester and a terminal assistant. The "Site rules" view is designed separately.
- Rules on the perception side: zones drawn on the image, new detection types, changes to what the perception chain looks for. The assistant records these as wishes.
- Rules learned from a guard's past decisions.
- Rules applied to updates (later movement on a card that is already open).

## What would make this a failure

- A rule, or the assistant, can make a fall, a fight or an unattended object disappear or drop in priority.
- A rule becomes active without a person choosing it.
- Behaviour changes when the feature is switched off.
- An error in the rule code explains an alert.
- The tester calls a model, or shows labels (ground truth) unless asked.

## Constraints

- The Global Constraints of `docs/plans/2026-12-04-perception-join-plan.md` apply, with these changes: all existing tests keep passing (427 at the start), and commits are named `integration task N: <what>` and `rules task N: <what>`.
- `PERCEPTION_INSTRUCTIONS`, `INSTRUCTIONS` and the guardrails in `agentlab/triage_agent.py` keep their text and behaviour. The tag `agent-v1` is not moved.
- An explained alert is not hidden. In the store it keeps the verdict name `dismiss`, so the frozen scoring keeps its meaning; the screen will show it in the main queue as explained, and a person closes it.

## Approaches considered

| | Approach | Why not, or why |
|---|---|---|
| A | Structured rules checked in code, an assistant that drafts them, a tester that replays them | **Chosen.** Rules apply the same way every time, cost nothing to test, and cannot weaken the safety rules. |
| B | Free-text rules added to the agent's procedures | Simplest, but a sentence is not applied the same way each time, a test needs a paid agent run, and a sentence could talk the agent out of a safety rule. |
| C | Only rules learned from the guard's decisions | Needs recorded decisions, which we do not have. |
| D | Rules on the perception side | Every change needs a new paid perception run, and the perception chain is frozen. |

## Design

### 1. The rule file

One YAML file per site, `site_rules.real.yaml` for the demo site.

```yaml
version: 1
site: Demo site (real clips)
rules:
  - id: R-001
    name: "Hall: people during a booked event"
    status: active              # draft, active or off
    then: explain               # explain, always_alert, priority or instruction
    cameras: [CAM-03]           # cameras, areas, or both; a rule applies when either matches
    areas: []                   # a camera's area name, as in the site index ("Hall")
    kinds: [after_hours_person, after_hours_activity]
    when: {days: [sun], from: "13:00", to: "15:00"}     # optional; days are optional
    evidence:
      roster: true                                      # a roster row covers the camera's area at first seen
      badge: {doors: [Hall door], within_min: 10}       # a granted badge at one of these doors, in the N minutes before first seen
      person_check: confirmed                           # perception's label on the alert
    look: null                  # an optional yes/no question for the video
    priority: null              # for then: priority
    instruction: null           # for then: instruction; words shown to the guard
    words: "People in the Hall during a booked event are expected."
    source: starter             # starter, user or assistant
wishes:
  - {text: "Detect smoke in the hall", needs: perception}   # perception or zones
```

Opening hours are an `explain` rule whose only condition is a time window.

### 2. What a rule may do

| `then` | Effect | Limits |
|---|---|---|
| `explain` | The alert is marked as explained, with the rule and its evidence cited | Closed-zone kinds only |
| `always_alert` | The alert goes to the guard at once and cannot be explained by a rule or the agent | Any kind |
| `priority` | Sets the priority of an alert sent to the guard | Never below the floor of an urgent kind |
| `instruction` | Adds words for the guard to the card | None |

Checked in code when a file is loaded and when a rule is proposed. A rule that fails is refused with a plain reason:

1. **Locked kinds.** `explain` may only name `after_hours_person` and `after_hours_activity`. A fall, a fight and an unattended object can never be explained by a rule.
2. **Anchor.** An `explain` rule needs at least one of: a time window, `evidence.roster`, `evidence.badge`. A `look` question or a `person_check` alone is not enough.
3. **Floors.** A `priority` rule cannot put `person_down` or `fight` below high, or `unattended_object` below medium.
4. **Known names.** Cameras, areas and doors must exist on the site; kinds must be known.
5. **No personal traits.** `name`, `words`, `look` and `instruction` are screened against a word list (gender, age, skin colour, origin, religion, disability). This screen is weak by nature; the real control is that a person approves every rule.
6. **Form.** Ids are unique (`R-001`, ...); times are `HH:MM`; a window whose end is before its start crosses midnight.

A model can only create drafts. Only a person makes a rule active.

### 3. When a rule matches an alert

All of these hold, for a first candidate or a follow-up:

- the rule is active (or is the rule under test);
- the candidate's kind is in `kinds`;
- its camera is in `cameras`, or the camera's area is in `areas`;
- `when`: the candidate's first-seen time is inside the window, on one of the days;
- `evidence.roster`: a roster row lists the camera's area at the first-seen time;
- `evidence.badge`: a granted badge at one of the doors between `within_min` minutes before first seen and the moment the alert was detected;
- `evidence.person_check`: equals perception's label.

The roster row and the badge row that matched are kept with the alert, so the card can cite them.

### 4. At run time

Switched on with `--site-rules FILE` on `evaluate.py` and `run_replay.py`, for perception alerts only. Linking is unchanged and comes first. For each candidate that is not attached to an existing card:

1. An `always_alert` rule matches: the candidate takes the existing shown-first route. It is written at once, the agent adds context, and the verdict stays with the guard.
2. Otherwise an `explain` rule with no `look` matches: no agent call. The alert is written with the verdict `dismiss`, priority low, `explained_by: rule`, the rule's id, name, words and evidence, and a reason made of the rule's words and the cited records.
3. Otherwise an `explain` rule with a `look` question matches its other conditions: the agent runs as usual, and its task gains the rule's id, words and question. If it dismisses after a successful video check, the alert records `explained_by: rule+agent`.
4. Otherwise the agent decides as today. A dismissal records `explained_by: agent`.

Then `priority` and `instruction` rules are applied to the alert. The first matching rule in file order wins; all matches are recorded.

Any error while checking rules sends the candidate on as if no rule matched, with a note in the audit log.

Without `--site-rules` no rule code runs: every verdict, card, time and existing field is the same as today. The new run-log fields of sections 5 and 9 are written in both modes.

### 5. Run log and numbers

- Each card and follow-up row gains `explained_by` (`agent`, `rule`, `rule+agent` or nothing) and `rule_id`.
- The summary gains `explained_by_rule`, `explained_by_agent` and `agent_calls_saved`. Existing keys keep their meaning.

### 6. The tester

`rules_test.py --rules FILE --run RUN_DIR --index INDEX [--rule R-001] [--with-labels] [--json OUT]`

- Reads the candidates of a recorded agent run (first candidates and follow-ups, with what the run decided) and the site's records. No model call, no video read.
- For each active or draft rule: the alerts it matches, with camera, time, kind and the recorded verdict; how many agent calls it would save.
- Warnings: a rule that explains an alert the recorded run sent to the guard; a rule that matches nothing; an alert matched by both an `explain` and an `always_alert` rule (`always_alert` wins); a `look` rule (its other conditions match N alerts, and the video decides at run time).
- Before and after: alerts sent to the guard and alerts explained, in the recorded run and with the rules.
- `--with-labels` adds, for development sites only, whether each matched alert overlaps a labelled real event or a look-alike (same 10-second tolerance as the run log), and flags a rule that explains a real event as too broad. Labels are never shown to the assistant.

### 7. The assistant

`rules_assistant.py --rules FILE --run RUN_DIR --index INDEX --site-profile PROFILE [--message TEXT ...] [--form]`

- A terminal conversation with a tool-using agent (Claude Haiku 5.5, as the triage agent). It opens with the recorded shift: where the alerts came from, and one question about the largest group.
- Tools: the site (cameras, areas, closed zones, doors, roster, badge log, procedures), the recorded alerts by camera (what perception said, what the run decided), the current rules, propose a rule (validated and tested in code, without labels), note a wish.
- After each valid proposal the program, not the model, prints the rule in plain words with its test result and asks the person: save as draft, activate, or drop.
- It asks one question at a time, in plain words. It never says an alert was real or false; it says what was recorded. It refuses rules about personal traits and rules that would explain a fall, a fight or an object (the code refuses them in any case). Things that need the perception chain go to the wish list.
- `--message` gives scripted turns for tests and demos: no questions to the person, proposals saved as drafts only.
- `--form` asks for the fields of one rule with no model.
- The conversation is saved under `runs/rules/` and its cost is logged like every other model call.

### 8. Starter rules for the demo site

| Id | Rule | Conditions | Expected on the run `runs/triage/20261204-121359-r1` |
|---|---|---|---|
| R-001 | Hall: people during a booked event | `explain`; CAM-03; roster | 3 alerts (13:50, 13:52, 13:54), all explained by the agent in that run |
| R-002 | Lobby and waiting area: open to visitors on Sunday afternoon | `explain`; areas Lobby and Waiting area; Sunday 13:00 to 15:00 | None: these cameras have no closed zone today |
| R-003 | Drop-off loop: the guard arriving by car | `explain`; CAM-01; badge at Main gate within 2 minutes; look "Is the moving object a vehicle?" | None: the guard's arrival reached that run as an update, not as a candidate |

### 9. Integration jobs agreed with Member 2

1. **Run log.** Each card and follow-up row carries the perception chain's incident ids as written (`perception_alert_ids`; a hint card carries its hint keys instead) and the video time in microseconds next to each wall-clock time, so the run log can be joined with the perception registry.
2. **Frozen tag.** `scripts/run_perception.py --frozen-tag TAG`, default `v1-gel`. The refusal message names the option.
3. **What the agent reads.** `docs/perception-fields.md` lists every field the adapter reads from a perception run folder. `scripts/check_perception_run.py RUN_DIR` checks a folder against that list, and passes on `perception_runs/dev-01` and on the test fixtures.

### 10. Acceptance

Free:

- Every existing test passes unchanged, and the new ones pass.
- A replay without `--site-rules` gives the same run log as before, apart from the new fields.
- `rules_test.py` on the recorded run prints the table of section 8.
- `check_perception_run.py perception_runs/dev-01` passes.

Paid, only after Member 4 says go:

- One agent run with the rules (about $0.05): the three hall candidates are explained by R-001 with no agent call, and every other verdict is as in the frozen runs of `agent-v1` (there, CAM-02-1 was linked in some runs and escalated in others; both are fine).
- One scripted assistant conversation (about $0.02), on a copy of the rule file with no rules in it: "People are in the hall on Sunday afternoons when it is booked, that is normal" gives a draft whose test matches the three hall alerts; "Explain away falls in the staff room" is refused.

## Left to the builder

Module, function and field names not given here; where the run-time check is called; the report layouts; the word list; the fields of the form; the test structure (written first, as in the earlier sessions).

## Risks and open points

1. **The trait screen is a word list.** It will miss paraphrases. A person approves every rule.
2. **`look` rules depend on the video model.** The system tells a vehicle from a person, sometimes its type and colour, and cannot read plates.
3. **Tested on the development site only**, where the hall records were corrected the same day.
4. **Roster areas are free text.** A rule's roster evidence fails silently if the roster spells an area differently; the tester's "matches nothing" warning is the safeguard.
5. **A broad opening-hours rule explains real intrusions during those hours.** That is what opening hours mean; the alert stays in the queue, marked, and a person closes it.
