# A scale-aware threshold for the T2 trigger (27 November 2026)

Offline: no model call, nothing sent. The MEVA footage (Kitware Inc. and IARPA, CC BY 4.0) stays local. Committed files hold counts and scores only, no frames.

**Labels.** [M] measured on this machine. [S] simulated on traces ($0.0246 per window sent, the measured CAVIAR first-look average at the launch rate). [A] assumption (operator $1.6 per camera-hour, from `master_analysis.md`).

**Verdict: not kept.** The frozen variant meets the three safety criteria on test: 0 object events lost, 0 entries/exits lost, and CAVIAR unchanged. It fails the cost criterion: **27.5 % of quiet windows sent, against ≤ 15 %**. It also sends 96 % of busy windows, so it saves almost nothing on busy cameras.

## What was frozen, and when

| Commit | What |
|---|---|
| `a6e757c` | Rules, before any tuning or download: dev/test split by camera set, criteria S1–S4, the test shortlist ([meva_threshold_rules.json](meva_threshold_rules.json)). |
| `2adfe8d` | [Correction 1](meva_threshold_correction_1.json), before tuning. G339's background shows the Brush Creek transit building, the subject of development camera G341. So G339 is reported separately as possibly contaminated and does not count. |
| `efc4736` | The choice, from development results only ([meva_threshold_frozen.json](meva_threshold_frozen.json)), with the per-cell option in `activity_filter.py` (default `grid=1`; the C2 decisions on all 16 CAVIAR runs are identical). |

**Two corrections on counts.**
- The counted test set holds 43 entries/exits, not the 52 I gave you earlier; that figure came from a rough regex count. The replay counts one per annotated activity.
- It holds 16 object events, below the 50-event mark in the rules, so S1 is reported as a count.

## Variants tried on the development cameras

Development data: 6 MEVA cameras (2 h) and the 9 CAVIAR dev videos. Signals were computed from a local cache of 384 px grey frames; the cache reproduces the committed baseline closely (quiet 9.2 % sent, 37 vs 36 object events lost).

| Variant | Best setting | Quiet sent | Busy sent | Object events lost | Entries/exits lost | CAVIAR dev lost | Meets S1–S4 on dev |
|---|---|---:|---:|---:|---:|---:|---|
| V0: C2 frozen (whole-image share, 192 px) | 0.004 | 9.2 % | 43.5 % | 37/344 | 173/309 | 0 | no (S1, S2) |
| V1: whole-image share at 384 px | 0.0005 | 19.2 % | 84.8 % | 8/344 | 6/309 | 0 | no (S1 2.3 %, S3) |
| V2: largest cell share, 3×3 or 4×4, 192 px | 4×4 @ 0.004 | 13.6 % | 74.0 % | 11/344 | 50/309 | 0 | no (S1, S2) |
| **V3: largest cell share, 4×4, 384 px** | **0.004** | **20.6 %** | **87.5 %** | **6/344** | **2/309** | **0** | **no (S3 only)** |
| V4: V3 + per-cell noise baseline (k × median over a 30 or 60 s calibration) | k 2, 60 s | 25.3 % | 88.9 % | 6/344 | 1/309 | 0 | no (S3) |

All thresholds tried are in `meva_tune.json` and `meva_tune_noise.json`.
- **No variant met all four criteria on development.** The rule written into the freeze file was: safety first (S1, S2, S4), then the lowest quiet share. That picks V3 @ 0.004.
- **The noise baseline did not help.** The calibration windows count as sent, and the extra quiet windows were not noise.
- **The extra quiet windows are mostly real, unannotated movement.** In one frame a car drives across the background; in another a garage door moves. The stairwell windows show nothing visible, so light or wind is likely there. These were checked by eye on 4 frames.
- **The freeze file predicted S3 would fail on test.** It did.

## Test: run once, with the frozen choice

### Per camera

| Stratum | Camera | Counted | Annotated events | Windows sent, C2 frozen | Windows sent, V3 | Events lost, C2 | Events lost, V3 | Object events lost, C2 / V3 | Entries/exits lost, C2 / V3 | Eye cost per camera-hour, V3 [S] | Compute per camera-hour, V3, wall / CPU [M] |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| quiet | G326 (admin) | yes | 21 | 14/120 | 16/120 (13 %) | 0 | **0** | 0/0 · 0/0 | 0/12 · 0/12 | $1.18 | 236 s / 1,160 s |
| quiet | G419 (school) | yes | 22 | 33/120 | 38/120 (32 %) | 1 (bicycle) | **0** | 0/0 · 0/0 | 0/9 · 0/9 | $2.81 | 244 s / 1,210 s |
| quiet | G421 (school) | yes | 26 | 33/120 | 45/120 (38 %) | 4 | **0** | 1/2 · 0/2 | 1/15 · 0/15 | $3.32 | 260 s / 1,279 s |
| busy | G424 (school) | yes | 127 | 43/120 | 115/120 (96 %) | 39 | **0** | 6/14 · 0/14 | 6/7 · 0/7 | $8.49 | 262 s / 1,188 s |
| busy | G339 (school) | **no: possibly contaminated** | 423 | 49/120 | 104/120 (87 %) | 151 | 26 | 13/36 · 0/36 | 41/92 · 12/92 | $7.68 | 246 s / 1,086 s |

### Counted test cameras, by scene

| Scene | Windows sent, C2 frozen | Windows sent, V3 | Events lost, C2 | Events lost, V3 | Eye cost per camera-hour, C2 → V3 [S] | vs operator $1.6 [A] |
|---|---:|---:|---:|---:|---:|---:|
| Quiet (3 cameras, 1 h) | 80/360 = 22.2 % | 99/360 = **27.5 %** | 5/69 | **0/69** | $1.97 → **$2.44** | about 1.5× |
| Busy (G424, 20 min) | 43/120 = 35.8 % | 115/120 = **95.8 %** | 39/127 | **0/127** | $3.17 → **$8.49** | about 5.3× |

### CAVIAR, all 16 frozen KPI runs, with V3

- No reference event lost, no first-look evidence lost, none delayed, on dev (8 incidents) and held-out (5).
- **0 of 77 windows removed.** V3 sends every CAVIAR window. The C2 trigger removed 6, about 3 % of the cost.
- Compute [M]: about 100 s wall and 610 CPU-s per hour of 384×288 video.

### Criteria on the counted test set

| Criterion | Result | Met |
|---|---|---|
| S1: object events lost ≤ 2 % | 0 of 16 (95 % interval 0–21 %, small n) | yes |
| S2: entries/exits lost ≤ 5 % | 0 of 43 | yes |
| S3: quiet windows sent ≤ 15 % | 27.5 % | **no** |
| S4: CAVIAR, no reference event lost | 0 lost, 0 first-look evidence lost | yes |

**On quiet test cameras V3 sends 27.5 % of windows, on the busy one 96 %; 0 annotated events are lost on the counted cameras (26 of 423 on G339, which is reported separately). The C2 trigger sends 22.2 % and 35.8 % but loses 44 of 196.**

**What this shows.**
- **A pure motion gate on these scenes trades recall for cost along one curve.** Making it see small, distant people (384 px, per-cell scores) recovers every annotated event, but it then sends almost every busy window and a quarter of quiet ones.
- **Even the old C2 trigger sends 22 % on these quiet test cameras**, against 9 % on the development quiet cameras. The quiet stratum, defined by annotation coverage, is livelier than its name suggests.
- **Savings come only from genuinely empty scenes** (G326: 13 %). That fits the business case in `master_analysis.md`: the trigger pays on quiet cameras, not on busy ones.
- **Compute [M]:** about 250 s wall and 1,190 CPU-s per camera-hour at 1080p with 384 px analysis, about a third of a core.

**Limits.**
- Five test cameras, one counted busy camera (20 min), daytime only.
- The annotations cover 37 activity types. "Lost" means every window of an annotated activity was dropped. We did not run the eye.
- The tuning cache and the test run decode the same way (FFmpeg area scaling to 384 px), but the dev numbers come from the cache and the test numbers from the full decode path.

Script: `.venv/bin/python experiments/cv_filter/meva_threshold_test.py` writes `meva_threshold_test.json`.
