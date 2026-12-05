# Joining the perception chain to the agent layer: design

4 December 2026. Status: approved by Member 4 (agent layer) on 4 December 2026, with one change the same day: Member 4 runs the perception chain himself. Member 2 (perception) is informed of the settings and of the site profile format.

## Why

- The perception chain (branch `perception-prototype`, frozen at tag `v1-gel`) finds events without labels and writes typed, timed alerts.
- The agent layer (`cctv-playground`) sorts alerts with site context, but starts from a stand-in detector that reads the labels.
- Submission is on 11 December and the demo on 16 December. The chain must run from camera to report with no answer key.

## Goals

1. Every alert in the playground comes from perception output files. Labels are used for scoring only.
2. Falls, fights and abandoned objects reach the guard's inbox at perception time. The agent's findings are added afterwards.
3. Zone alerts go through the agent before the guard sees them. A dismissal carries a cited reason and can be reopened.
4. One real event gives one card.
5. One run log gives every KPI: alerts reaching a person, time to alert, urgent events kept, cost.

## Not in this design

- Any change to the perception code, question or thresholds. They stay frozen.
- A shared Python environment, or imports from the perception code into the playground.
- Standing orders and the new guard screen. Each gets its own short design after this one.
- Footage search and live streams.

## What would make this a failure

- The agent dismisses or delays a fall, a fight or an object alert.
- Any step on the alert path knows the labels.
- A number measured on clips we tuned on is presented as a verdict.

## Constraints

- The playground runs on Python 3.15. The perception chain runs in its own environment (Python 3.12, PyTorch), in the worktree `../../perception-prototype`.
- Member 4 runs the perception code unchanged, with his own Gemini key. Its `src` and `tests` at the branch head are identical to the frozen tag `v1-gel` (compared on 4 December).
- The perception worktree is read-only: nothing in it is edited or committed.
- The repo is public: no keys, no dataset videos or frames, no member names in files.

## Approaches considered

| Approach | Verdict |
|---|---|
| **A. File hand-off, routes split by alert type.** A run script in the playground produces the files with the perception code. | **Chosen** (Member 4, 4 December). |
| B. The agent in front of every alert (plan of 26 November) | Rejected. The slowest on-time fight alert took 28.4 s; the agent adds 11 to 16 s; the target is 30 s. It also breaks the perception contract, where an alert shows at once. |
| C. A screen only, on top of the perception registry | Rejected. No site context, alert volume unchanged, and the agent layer goes unused. |
| D. Import the perception code and run it inside the replay loop | Rejected for this week. It would force one shared environment with heavy dependencies, and paid calls on every replay. |

## Design

### 1. Hand-off files

Written by the run script of section 8. One folder per camera of a run, `cctv-playground/perception_runs/<run>/<camera>/`:

| File | Content |
|---|---|
| `incidents.json` | `registry.to_json()`, alert format version 3 |
| `status.json` | `registry.status_json()` |
| `run.json` | camera, video file and SHA-256, `origin` (clock time of video second 0), zone file, code version, model, number of calls, cost, answer times |
| `calls.json`, `answers.jsonl`, `journal.jsonl` | the prepared calls, every Gemini answer with tokens and cost, one final outcome per call |
| `data/boards/` and `boards/` | the images: at the path each alert names in `board.path` (relative to the camera folder), and by name |

The JSON files are committed. The images are git-ignored. `status.json` is stored and not read in version 1.

### 2. Alert types and routes

| Perception class | Playground kind | Route | Agent may dismiss |
|---|---|---|---|
| `person_down` | `person_down` | shown first | never |
| `fight` | `fight` (new) | shown first | never |
| `object_left` | `unattended_object` | shown first | never |
| `intrusion`, confirmed | `after_hours_person` | agent first | yes, with cited context |
| `intrusion`, not confirmed or unverified | `after_hours_activity` (new) | agent first | yes, with cited context |

`after_hours_activity` means movement in a closed zone with no person confirmed, often a vehicle. The agent uses its video tool to say what it is. *(My call: it keeps the existing kinds and adds one.)*

### 3. Adapter: `PerceptionDetector`

- Same interface as `OracleDetector`: `poll(now)` returns candidates. `run_replay.py` and `evaluate.py` get a `--detector perception|oracle` option. The oracle stays for tests.
- A candidate is released when the replay clock passes the alert's registry time (`clock.incident_us` plus `origin`), never earlier.
- A candidate is a snapshot of what was known at that moment: only answers, evidence and labels timed at or before release. The file holds the final state, so the adapter must cut the future off.
- New field `perception` on the candidate: class, verification label, Gemini's verdict, zoom, sentence and summary, image path, box in pixels, frame size, whole-scene flag.
- Perception sentences pass through the existing gender-word filter before the agent, the screen or a report sees them.

**Updates and follow-ups** (added 4 December after the first free run on the demo site). The perception registry keeps a zone alert open while movement continues with gaps under 60 s, and adds each new piece to it. On the drop-off camera one alert runs from 13:51:10 to 13:55:00 and covers three vehicles. The adapter therefore reads an alert's evidence in time order:

- Evidence timed at or before release belongs to the first candidate.
- Later evidence (new pieces, new answers, a changed label) is delivered at its own time as an **update** on the same card, written as an update row.
- **Follow-up:** when a piece arrives 120 s or more after the last candidate released for that alert, a new candidate is released with the id `<perception id>#2`, `#3` and so on, and the agent triages it again with the records of that moment. 120 s is the chain's own silence period after an acknowledgement. *(My call.)*

### 4. Linking: one event, one card

Plain code, before the agent. Two alerts on the same camera that start within 60 s are linked when:

- they have the same type, and one is on a zoom and the other on the whole scene; or
- they have different urgent types, and their areas overlap or one is on the whole scene.

The first alert becomes the card; later ones are attached to it. A linked fight and person on the floor is titled "Fight, person on the floor". Linking across cameras stays with the agent, as today. *(My call: code, not the model, so it is cheap and testable.)*

Known limit: two unrelated urgent events on one camera within 60 s can land on one card. The card still shows every finding and image.

### 5. Alert record

- **Shown-first kinds:** the alert is written at release with the state "checking". When the agent finishes, an update is appended: context, links, priority, reason. The verdict is always "escalate", enforced in code. The report is drafted after the guard approves, as today (`report.py`), so it can state the action taken and no draft is paid for an alert the guard dismisses.
- **Agent-first kinds:** as today. The agent runs, then the alert is written as escalated, dismissed or linked.
- `AlertStore` stays append-only and gains update rows.

### 6. Agent changes

- The agent starts from the `perception` field, not from `ask_video`.
- `ask_video` and `second_look` stay as tools for three cases: a zone alert with no person confirmed, an object alert (Sonnet, by rule, as today), and a conflict between perception and site context.
- The procedures get a rule for fights: urgent, never dismissed, high priority.

### 7. Site profile, version 1 (shared with Member 2)

One file per site, `site_profile.yaml`, read by the agent and exported for the perception chain:

```yaml
site: {name: ..., opening_hours: [...], closed_days: [...]}
cameras:
  - id: CAM-01
    area: Drop-off loop
    doors: [Main gate]
    neighbors: [CAM-02]
    zones:
      - name: Loop and access road
        grid: 4
        cells: [8, 9, 12, 13]            # perception's 4x4 grid, row by row, 0 to 15
        armed: [["00:00", "24:00"]]
        expected: Weekend guard's car around 13:54
watch_list: {person_down: urgent, fight: urgent, object_left: urgent, zone: context}
records: {access_log: ..., roster: ..., procedures: ...}
```

- A small script exports each zone to the perception zone file (`forbidden_cells`, `forbidden_hours`), so both halves read the same zones.
- The cells above are an example. The real cells for the 7 demo cameras are drawn on one frame per camera with the grid overlaid, and approved by Member 4.

### 8. Perception runs and the first joined run

1. **Fixtures first.** Until the first site run exists, build against 15 real alerts replayed from the pilot answers committed on the perception branch (no API call, no video). Appendix A has the script and the expected counts.
2. **Run script.** `scripts/run_perception.py` lives in the playground and is run with the perception environment's Python. Step 1 (free) runs the chain on each camera file and keeps the calls; step 2 (`--send`, paid) asks Gemini and writes the folder of section 1. Zone files come from the site profile through `scripts/export_zones.py`.
3. **Settings, copied from the perception pilot:** hybrid path, frozen filter parameters, question version 3, model `gemini-3.6-flash`, thinking LOW, one zone file per camera. Person confirmation on zone alerts stays off, which is the default: with it on, a vehicle in a closed zone would raise no alert at all.
4. **Free step before any paid run.** It prints the pieces kept per camera and the guaranteed cost. The paid run has a spending ceiling of $3. First preview on the demo site (stand-in person detector): 103 of 588 pieces kept, about $0.20 expected, $0.97 guaranteed.
5. **Joined run.** `evaluate.py --detector perception --triage agent` gives the KPI table, next to the stand-in run of 22 November.

### 9. Scoring and run log

- **Written before the first joined run.** A label counts as found when an alert of the matching kind on that camera overlaps the label's span, widened by 10 s on each side. Perception works in 10-second pieces, so a tighter tolerance would punish the piece boundary. *(My call.)*
- Time to alert is the moment the guard can see the alert, minus the label's start.
- A label can also be found through an update or a follow-up of a card: its time to alert is then the time of the first update or follow-up whose piece overlaps the label.
- Alerts that match no label are listed apart and checked by eye, not counted as false alerts unseen.
- `run_log.jsonl`, one line per card: linked perception ids, camera, kind, route, perception time, guard-visible time, agent seconds, verdict, priority, who dismissed, reason, tools used, cost, matched label. The format is offered to Member 3 (validation).

### 10. Development footage and never-seen footage

- **Development site.** The 7-camera demo site. Zones, rules and prompts are tuned on it, so its numbers are labelled "development".
- **Never-seen site.** A second site, assembled only after the joined chain is frozen with a git tag, from footage no part of the system has run on. The footage is chosen by a written rule without looking at it. Its zones are drawn from the layout before any run. Its labels are written by watching and checked by Member 4. The pass and fail criteria are written before the run. One run, reported whatever the result.
- **Optional, free:** the answers of Member 2's general evaluation (265 alerts on never-seen videos), replayed through the adapter and the linking step if he shares the run folder. It measures cards per event and that no urgent alert is dropped. It has no site records, so it says nothing about dismissals.

## Left to the builder

File and module names, the exact JSON fields of the update rows and the run log, the command-line flags, and the tests (written first, as in the earlier sessions).

## Risks and open points

1. **Stitched 640×360 site videos are untested with the motion filter.** Hard cuts between clips may trigger it, and far objects are small. The dry run shows how many pieces each camera keeps; if a camera keeps far more than the others, rebuild it from the original files.
2. **No vehicle class in perception.** Vehicles appear only as unconfirmed zone activity.
   In the first free run the motion filter kept no piece for two labelled car-park events (a small car turning, a person getting out of a far car). Small, far events can be missed before any model looks; the stand-in detector hid this.
3. **Abandoned objects are weak on the perception side** (not evaluated; 0 of 145 annotated deposits became eligible). The bus-station bag may raise no alert.
4. **The linking rule was written after seeing the 1.6 alerts per event.** Its effect on the pilot alerts is an illustration, to be confirmed on the joined run.
5. **The perception code was developed on Linux and is run here on macOS.** Results on this site are a new measurement on new footage, not a repeat of Member 2's evaluation, and are reported as such.

## Order after this design

The join by Monday 7 December, standing orders on Tuesday, the guard screen on Wednesday, the video on Thursday, submission on Friday 11 December.

## Addendum, 4 December: after the first joined runs

The sections above are the design as approved in the morning. The points below changed or were added the same day. The agent layer was then frozen at the tag `agent-v1`. Results: README, "With the real perception chain".

1. **Object hints (adds to sections 2 and 3).** The chain raised no object alert on the development site: the bag appears only as an object hint in `status.json` (`secondary`, kind `object_hint`). Hints now become candidates.
   - Hints on one camera whose pieces start at most 60 s apart are one candidate of kind `unattended_object`, on the agent-first route.
   - It is released 30 s after the first hint's piece ends. A later hint of the group is an update, or a follow-up when it comes 120 s or more after the last candidate.
   - The agent must call `second_look`, centred on the end of the first hint's piece. A rule in code turns a dismissal without a successful second look on that camera into an escalation.
   - An object is attended only while the person who put it down or carried it is still with it. The agent dismisses only when the second look shows the object gone or that person back with it.
   - A hint card never links to another card and never takes one, so a fall next to it is still shown first on its own card.
   - Hints are not counted as perception alerts: the baseline of "reduction against perception" stays what the chain alone would show the guard.
2. **The agent reads perception's words (adds to section 6).** Its task explains Z1 to Z3 and V (regions of perception's image, not zones of the site) and names the camera's closed zone from the site profile (`--site-profile`). Procedure 1 is applied as written: a roster entry or a valid badge explains people in a closed zone, with no condition added by the agent.
3. **Site records (section 7).** The hall's roster entry is an event booking of about 20 people and the hall badge belongs to the organiser, to match the footage.
4. **Scoring words (adds to section 9).** A look-alike with no alert says "no alert"; a real event with none is "missed by perception". A look-alike found only through updates of a card the guard already had is "absorbed" and is counted apart from right and wrong. `--repeats` works with `--detector perception`.
5. **Never-seen footage (replaces the plan in section 10).** The second site with its own zones and records was not built. Two things were run after the freeze, once each: the free replay of Member 2's general evaluation through linking and routes, and the agent on the object hints of 11 ABODA videos and 4 MEVA G331 clips (`scripts/never_seen.py`). Camera ids are neutral in that import, because a dataset name would tell the agent what to expect. The closed-zone route has no never-seen test.
6. **Proposed for the guard screen.** The agent can dismiss a closed-zone alert, which the perception alert contract does not let a model do (its section 11, rules 1 and 3). On the screen a zone pre-alert is therefore shown at once as "checking", and an alert the agent dismissed stays visible in an "explained by records" list.
7. **Known limits at the freeze.**
   - Objects: the agent finds them but hardly filters (17 of 18 hint cards reached the guard on never-seen footage), and a new hint at the same place makes a new card.
   - After the agent dismisses a zone alert, new movement on that alert is hidden until the next re-check, up to 120 s later.
   - The perception filter kept no piece for 2 real car-park events on the development site.
   - Standing orders and the guard screen are not built yet. The order in "Order after this design" was overtaken: the join was finished on 4 December.

## Appendix A: fixtures from the perception pilot

Save as `scripts/dump_pilot_fixtures.py` and run from `cctv-playground`:

```bash
.venv/bin/python scripts/dump_pilot_fixtures.py ../../perception-prototype tests/fixtures/perception
```

Expected output: G509 6 alerts (all `intrusion`), G299 0, Rest_FallOnFloor 2 (`person_down`), Rest_SlumpOnFloor 1 (`person_down`), Rest_WiggleOnFloor 2 (`person_down`), Fight_OneManDown 4 (2 `fight`, 2 `person_down`). The script only reads the perception worktree, and stops if an answer is missing from the archive: it can never call the API.

```python
"""Replay the archived perception pilot answers through the perception registry and write the alerts
in the alert format (version 3). No API call: a call missing from the archive stops the script."""
import json
import sys
from datetime import datetime
from pathlib import Path

repo, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(repo / "src"))
sys.path.insert(0, str(repo / "experiments" / "cv_filter"))

import send_common as sc  # noqa: E402
from security_augmented.hybrid import CallJournal, replay  # noqa: E402
from security_augmented.incidents import Registry  # noqa: E402

RUN = repo / "experiments" / "cv_filter" / "pilot"


def never(call):
    raise SystemExit(f"not in the archive, nothing is asked: {call.key}")


manifest = json.loads((RUN / "manifest.json").read_text())
out.mkdir(parents=True, exist_ok=True)
for s in manifest["sources"]:
    sender = sc.Sender(never, RUN / "answers.jsonl", 0.0, lambda c: 0.0, "gemini-3.6-flash")
    calls = [sc.call_of(r) for r in s["calls"]]
    sizes = [c.frame_size for c in calls if c.frame_size]
    # MEVA camera G509 starts at 16:10:00 on 11 March 2018; the other sources have no wall clock.
    origin = datetime(2018, 3, 11, 16, 10, 0) if s["name"] == "G509" else None
    reg = Registry(origin=origin, frame_size=sizes[0] if sizes else None)
    reg, _ = replay(calls, sender, journal=CallJournal(RUN / f"journal_{s['name']}.jsonl"), registry=reg)
    assert sender.asked == 0
    incidents = reg.to_json()
    (out / f"incidents_{s['name']}.json").write_text(json.dumps(incidents, indent=1, ensure_ascii=False))
    (out / f"status_{s['name']}.json").write_text(json.dumps(reg.status_json(), indent=1, ensure_ascii=False))
    kinds = {}
    for i in incidents:
        kinds[i["cls"]] = kinds.get(i["cls"], 0) + 1
    print(f"{s['name']}: {len(calls)} calls, {len(incidents)} alerts {kinds}")
```
