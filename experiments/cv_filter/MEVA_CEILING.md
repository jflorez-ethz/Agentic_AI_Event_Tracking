# How far can a trigger go on MEVA? Ceiling, trade-off curves and error analysis (27 November 2026)

Offline: no model call, nothing sent. The MEVA footage (Kitware Inc. and IARPA, CC BY 4.0) and every extracted frame stay local in `data/meva/` (gitignored). Committed files hold counts, scores and frame identifiers only.

**Labels.** [M] measured on this machine. [S] simulated on traces ($0.0246 per window sent, the measured CAVIAR first-look average at the launch rate, so a camera-hour of windows costs $8.86 when everything is sent). [A] assumption (operator $1.6 per camera-hour, `master_analysis.md`). [E] checked by eye on a sample.

**Plan frozen before any computation:** [meva_ceiling_plan.json](meva_ceiling_plan.json), commit `6329758`.

## Answer in five points

1. **On busy cameras, no trigger can save much.** A perfect gate that sends exactly the windows holding an annotated activity (O1) still sends **91 %** of windows on the busy development cameras and **76 %** on G424, the counted busy test camera. That is $6.7–8.0 per camera-hour [S], 4–5 times the operator [A]. The best motion gate in principle (O3) sends 81 % and 58 %, above the 50 % mark set in the plan. **A saving on busy cameras is not reachable with a motion gate.**
2. **On quiet cameras, the 15 % target is at the ceiling, not below it.** O1 sends 9.7 % (dev) and 13.1 % (test) and O3 7.8 % and 10.8 %, so the target is formally reachable. But V3, which loses no annotated event, sends 27.5 % on test. **37 of 40** of its "empty" windows show a real person, vehicle or door that MEVA did not annotate [E] (95 % interval 80–97 %). The gap is mostly incomplete labels, not gate errors.
3. **Almost every event the old trigger lost was a matter of scale.** 520 of 564 events lost by C2 were too small to reach its threshold even if the actor's whole box had moved. V3 fixes most of them (38 lost). The rest are distant people just above the size limit, people hidden in a crowd, and actors that barely move [E].
4. **NIST's ActEV scorer runs on our gates and agrees where it can.** On the quiet cameras, every event we count as lost is also missed by the scorer. Its extra misses are explained by its one-to-one alignment rule, which a type-agnostic gate cannot satisfy.
5. **Recommendation:** the only design whose ceiling is clearly lower than V3 is an **event-and-track trigger** (send when an actor appears, and when one stays put). Its ceiling is $0.89 instead of $2.44 per quiet camera-hour, and $3.84–4.50 instead of $8.49 on G424 [S], with no annotated event lost. That ceiling is optimistic (see below), and even at the ceiling busy cameras stay above the operator. **The economics of busy cameras have to come from the cost per window or from mode A (alert verification), not from a trigger.**

## Raw material

- **Data:** the 6 development and 5 test cameras, 20 min each, already on disk.
- **KPF files:** `*.activities.yml` (spans and actor ids), `*.geom.yml` (one box per actor per frame) and `*.types.yml` (actor class). Both KPF spellings occur, bare and quoted keys, and both are parsed. The event lists match the earlier runs exactly on all 11 cameras.
- **Caveat, measured:** MEVA boxes exist **only while the actor takes part in an annotated activity**.
  - Across all 11 cameras, 0 box-frames fall outside the actor's own activity spans.
  - So O2 (actor present) is almost O1, and every geometry oracle sees only annotated actors.
  - The audit below shows how many unannotated people that leaves out.

### Actor size (box height, median, with p10–p90)

| Camera | Split, stratum | Tracks | Height at 1080p | Height at 384 px | Box area at 192 px (C2 needs 83 px² moving) | Box area at 384 px (V3 needs 21 px² moving per cell) |
|---|---|---:|---:|---:|---:|---:|
| G301 | dev, quiet | 11 | 125 (115–231) | 25 | 71 | 286 |
| G509 | dev, quiet | 7 | 218 (186–400) | 44 | 275 | 1,101 |
| G505 | dev, quiet | 15 | 48 (38–58) | 10 | 36 | 144 |
| G299 | dev, busy | 1,541 | 162 (75–251) | 32 | 114 | 455 |
| G341 | dev, busy | 446 | 92 (57–114) | 18 | 45 | 180 |
| G423 | dev, busy | 226 | 88 (71–173) | 18 | 36 | 142 |
| G326 | test, quiet | 22 | 692 (562–796) | 138 | 1,873 | 7,490 |
| G419 | test, quiet | 27 | 282 (246–522) | 56 | 410 | 1,639 |
| G421 | test, quiet | 34 | 254 (169–386) | 51 | 271 | 1,085 |
| G424 | test, busy | 242 | 52 (33–153) | 10 | 12 | 50 |
| G339 (not counted) | test, busy | 647 | 34 (23–53) | 7 | 6 | 26 |

- **On four cameras the median actor is too small for C2 to detect at all:** G505, G341, G423 and G424. Their median box area at 192 px is below the 83 px² that C2 needs moving. This is the scale failure found in `MEVA_RESULTS.md`, now measured directly.
- **The busy test cameras film the smallest people:** 34–52 px tall at 1080p, 7–10 px at the analysis width.

## Ceiling: what a perfect gate would send

Oracles, as frozen in the plan:
- **O1:** the window holds an annotated activity.
- **O2:** an annotated actor is present.
- **O3:** an annotated actor moves (≥ 0.1 × box height in 1 s, or height changes ≥ 10 %).
- **O4:** an actor appears.
- **O5:** O4, plus a dwell of ≥ 30 s, re-sent every 6 windows.

Pooled over counted cameras; 95 % bootstrap intervals over cameras in brackets.

| Cell | Gate | Windows sent | Events recalled | Eye cost per camera-hour [S] |
|---|---|---:|---:|---:|
| dev, quiet (3 cameras) | O1 activity | 9.7 % (5.8–13.3) | 100 % | $0.86 |
| | O3 moving | 7.8 % (5.0–13.3) | 96.9 % (86–100) | $0.69 |
| | O4 new actor | 6.4 % (4.2–10.0) | 100 % | $0.57 |
| | O5 new or dwell | 6.7 % (5.0–10.0) | 100 % | $0.59 |
| | C2 frozen | 9.2 % (6.7–10.8) | 62.5 % (20–100) | $0.81 |
| | V3 frozen | 20.6 % (15.8–28.3) | 100 % | $1.82 |
| dev, busy (3 cameras) | O1 activity | 90.9 % (78.5–100) | 100 % | $8.05 |
| | O3 moving | 80.9 % (69.4–91.7) | 99.6 % | $7.17 |
| | O4 new actor | 74.2 % (62.0–90.0) | 99.9 % | $6.58 |
| | O5 new or dwell | 77.3 % (64.5–91.7) | 99.9 % | $6.85 |
| | C2 frozen | 43.5 % (21.5–73.3) | 73.5 % (36–91) | $3.85 |
| | V3 frozen | 87.5 % (70.3–99.2) | 99.1 % | $7.75 |
| test, quiet (3 cameras) | O1 activity | 13.1 % (9.2–15.0) | 100 % | $1.16 |
| | O3 moving | 10.8 % (9.2–13.3) | 94.2 % (91–100) | $0.96 |
| | O4 new actor | 10.0 % (7.5–11.7) | 100 % | $0.89 |
| | O5 new or dwell | 10.0 % (7.5–11.7) | 100 % | $0.89 |
| | C2 frozen | 22.8 % (11.7–29.2) | 95.7 % (92–100) | $2.02 |
| | V3 frozen | 27.5 % (13.3–37.5) | 100 % | $2.44 |
| test, busy (G424 only: no interval) | O1 activity | 75.8 % | 100 % | $6.72 |
| | O3 moving | 58.3 % | 93.7 % | $5.17 |
| | O4 new actor | 43.3 % | 100 % | $3.84 |
| | O5 new or dwell | 50.8 % | 100 % | $4.50 |
| | C2 frozen | 35.0 % | 69.3 % | $3.10 |
| | V3 frozen | 95.8 % | 100 % | $8.49 |

**Notes on the oracles.**
- G339, reported separately, sits at the extreme: O1 120/120, O3 98 %, O4 86 %.
- **O3 is not safe for recall.** It loses 2–8 events per camera: talking, texting and carrying, which are activities with little displacement. So "motion of the actor" is a weaker oracle than "an activity is happening".
- **O4 loses 1 event out of 2,019.** An actor's appearance precedes almost every annotated activity.
- **Boundary artefacts:** 86 track starts in the first second of a later 5-minute file continue a same-class box from the previous file. They are excluded from O4, as the plan specified.

**Reachability, by the rule frozen in the plan:**
- **Quiet:** O3 ≤ 15 % on both splits (7.8 % and 10.8 %), so the target is reachable in principle.
- **Busy:** O3 > 50 % on both splits (80.9 % and 58.3 %), so a saving on busy cameras is **not reachable** with a motion gate.

## Trade-off curves

![windows sent vs events recalled](meva_ceiling_curves.png)

- **The curves cover thresholds 0.0005–0.016 for C2 and 0.001–0.032 for V3.** Thick lines are pooled, thin lines per camera, open circles the frozen points, and black markers the oracles.
- **On busy cameras, both gates trace almost the same curve.** C2 at a low threshold (0.0005) reaches V3's recall at a similar share sent. The scale problem can be traded for threshold, but not escaped.
- **On quiet cameras, V3 sits right of every oracle at full recall.** It pays for the extra windows with unannotated movement (see the audit).
- **The test-quiet C2 curve is not monotone.** A lower threshold means more activity, which resets the persistent-change heartbeat and can send fewer `still_change` windows. This is how C2 is built, not a bug in the replay.

## Error analysis

### Events lost by the frozen gates, classified by rule from the actors' boxes

The first rule that matches wins:
- **too_small:** even a fully moving box stays below the threshold.
- **still:** the actor never passes the O3 motion test.
- **other:** the actor is large enough and moving, but the event is still missed.

| Gate | Lost | too_small | still | other | no_box |
|---|---:|---:|---:|---:|---:|
| C2 @ 0.004 (all 11 cameras) | 564 | 520 | 15 | 29 | 0 |
| V3 @ 0.004 (all 11 cameras) | 38 | 14 (all G339) | 2 | 22 | 0 |

**Eye check [E], 20 of these events drawn at random, as the plan specified:**
- **10 "too_small" or "still":** the rule agrees in 10 of 10. They are distant people at 1080p, or a trunk closed at the image edge with little motion.
- **10 "other":** all large enough by the rule but missed.
  - 5 are distant people whose box is only just above the limit (the moving part of a person is a fraction of the box).
  - 3 are people inside the gym crowd, partly hidden.
  - 2 barely move: one is texting; one is a cyclist riding toward the camera, so the image changes little.
  - Over all 51 "other" events, 36 have a box under 3 times the threshold.
- **So "other" is mostly scale again, at the margin.** Crowd occlusion is the only distinct cause, and it appears only in the gym (G299).

### What V3 sends when nothing is annotated [E]

40 windows were drawn at random from the 139 that V3 sent with no annotated activity, then classified by eye from three frames each, with the moving-blob box drawn on the peak frame.

| Seen | Windows | Note |
|---|---:|---|
| person (unannotated) | 26 | walking or standing; 14 of the 40 windows are next to an annotated window, i.e. the same people before or after their activity |
| vehicle | 9 | often small, in the background |
| other real movement | 2 | garage door (G301) |
| lighting, vegetation, noise | 0 | one exposure jump (G419) happens together with a person, so it is counted as a person |
| nothing visible | 3 | G505, G509, G423: small blobs; possibly noise or something too small to see |
| annotated actor present (O2, by rule) | 0 | as expected, since boxes exist only during activities |

- **37 of 40 windows show real movement** (95 % interval 80–97 %). People alone account for 26 of 40 (50–78 %).
- **MEVA does not annotate plain walking or standing.** A gate that sees people will always "over-send" against these labels.

### Blind audit sheet for a teammate

- **The sheet:** [meva_audit_sheet.csv](meva_audit_sheet.csv) holds 80 items, shuffled.
  - The 40 windows above, plus 40 random V3-dropped windows from a pool of 613.
  - Per item: camera, clip, time span, and 3 local frames (`data/meva/audit/`, not committed).
  - Empty `label` and `notes` columns.
  - No decision, score or oracle value appears in it.
- **The key:** [meva_audit_key.json](meva_audit_key.json) says which items were sent; it also lists the label set.
- **What it tests:** whether a person who does not know the decisions sees the same thing I do, and whether the dropped windows really hold nothing.
- **The `_eye.jpg` and `_box.jpg` files in the same folder are my annotated copies.** Do not give them to the auditor.

## Independent check: NIST ActEV scorer

- **The tool:** `usnistgov/ActEV_Scorer` v0.5.8, cloned locally and not modified, run in its own environment with protocol `ActEV_SDL_V2`.
  - Its correctness rule: at least 1 s of overlap, or at least 50 % of a reference shorter than 1 s.
  - Its matching: one-to-one between references and detections, per activity type.
  - Its false alarms: time-based.
- **How our gates were scored:**
  - Reference: our KPF activities, 2,019 instances.
  - System output: for each of the 37 types, one detection per run of consecutive sent windows, as frozen. A second variant uses one detection per sent window; it is not in the plan and is labelled as such.
  - Script: `meva_actev.py`, output `meva_actev.json`.
- **Can it score a type-agnostic gate?** Yes, it runs and validates. But it measures instance detection, not gating.
  - In busy scenes, several same-type activities share one sent window. Only one of them can match the window's detection, and the scorer counts the rest as missed, although the gate sent them.
  - Result on all 11 cameras: V3 per run gets 1,728 missed against our 38; per window, 727.
  - So on busy scenes the scorer's Pmiss is not the gate's recall.
- **Where the alignment rule does not bite, the two agree** (the 6 quiet cameras, 101 references, one detection per sent window):

| Gate | Our lost events | Scorer missed | Difference explained by |
|---|---:|---:|---|
| C2 | 15 | 28 | All 15 of ours are among the scorer's misses, type by type. The 13 extra are entries/exits and vehicle starts that share a sent window with a same-type reference. |
| V3 | 0 | 14 | Our count of references that share their sent window with a same-type reference is 15 (8 entries, 5 exits, 1 vehicle start, 1 phone call). The scorer's 14 extra are 8 entries, 4 exits, 1 vehicle start and 1 left turn; that last one is probably its 1 s overlap rule at a window edge. |

- **nAUDC is not reported.** The SDL_V2 protocol in this scorer version has the computation commented out.
- **Pmiss at fixed time-based false-alarm rates** is in `meva_actev.json`. It is not used here because of the alignment issue above.

## Recommendation: what to build next, if anything

| Design | Matching oracle | Ceiling vs V3 (quiet test; G424; dev busy) [S] | Recall at the ceiling |
|---|---|---|---|
| better motion gate | O3 | $0.96 vs $2.44; $5.17 vs $8.49; $7.17 vs $7.75 | **94–100 %**: loses still activities |
| person/vehicle detector ("someone is there") | O2 ≈ O1 | $1.13 vs $2.44; $6.72 vs $8.49; $8.05 vs $7.75 | 100 % |
| **event and track (appears, or stays ≥ 30 s)** | **O4 / O5** | **$0.89 vs $2.44; $3.84–4.50 vs $8.49; $6.58–6.85 vs $7.75** | **100 %** (1 of 2,019 lost) |

**Build the event-and-track trigger next, if the busy-camera case matters.** It is the only design whose ceiling is clearly below V3 on busy scenes and that keeps recall.

**Read the ceiling with three caveats:**
- **It is optimistic.** A real tracker also fires on unannotated people: 26 of 40 sampled "empty" windows had one. A detector at 1080p will also miss some people 34–52 px tall.
- **It does not change the conclusion for busy cameras.** Even at the ceiling, a busy camera costs $3.8–6.9 per camera-hour [S], against $1.6 for the operator [A].
- **On quiet cameras, V3 is already close to what a "something moves" gate can do.** The rest is label definition.

**So the trigger decides cost only on quiet cameras.** On busy cameras the levers are the cost per window (fewer or smaller images, to be validated with a paid run later) and mode A, where the model looks only when an alarm already exists.

**What would confirm this, for free:** a teammate labels the blind audit sheet. If the dropped windows hold people or vehicles too, V3 is not near the ceiling, and the conclusion on quiet cameras changes.

## Limits and disclosures

- **Small samples.** The analysis covers 11 cameras, 20 min each, daytime only. There is one counted busy test camera (G424), so its cell has no interval. The bootstrap with 3 cameras per cell gives coarse intervals.
- **The geometry oracles see annotated actors only** (measured: 0 box-frames outside activities). O4 and O5 are therefore lower bounds on what a real event trigger would send.
- **C2 numbers here come from the 384 px cache, area-resized to 192 px.** They differ slightly from the full decode in `MEVA_THRESHOLD.md`: G421 35 vs 33 windows sent, G424 42 vs 43. V3 numbers match exactly (16, 38, 45, 115).
- **G423's stream is just over 20 min**, so it has 121 windows.
- **The eye checks are mine,** on 40 sent windows and 20 lost events. The blind sheet exists so that someone else can check them.
- **The per-window scorer variant was added beyond the plan** and is labelled as such.

## Files

- **Scripts:** `meva_ceiling.py` (oracles, curves, bootstrap, classification; `audit` writes the frames and the sheet) and `meva_actev.py` (the NIST scorer check).
- **Outputs:** `meva_ceiling.json`, `meva_ceiling_curves.png`, `meva_ceiling_eye.json` (my eye labels, per item), `meva_audit_sheet.csv`, `meva_audit_key.json` and `meva_actev.json`.
- **Rerun:** `.venv/bin/python experiments/cv_filter/meva_cache.py test` (local cache), then `meva_ceiling.py`, then `meva_ceiling.py audit`, then `meva_actev.py <scorer clone> <scorer python>`.
