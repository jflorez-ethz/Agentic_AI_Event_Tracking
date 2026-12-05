# What the frozen trigger sends to the eye on MEVA (27 November 2026)

Offline: no model call, nothing sent anywhere. The MEVA footage and annotations (Kitware Inc. and IARPA, CC BY 4.0, see [data/meva/LICENSE_NOTE.md](../../data/meva/LICENSE_NOTE.md)) stay local. This file and `meva_results.json` hold counts, scores and annotation spans only, no frames.

**Labels.** [M] measured on this machine. [S] simulated on traces: our measured eye cost per window, applied to the windows the trigger would send. [A] assumption.

## Setup

**Footage.**
- 6 cameras × 20 continuous minutes = 2 h, 1920×1080 or 1920×1072 at 30 fps, H.264.
- Chosen by the rule in [meva_selection.json](meva_selection.json), committed in `d40123f` before any download.
  - Strata come from annotations only: quiet = annotated activity covers < 10 % of the time; busy = ≥ 50 %.
  - The draw is seeded, with distinct cameras and distinct camera sets (no two views of the same scene).
- **Deviation I announced wrongly.** After the camera-set amendment I said G508 would replace G330. The committed rule actually draws **G423**. My prediction came from an ad-hoc reproduction that drew random numbers in a different order; the rule's result was kept, not hand-picked.

**Truth.** The official evaluation-level activity annotations (`meva-data-repo`, `annotation/DIVA-phase-2/MEVA/kitware`): every instance of the 37 activity types in each clip. There are 1,400 annotated events in the 2 h.
- There is no "object left unattended" activity. `person_puts_down_object` and `person_picks_up_object` are the closest object events (344 in total).

**Trigger.** The code is `activity_filter.py` at commit `0be4336`, unchanged, with the C2 frozen parameters (`motion_threshold` 0.004, `post_windows` 0, everything else default). **No retuning on MEVA.**
- **T2** = these parameters.
- **T1** = the same, with the persistent-change check off (`change_threshold` = ∞).
- Each camera's 4 files are processed as one continuous stream (one background model). Windows are 10 s.

**Lost event.** Every 10 s window that overlaps the event's annotated span is dropped.

**Cost per camera-hour [S].**
- Share of windows sent × 360 windows per hour × $0.0246 per window. The $0.0246 is the measured average first-look cost on the CAVIAR dev runs, at the launch rate.
- The eye bills per image, not per pixel, so the 1080p input does not change this rate [M, `image_input_study/STEP1.md`].
- The comparison is the operator at **$1.6 per camera-hour [A]**, from `master_analysis.md` ($25/h, 16 screens).

**Script.** `.venv/bin/python experiments/cv_filter/meva_run.py` writes `meva_results.json`.

**Run notes.**
- The AVI files carry no per-frame timestamps, so frame times are index ÷ 30 fps [M]. Every file decoded all 9,000 frames.
- The first run crashed on camera 5 because one annotation file sits in a different hour folder than its name suggests. After fixing the lookup, all six cameras were rerun. The first four gave identical counts.

## Results

### Per camera

| Stratum | Camera (site) | Annotated events | T1: windows sent | T1: events lost | T2: windows sent | T2: events lost | T2: object events lost | Sent only by the persistent-change check | Eye cost per camera-hour, T2 [S] | Compute per camera-hour, wall / CPU [M] |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| quiet | G301 (hospital) | 10 | 12/120 (10 %) | 4 | 13/120 (11 %) | **0** | — | 1 | $0.96 | 183 s / 695 s |
| quiet | G509 (bus) | 7 | 10/120 (8 %) | 1 | 12/120 (10 %) | **0** | — | 3 | $0.89 | 212 s / 786 s |
| quiet | G505 (bus) | 15 | 4/120 (3 %) | 15 | 8/120 (7 %) | **12** (all vehicle turns) | — | 4 | $0.59 | 197 s / 789 s |
| busy | G299 (school) | 815 | 81/120 (68 %) | 115 | 89/120 (74 %) | **72** | 25/325 | 8 | $6.57 | 205 s / 799 s |
| busy | G341 (hospital) | 339 | 27/120 (23 %) | 221 | 43/120 (36 %) | **138** | 11/19 | 16 | $3.18 | 232 s / 869 s |
| busy | G423 (school) | 214 | 16/121 (13 %) | 161 | 26/121 (21 %) | **136** | — | 10 | $1.90 | 192 s / 820 s |

### Per scene type

| Scene | Windows sent, T1 | Windows sent, T2 | Events lost, T1 | Events lost, T2 | Object events lost, T2 | Eye cost per camera-hour, T2 [S] | vs operator $1.6 [A] |
|---|---:|---:|---:|---:|---:|---:|---:|
| Quiet (3 cameras, 1 h) | 26/360 = **7.2 %** | 33/360 = **9.2 %** | 20/32 | **12/32** | 0/0 | **$0.81** | about half |
| Busy (3 cameras, 1 h) | 124/361 = 34.3 % | 158/361 = **43.8 %** | 497/1,368 | **346/1,368** | **36/344** | **$3.88** | about 2.4× |
| Every window (T0), for reference | 100 % | 100 % | 0 | 0 | 0 | $8.86 | about 5.5× |

**On quiet cameras the eye sees 9 % of windows, on busy cameras 44 %; 358 of the 1,400 annotated events are lost (12 quiet, 346 busy), including 36 of the 344 object put-down and pick-up events.**

What the numbers show:
- **The persistent-change check (T2) earns its windows.** It adds 41 windows (7 quiet, 34 busy) and recovers 159 events (20 → 12 quiet, 497 → 346 busy), including 8 object events.
- **The losses come from scale, not from the scene.** The windows over lost events score just below the threshold: highest 0.0039 against 0.004. The lost events are short (median 1.6–3.6 s). The threshold is a share of the image, set on 384×288 CAVIAR scenes, where people fill a much larger part of the frame than in these wide 1080p views. This is a finding about transfer, not a retune. Changing the threshold would be a new, frozen-first experiment on development cameras only.
- **Compute [M].** About 200 s of wall time and about 790 CPU-s per camera-hour at 1080p on this laptop (i7-1355U), roughly 0.22 of a core. About 71 % of it is FFmpeg decoding.

**Limits.**
- One seeded draw, 6 cameras, daytime only (MEVA has no night footage).
- The annotations cover 37 activity types, not every movement. "Lost" means the trigger dropped every window of an annotated activity, not that an alert was missed: we did not run the eye.
- Many lost types (talking, texting, sitting down) are routine. The watch-list-relevant losses are the object events (36) and the 167 entries and exits lost on the busy cameras, which matter for "presence out of place".
