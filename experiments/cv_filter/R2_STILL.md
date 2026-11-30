# R2: its own stillness signal (30 November 2026)

Offline: no model call, nothing sent. MEVA frames stay in `data/meva/` (gitignored). Development cameras only; the test cameras were not opened.

**Labels.** [M] measured on this machine. [E] checked by eye, not blind. [B] beyond the frozen plan.

**Plan frozen before any run:** [r2_still_plan.json](r2_still_plan.json), commit `aec15c1`.

## Answer in five points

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

## The 12 variants (development cameras, pooled)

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

## Chosen variant, per camera [M]

| Camera | Stratum | Truths (persons + objects) | Hit | Hit with shifted truth (300/500/700 s) [B] | Windows with an R2 report | Incidents | Unexplained |
|---|---|---:|---:|---|---:|---:|---:|
| G301 | quiet | 2 + 0 | 2 | 0, 0, 0 | 6/120 | 1 | 0 |
| G509 | quiet | 0 | — | — | 2/120 | 2 | 1 |
| G505 | quiet | 0 | — | — | 2/120 | 2 | 2 |
| G299 | busy | 159 + 83 | 206 | 178, 197, 127 | 33/120 | 6 | 0 |
| G341 | busy | 30 + 8 | 29 | 29, 23, 25 | 34/120 | 6 | 2 |
| G423 | busy | 13 + 0 | 8 | 5, 7, 3 | 13/121 | 5 | 1 |

## Eye check of the unexplained incidents [E]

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

## What this does not establish, and the next step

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

## Files

- **Code:** `src/security_augmented/stillness.py` and `src/security_augmented/incidents.py` (R2 now reads the stillness signal).
- **Tests:** `tests/test_stillness.py` and `tests/test_incidents.py`.
- **Scripts and outputs:** `r2_still.py` (12 variants and selection; `eye`; `chance`), `r2_still.json`, `r2_still_chance.json` [B], `r2_still_eye.json`.
- **Frames:** `data/meva/audit/r2/` (local only).
