# General evaluation of version 1: results

3 December 2026. Frozen system `v1-gel` (commit `83f835a`). Christian ran the send; results were computed on the same commit (`047d548`). Nothing in the system was changed after reading the results.
Sources: `general_eval_report.md`, `general_eval_results.json`. Failure analysis: `general_eval_analysis.json` (`general_eval_analysis.py`, no model call). Criteria fixed in advance: ARCHITECTURE.md 15.6 and 15.7. French version: `GENERAL_EVAL_RESULTS.fr.md`.

## Summary

1. **Person down: success.** 58 of 60 flagged within the deadline (96.7 %, interval 91.7–100 %), with a median delay of 6.5 s, on cameras the system had never seen.
2. **Fight: failure.** 43 of 60 (71.7 %, interval 60–83 %). Mostly because Gemini reports "a person on the ground" instead of a fight, or because the fight happens between the three instants shown on the board.
3. **Cost on quiet cameras: success.** 0.63 USD per camera-hour at 2027 prices, review included, against 1.56 USD for an operator. False alerts: 0.93 per hour, undetermined (threshold: 2).
4. **Not evaluated:** abandoned object (only 1 case) and intrusion (demo only). Busy camera: only one (G424), so undetermined.
5. **Solid technically:** 1,230 calls, 1.91 USD spent, 0 crashes, 3 answers out of 1,230 over 15 s.

## 1. Verdicts by class and by source

Recall = share of events flagged within the deadline of their class (fight 30 s, person down 60 s). The delay runs from the annotated start of the event to the incident reaching the registry (Gemini's answer included, display not included).

| Class | Source | Events | Flagged in time | Share | 95 % interval | Median delay | Worst delay | Verdict |
|---|---|---:|---:|---:|---|---:|---:|---|
| **Person down** | all | 60 | 58 | 96.7 % | 91.7–100 % | 6.5 s | 12.4 s | **success** |
| | Le2i | 49 | 48 | 98.0 % | 93.9–100 % | 6.2 s | 11.6 s | |
| | CHAD | 11 | 10 | 90.9 % | 72.7–100 % | 7.4 s | 12.4 s | |
| | UCF-Crime (outside quota, reported apart) | 36 | 28 | 77.8 % | — | — | — | not counted |
| **Fight** | all | 60 | 43 | 71.7 % | 60.0–83.3 % | 12.3 s | 28.4 s | **failure** |
| | UCF-Crime Fighting | 24 | 18 | 75.0 % | 58.3–91.7 % | 9.1 s | 23.3 s | |
| | UCF-Crime Assault | 24 | 18 | 75.0 % | 58.3–91.7 % | 14.1 s | 28.4 s | |
| | CHAD | 12 | 7 | 58.3 % | 33.3–83.3 % | 12.5 s | 15.2 s | |
| Abandoned object | ABODA | 1 | 0 | — | — | — | — | not evaluated (fewer than 5 cases) |
| Intrusion | — | — | — | — | — | — | — | not evaluated (G509 demo only) |
| Fire | — | — | — | — | — | — | — | not covered |

Verdict rule (15.7): success if the share reaches 90 % and the lower bound 75 %; failure if the upper bound is below 90 %; otherwise undetermined.

## 2. False alerts and cost (normal base)

Videos without incidents, end to end. Cost: tokens actually billed. Review counts 20 s of operator time per alert, at 25 USD per hour.

| Stratum | Duration | False alerts | Per hour | Verdict (≤ 2/h) | Cost 2026 | Cost 2027 without review | Cost 2027 with review | Verdict (< 1.56 USD/h) |
|---|---:|---:|---:|---|---:|---:|---:|---|
| Quiet: MEVA G300, G328, G331, G638, G326; UCF normal videos; CHAD normal videos | 2.15 h | 2 | 0.93 (0–2.64) | undetermined | 0.25 USD/h | 0.50 USD/h | **0.63 USD/h** (0.43–1.01) | **success** |
| Busy: MEVA G424 | 0.33 h | 1 | 3.0 | undetermined (one camera) | 0.50 USD/h | 1.00 USD/h | 1.41 USD/h | undetermined |

The 3 false alerts: a "fight" on G300 (two people behind branches), a "fight" on G424 (two people near a car) and a "person down" in a normal UCF video. They were not reviewed by eye.

**Actual spend:** 1.91 USD for 1,230 calls (0.0016 USD per call), against 6.99 USD guaranteed and a 12 USD ceiling. The pilot cost 0.23 USD.

**Technical:** 1,229 valid answers. One answer was cut off: Gemini's reasoning used up the 1,024-token output cap (G331). 3 answers arrived after 15 s (G424, from 15.5 to 26.5 s). 4 windows not judged, 0 crashes. Response time: median 3.1 s, p99 7.1 s.

## 3. Why 17 fights were missed

Boards and Gemini answers were checked one by one. No fix is made to version 1.

| Cause | Count | Videos | What the board shows |
|---|---:|---|---|
| **Classified PERSON_DOWN instead of FIGHT** | 6 | Fighting031, Assault028, Assault038; Fighting019, Assault007, Assault027 | Gemini describes the victim on the ground, not the blows. A "person down" alert is raised in time at the right place. In the last three, FIGHT also comes, but after 30 s. |
| **Alert too late** | 3 | Fighting015 (+4.0 s), Fighting035 (+3.0 s), Assault004 (+1.5 s) | The fight is recognised in the next window, a few seconds past the 30 s limit. Fight starts annotated by AI are accurate to about ±4 s. |
| **Visible but not recognised: the action falls between the 3 instants of the board** | 6 | CHAD 1_083_1, 4_099_1, 2_077_1, 1_081_1, 3_096_1; UCF Fighting012 | The CHAD fights are staged and last 3 to 7 s: the board shows the before or the after (people running, two people standing close). Fighting012 is filmed through a glass door. |
| **Too small or too dark** | 1 | Assault017 | Night, black and white, figures a few pixels tall. |
| **Outside the windows sent by V3** | 0 | — | The local filter closed no fight window. |
| **Other: error in our cutting tool** | 1 | Fighting024 | The cut lasts 5 s instead of 120 s (malformed source video stream): the system never saw the annotated fight. |

**For information (the verdict stays "failure"):**
- without the cutting error: 43 of 59 (72.9 %);
- counting any alert raised in time, whatever its class: 49 of 60 (81.7 %).

Both figures remain below 90 %.

**The 2 missed falls:**
- **Le2i Coffee_room_02, video (50)**: the original annotation says "fall from frame 1 to frame 1", a fall of zero length. On the boards checked, the person stays standing, and Gemini described them standing in all 6 windows. Most likely a video without a fall, wrongly annotated. The same annotation on video (52) does cover a real fall, which the system flagged. Without this case: 58 of 59.
- **CHAD 2_071_1**: the person on the ground does not appear in any image of the board. The zooms follow a passing car; the person may be hidden behind the parked cars. The class of this segment comes from the AI annotation.

## 4. The 136 incidents that match no event

On the recall cuts, 136 incidents match no event of the ground truth. They do not count as false alerts, which are measured on the normal base. All 136 were sorted automatically; a sample of 30, drawn with seed 20261208, was checked by eye:

| Category | All 136 | Sample of 30 |
|---|---:|---:|
| Zoom and whole-image (V) duplicate: the same finding on both | 112 | 22 |
| Same event flagged a second time (other anchor, or after a 60 s pause) | 9 | 2 |
| Real annotated event, but of another class or outside the quota (for example a fall during a fight) | 11 | 5 |
| No annotated event at this place | 4 | 1 |

The 6 incidents that overlap no annotated event (the 4 above and one zoom/V pair), checked by eye:
- 3 are real events that were not annotated: a real fight in the faulty Fighting024 cut, and two people still on the ground after the fight (Fighting019, Fighting031);
- 2 are ambiguous: a zoom/V pair in Fighting046, commotion in the smoke after the attack;
- 1 is a true false alert: Fighting040.

One case from the third category adds to these: in ABODA video5, a gesture between two people was taken for a fight.

**Bottom line:** 97 to 98.5 % of these incidents concern a real scene. Only 2 to 4 of 136 (1.5 to 3 %) are true false alerts. In the sample, 29 of 30 concern a real event.

**Operator load.** Over the 2.0 h of cuts, 265 alerts were raised for 168 annotated events, i.e. 1.6 cards per event. The 136 extra cards represent about 45 minutes of review at 20 s each, i.e. about 16 s more per real event. Zoom/V duplicates make up 82 % of them. On the normal base, no duplicate appeared: the false alert count is not inflated by them.

## 5. Limitations, stated honestly

- **Version 1 only looks for 4 incident types**: intrusion, person down, fight, abandoned object. Fire, theft, vandalism, weapons, accidents and the rest are not covered. Adding them is a version 2, to be evaluated on the matching UCF-Crime categories, never used so far.
- **Le2i only measures Gemini's judgement.** The clips last about 12 s, the fall is staged in front of the camera, and almost every window is sent. Neither the local filter nor realism is tested there.
- **Abandoned object and intrusion are not evaluated**: only one eligible object in ABODA; intrusion is shown only in the G509 demo.
- **Zoom and whole-image duplicate incidents**: they follow the written rules (ARCHITECTURE.md 5.1) and were kept at the freeze. They add to the review load (section 4).
- **Annotations completed by Claude**, which also helped design the system. Christian checked them on 10 videos and agreed on 9. UCF fight starts are accurate to about ±4 s.
- **Public datasets possibly seen by Gemini during training** (UCF-Crime, Le2i, CHAD, ABODA, MEVA): no source is certainly unknown to the model.
- **Only one busy camera (G424)**: 20 minutes, one alert, no interval. Cost and false alerts on busy cameras remain undetermined.
- **Errors on our side**, with no effect on the verdicts: one faulty cut (Fighting024) and one doubtful Le2i annotation (video 50).
- **Delay measured to the registry, not to the screen**: the operator screen does not exist yet.

## 6. Lines ready for the video

1. "Out of 60 falls filmed by cameras the system had never seen, it flagged 58 within a minute, in 6 seconds at the median."
2. "On a quiet camera, it would cost about 63 cents an hour in 2027, review included, against 1.56 dollars for a human operator."
3. "Fights, on the other hand, fail: 43 out of 60. Often the model sees the victim on the ground rather than the blows, or the fight happens between the three frames it looks at."
4. "We wrote our criteria before seeing the results, and we report this failure just as we report the success."
