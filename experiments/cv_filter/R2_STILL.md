# R2: its own stillness signal (30 November 2026, two rounds)

Offline: no model call, nothing sent. MEVA frames stay in `data/meva/` (gitignored). Development cameras only; the test cameras were not opened.

**Labels.** [M] measured on this machine. [E] checked by eye, not blind. [B] beyond the frozen plan.

**Plan frozen before any run:** [r2_still_plan.json](r2_still_plan.json), commit `aec15c1`.

## Second round: fixes, chance test, decision

**Plan frozen before any run:** [r2_still_plan_2.json](r2_still_plan_2.json), commit `9038782`.
**Results:** [r2_still_2.json](r2_still_2.json); eye check in [r2_still_2_eye.json](r2_still_2_eye.json).

### Answer

1. **R2 does not beat chance on any busy development camera with the frozen variants. It therefore no longer alerts directly on these cameras.**
   - Every development camera is in **triage mode**: R2 pieces go to a queue, with their cells and window, for the local triage stage (I9) to confirm.
   - R2 opens no incident there, and R1 (intrusion) still alerts.
   - A camera without a measured `r2_mode` defaults to triage.
   - The criterion has two parts, both fixed in advance:
     - (a) the real recall is above the 97.5th percentile of 43 recalls with the truth shifted by 5–12 min;
     - (b) in a cluster bootstrap, the lower 95 % bound of (real − shifted) is at least 0.10.
   - Only G423 passes, with 2 of the 12 variants (memory 300 s, threshold 0.004), on 13 truths. No variant passes on G299 or G341. On G299, the real recall is **below** the shifted recall for 9 of the 12 variants.
2. **The two fixes work as built [M]:**
   - **Light guard.** A uniform light step reports nothing, and 14 separate still people are no longer erased (tests).
     - On the development cameras it fires 0–3 times in 20 min (G299 3, G341 1).
     - The first round's guard fired on 24 % of G299's samples.
     - At the frozen relearn rate, one light step can fire it twice: 10 s blind instead of 5.
   - **Merge.** Candidates are split into pieces of at most 4 cells, and a piece merges only if it overlaps the incident's fixed anchor.
     - No incident grows: the largest has 4 cells.
     - On G299 at the chosen variant, 31 reported windows give 34 incidents (first round: 33 windows, 6 incidents).
3. **Once the guard stops erasing them, R2 reports far more on busy cameras.**
   - Operator load in reported windows (onsets) is 49–105 per camera-hour on busy cameras, against a limit of 30, and 5–47 on quiet cameras, against a limit of 10.
   - No variant meets both limits. So the plan's last fallback chose the variant with the fewest busy reports: **memory 60 s, cell threshold 0.016, dwell 30 s**, now the code's default.
   - At that variant, the busy cameras would add 57 incidents per camera-hour, or 84 queue items for triage.
4. **Most reports are false, by eye [E].** Of 20 unexplained incidents (drawn from 24):
   - 14 show nothing visible: grass, trees, railings, empty floor;
   - 3 are ghosts: people walked through, and the empty place is reported;
   - 2 are stopped cars and 1 is two people standing at a table.
   - That is **17 of 20 false**.
5. **Fall proxy.** MEVA has no fall and no lying person: the 35 activity types in the local annotations include none.
   - `person_sits_down` is the only stillness proxy: a person goes down and stays.
   - At the chosen variant it is reported in 15 of 38 eligible sit-downs on G299 (chance 0.41) and 2 of 9 on G341 (chance 0.20). **It is not better than chance either.**
   - `person_picks_up_object` is a short bend followed by movement, not stillness. It belongs to the triage stage, not to R2.

### The 12 variants (development cameras)

Read the busy-camera columns as real recall / mean shifted recall, then the lower bound of the bootstrap difference in brackets.

| Memory | Threshold | Dwell | Reported windows/h, quiet | Reported windows/h, busy | G299 | G341 | G423 |
|---:|---:|---:|---:|---:|---|---|---|
| 60 s | 0.004 | 15 s | 8 | 105 | 0.51 / 0.71 [−0.28] | 0.84 / 0.73 [−0.02] | 0.54 / 0.41 [−0.34] |
| 60 s | 0.004 | 30 s | 7 | 68 | 0.48 / 0.71 [−0.30] | 0.84 / 0.66 [+0.05] | 0.46 / 0.34 [−0.25] |
| 60 s | 0.016 | 15 s | 6 | 84 | 0.52 / 0.67 [−0.22] | 0.50 / 0.33 [−0.06] | 0.54 / 0.32 [−0.15] |
| **60 s** | **0.016** | **30 s** | **5** | **49** | **0.45 / 0.52 [−0.15]** | **0.42 / 0.27 [−0.09]** | **0.46 / 0.21 [−0.02]** |
| 120 s | 0.004 | 15 s | 32 | 101 | 0.42 / 0.58 [−0.23] | 0.74 / 0.74 [−0.15] | 0.92 / 0.65 [+0.02] |
| 120 s | 0.004 | 30 s | 27 | 72 | 0.41 / 0.53 [−0.20] | 0.84 / 0.73 [−0.02] | 0.54 / 0.45 [−0.28] |
| 120 s | 0.016 | 15 s | 21 | 93 | 0.60 / 0.67 [−0.14] | 0.74 / 0.59 [−0.03] | 0.62 / 0.40 [−0.11] |
| 120 s | 0.016 | 30 s | 16 | 64 | 0.60 / 0.53 [+0.02] | 0.53 / 0.54 [−0.25] | 0.54 / 0.31 [−0.04] |
| 300 s | 0.004 | 15 s | 47 | 105 | 0.39 / 0.33 [−0.01] | 0.34 / 0.46 [−0.27] | 1.00 / 0.65 [+0.19] passes |
| 300 s | 0.004 | 30 s | 41 | 69 | 0.40 / 0.30 [+0.03] | 0.32 / 0.48 [−0.30] | 0.85 / 0.48 [+0.12] passes |
| 300 s | 0.016 | 15 s | 44 | 96 | 0.34 / 0.45 [−0.19] | 0.71 / 0.57 [−0.05] | 0.62 / 0.40 [−0.11] |
| 300 s | 0.016 | 30 s | 42 | 77 | 0.40 / 0.41 [−0.08] | 0.63 / 0.57 [−0.15] | 0.54 / 0.31 [−0.04] |

- **Quiet cameras** have 2 annotated still persons in all, on G301. Below 5 truths a camera cannot pass the test, so R2 is not validated on quiet scenes either.
- **G301 at the chosen variant** reports neither of its 2 persons. The first round's variant reported both.
- **The plan's decision rule** puts G509 and G505 in triage too: they have no truth, but 4 and 2 unexplained incidents per 20 min, above 3 per hour.

### Why R2 fails on busy scenes [B]

Onsets on the cells of annotated still-person runs (`r2_still_2.py ghost`, beyond the plan):

| Camera | Person runs | Onsets in the 60 s before the person stops | While the person is still | In the 60 s after the person leaves |
|---|---:|---:|---:|---:|
| G299 | 159 | 92 | 139 | 63 |
| G341 | 30 | 4 | 11 | 14 |
| G423 | 13 | 2 | 4 | 2 |

- **Onsets are not tied to annotated people's stillness.** On G299 they fall before, during and after the runs alike. On G341, more come after people leave than while they are still.
- **This matches the eye check:** ghosts, plus "still" foreground on grass, trees and floor that a 60 s background picks up.
- **The likely limit is the method itself, not a parameter.**
  - Background subtraction cannot tell a person who stopped from the place a person just left.
  - In a crowd, standing people move enough for the motion guard to cut them up.
- **Next options**, each needing a new frozen plan:
  - check whether a still region adds edges or removes them (an object or person adds edges; a ghost removes them);
  - use a person detector on the reported cells only;
  - or leave the judgement to the triage model (I9), which is now R2's role on these cameras.

### What remains unmeasured

- **Falls:** none in MEVA. The sit-down proxy is not better than chance.
- **Quiet scenes:** too few truths (2).
- **Not covered at all:** night, and the test cameras.
- **CAVIAR** is still too short for the dwell.

### Files

- **Code:**
  - `src/security_augmented/stillness.py`: light guard, onsets, NaN reset.
  - `src/security_augmented/incidents.py`: split, anchor merge, triage mode and queue.
  - `experiments/cv_filter/zones/G301.json`: `r2_mode` set to triage.
- **Scripts:** `r2_still_2.py` (main; `eye`; `ghost`).
- **Outputs:** `r2_still_2.json`, `r2_still_2_ghost.json` [B], `r2_still_2_eye.json`.
- **Frames:** `data/meva/audit/r2b/` (local).

## First round (superseded)

The figures below come from commit `33a10e4`, with the 12-cell global guard and the merge by neighbouring cells. `r2_still.py` no longer reproduces them with the current code. The first round's busy-camera recall was mostly chance (see its chance table).

### First round: answer in five points

1. **The 13 s was not a unit error.**
   - `mog2_history_s = 120` does become 600 samples at 200 ms, as intended.
   - With MOG2's default learning rate (1/history), a new value joins the background as soon as the old one's weight drops below `backgroundRatio` (0.9).
   - So a still object stays foreground for history × ln(1/0.9) = 0.105 × history: 12.6 s predicted, 13.4 s measured [M].
   - "History" is not the time an object stays visible.
2. **R2 now has its own signal**, [stillness.py](../../src/security_augmented/stillness.py).
   - It uses a MOG2 whose learning rate is set from the wanted memory in real seconds, a motion guard, and a per-cell dwell read over the whole window.
   - V3 is unchanged: `i1_check.py` passes.
   - The person who walks in and stops is now an incident; its test passes without the xfail marker.
3. **Frozen rule's choice:** memory 60 s, cell threshold 0.004, dwell 15 s.
   - All 12 variants meet the rate limits, and this one has the highest recall.
   - It is not the 120 s suggested beforehand: longer memories lose recall on busy cameras (point 5).
4. **Quiet development cameras** (3 cameras, 1 h in all):
   - 5 incidents/h, of which 2/h are false by eye [E].
   - Both annotated still persons were reported, with 0 by chance [M].
   - There is no placed object on these cameras, so object recall is **not measured** on quiet scenes.
5. **Busy development cameras: the recall cannot be told from chance.**
   - G299 (gym): 206 of 242 truths are hit, but 127–197 are still hit when the truth times are shifted by 5–12 min [B].
   - G341: 29 of 38 hit, against 23–29 shifted.
   - Two causes:
     - **The global guard erases what R2 looks for.** It resets every run when more than 12 cells are still at once. That happens on 24 % of G299's samples at 60 s memory and on 63–65 % of G299's and G341's samples at 300 s [M]. In a crowded gym, many still cells are people standing, not a lighting change.
     - **The registry merges by neighbouring cells, which chains across a crowded grid.** On G299, 33 windows with an R2 report give only 6 incidents, so the busy incident rate understates the operator's load.

### First round: The 12 variants (development cameras, pooled)

| Memory | Cell threshold | Dwell | Quiet incidents/h | Busy incidents/h | Still persons reported | Placed objects reported | Unexplained/h quiet, busy |
|---:|---:|---:|---:|---:|---:|---:|---|
| **60 s** | **0.004** | **15 s** | **5** | **17** | **170/204** | **75/91** | **3, 3** |
| 60 s | 0.004 | 30 s | 5 | 20 | 133/204 | 69/91 | 4, 2 |
| 60 s | 0.016 | 15 s | 4 | 18 | 150/204 | 76/91 | 3, 2 |
| 60 s | 0.016 | 30 s | 4 | 16 | 105/204 | 66/91 | 3, 1 |
| 120 s | 0.004 | 15 s | 5 | 15 | 95/204 | 35/91 | 4, 2 |
| 120 s | 0.004 | 30 s | 5 | 16 | 74/204 | 30/91 | 3, 1 |
| 120 s | 0.016 | 15 s | 3 | 14 | 144/204 | 65/91 | 1, 0 |
| 120 s | 0.016 | 30 s | 3 | 15 | 73/204 | 46/91 | 2, 2 |
| 300 s | 0.004 | 15 s | 9 | 12 | 55/204 | 8/91 | 7, 2 |
| 300 s | 0.004 | 30 s | 9 | 13 | 30/204 | 5/91 | 5, 1 |
| 300 s | 0.016 | 15 s | 4 | 11 | 42/204 | 9/91 | 2, 0 |
| 300 s | 0.016 | 30 s | 5 | 11 | 28/204 | 7/91 | 3, 0 |

- **Where the truth comes from:**
  - 204 still persons: G301 2, G299 159, G341 30, G423 13.
  - 91 eligible placed objects: G299 83, G341 8, out of 145 put-downs; 54 were picked up again at the same place within 30 s.
  - Almost everything is in the busy cameras, where hits are mostly chance (point 5).
- **"Unexplained"** means that no annotated box overlaps the incident's cells around its opening. MEVA boxes exist only during annotated activities, so an unexplained incident can still be real.

### First round: Chosen variant, per camera [M]

| Camera | Stratum | Truths (persons + objects) | Hit | Hit with shifted truth (300/500/700 s) [B] | Windows with an R2 report | Incidents | Unexplained |
|---|---|---:|---:|---|---:|---:|---:|
| G301 | quiet | 2 + 0 | 2 | 0, 0, 0 | 6/120 | 1 | 0 |
| G509 | quiet | 0 | — | — | 2/120 | 2 | 1 |
| G505 | quiet | 0 | — | — | 2/120 | 2 | 2 |
| G299 | busy | 159 + 83 | 206 | 178, 197, 127 | 33/120 | 6 | 0 |
| G341 | busy | 30 + 8 | 29 | 29, 23, 25 | 34/120 | 6 | 2 |
| G423 | busy | 13 + 0 | 8 | 5, 7, 3 | 13/121 | 5 | 1 |

### First round: Eye check of the unexplained incidents [E]

There are only 6 unexplained incidents, so all were looked at instead of a random 20 ([r2_still_eye.json](r2_still_eye.json)).

| Item | Camera | Seen | False alert |
|---|---|---|---|
| E01 | G505 | a small car stops in the distance | no |
| E02 | G341 | nothing visible (distant cell) | yes |
| E03 | G505 | nothing visible (distant cell) | yes |
| E04 | G509 | 9 cells at once, nothing visible: probably exposure | yes |
| E05 | G341 | probably a ghost (a person stood next to it 15 s before) | yes |
| E06 | G423 | a person walking toward the camera: real, but not still | no, but not a still thing |

**False alerts by eye:** 2/h on quiet, 2/h on busy, plus E06.
**Not checked:** explained incidents, which could also be false.

### First round: What this does not establish, and the next step

- **Not established:**
  - object recall on quiet scenes (no example);
  - any recall on busy scenes (chance);
  - night, falls (no fall on these cameras), and the test cameras.
- **CAVIAR was not used:** its clips are too short for a 15–30 s dwell after the event.
- **Next, with a new frozen plan, on development cameras:**
  - replace the 12-cell global guard with a test that separates a global brightness change from many still people, for example a change of the median grey level;
  - make the registry merge on the incident's first cells, not the union that grows across the grid;
  - then measure recall again against shifted truth.
- Until then, **R2's busy-camera behaviour should be treated as unknown.**

### First round: Files

- **Code:** `src/security_augmented/stillness.py` and `src/security_augmented/incidents.py` (R2 now reads the stillness signal).
- **Tests:** `tests/test_stillness.py` and `tests/test_incidents.py`.
- **Scripts and outputs:** `r2_still.py` (12 variants and selection; `eye`; `chance`), `r2_still.json`, `r2_still_chance.json` [B], `r2_still_eye.json`.
- **Frames:** `data/meva/audit/r2/` (local only).
