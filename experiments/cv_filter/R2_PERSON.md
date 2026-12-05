# R2 followed by a person detector and a pose model (30 November 2026)

Offline, CPU only, no fine-tuning. MEVA frames are decoded locally and never leave the machine; only public model weights were downloaded. Development cameras only; the test cameras were not opened.

**Labels.** [M] measured on this machine. [E] eye labels from `r2_still_2_eye.json`.

**Plan frozen before any run:** [r2_person_plan.json](r2_person_plan.json), commit `76d9592`.
**Results:** [r2_person.json](r2_person.json).

## Answer

1. **No GPU is usable here, and the cause is hardware, not a setting.** Details in "GPU" below.
2. **The detector removes almost all of R2's false alerts [M, E].**
   - Of the 17 R2 incidents judged false by eye (grass, empty floor, ghosts), 16 are removed with one frame and all 17 with two frames 10 s apart.
   - Of the 3 real ones it keeps the still person and drops the two parked cars. Dropping the cars is by design: the rule keeps people only.
   - On quiet cameras R2's reports fall from 6 to 0 per camera-hour.
   - Of the 108 still persons that R2 had reached, 104 are kept (chosen variant).
3. **R2 + detector still does not beat chance on any busy camera [M]**, with any of the 48 variants.
   - G299: 0.45 real recall against 0.45 with the truth shifted by 5–12 min.
   - G341: 0.37 against 0.17, but the lower 95 % bound is −0.07.
   - G423: 0.23 against 0.14, on 13 truths.
   - No variant meets the load limit on busy cameras either: the best gives 31 reported windows per camera-hour, against a limit of 30.
   - **So R2 + detector stays a candidate source for the triage stage (I9), not a direct alert.** Its candidates are now much cleaner: people only, and 31 windows per hour instead of 49.
4. **Why the chance test fails, now that ghosts and grass are gone:**
   - The detector confirms that "someone is standing in this cell", which in a gym is true most of the time and at most places.
   - Shifted truth lands on cells where someone is standing anyway.
   - Stillness is the norm in a crowd, not an incident. On busy cameras the useful signal is a person **lying down**, not a person who stopped.
5. **The pose model is not reliable enough with this rule [M].**
   - It reads sitting correctly in 13 of 67 sit-downs and standing in 69 of 122 stand-ups; many answers are "unknown".
   - Lying cannot be measured on MEVA, which has no fall.
   - On the CAVIAR fall clip (illustrative only), the fallen person is detected at every frame but called lying in 2 of 5.
   - The posture rule, not the keypoints, is the first suspect: on bleachers and from high cameras, thighs are foreshortened.

## GPU

| Check | Result |
|---|---|
| `nvidia-smi` | "couldn't communicate with the NVIDIA driver" |
| PCI devices (`lspci`) | Intel Iris Xe (Raptor Lake-P) only; **no NVIDIA device on the bus**; root port `00:06.0` is empty |
| Machine | Acer Aspire A515-58P |
| Kernel module | none loaded, none installed: the open driver 560 and its DKMS were purged; only `nvidia-utils-560` and `libnvidia-compute-560` remain |
| Secure Boot | enabled |
| PyTorch | `2.15.0+cpu`: a CPU-only build; `torch.cuda.is_available()` is False |
| ONNX Runtime | not installed |

**What blocks:** the hardware first. No NVIDIA device is visible on the PCI bus, so no driver can work.

**What would fix it, in order** (nothing was changed on the system):
1. **Check that this laptop has an NVIDIA GPU at all**, from the model's label or the BIOS. The A515-58P variant may have Iris Xe only.
   - If it has one, look for a BIOS option that hides it.
2. **Only if a GPU then appears in `lspci`:**
   - install a driver: `sudo ubuntu-drivers install`, or `nvidia-driver-560` with DKMS;
   - enrol the module-signing key when Secure Boot asks (MOK, at the next boot);
   - reinstall PyTorch with CUDA wheels in the project's venv.
3. **Otherwise:**
   - CPU only, as measured below;
   - or OpenVINO on the Iris Xe: not installed and not tested here; RF-DETR exports to ONNX, but that has not been tried;
   - or another machine.

## Models and licences

| Model | Use | Licence |
|---|---|---|
| RF-DETR Nano (rfdetr 1.12.1), input 384 px | person detector | Apache-2.0, code and weights; usable commercially (RF-DETR README) |
| RF-DETR Medium, input 576 px or the crop's native size | person detector | Apache-2.0 |
| ViTPose-base simple (usyd-community, via transformers) | 17-keypoint pose | Apache-2.0 (model card); trained on COCO (CC BY 4.0) |
| YOLO26 n/s (present locally) | not used | AGPL-3.0, marked course-use only in this repository |

## Speed on CPU [M]

The CPU is a Raptor Lake-P, with 10 PyTorch threads.

| Model | Median per call | p95 | Calls |
|---|---:|---:|---:|
| RF-DETR Nano 384 (one crop) | 181 ms | 261 ms | 838 |
| RF-DETR Medium 576 (one crop) | 428 ms | 621 ms | 838 |
| RF-DETR Medium, native crop | 712 ms | 1,546 ms | 843 |
| ViTPose-base (one person) | 206 ms | 247 ms | 208 |

- At the chosen variant, R2 sends 31–49 crops per busy camera-hour (two frames each). That is well under 1 s of CPU per minute per camera with Nano.
- GPU speed is not measured: there is no usable GPU.

## The detector on R2's false alerts [M, E]

These are the same 20 incidents labelled by eye in the second R2 round (17 false, 3 real). Each variant uses the committed R2 input.

| Frames | Detector | False removed | Real kept |
|---|---|---:|---:|
| single | Nano 384, thr 0.3 | 16/17 | 1/3 |
| single | Medium native, thr 0.3 | 15/17 | 1/3 |
| two, 10 s apart | any detector, thr 0.3 or 0.5 | **17/17** | 1/3 |

The one real item kept is F07, two people standing at a table. The two dropped are parked cars (F16, F18).

## Chance test, chosen variant

The frozen rule had to fall back to its last step: no variant meets the busy-camera load limit, so it took the fewest busy windows. That is R2 as committed, then Nano 384, thr 0.3, two frames, people only.

| Camera | R2 pieces kept | Reported windows (before) | Still persons reached by R2, kept | Real recall | Shifted recall | Lower 95 % bound of the difference | Passes |
|---|---:|---:|---:|---:|---:|---:|---|
| G301 (quiet) | 0/2 | 0 (2) | 0/0 | 0.00 | 0.00 | — | no (2 truths) |
| G509 (quiet) | 0/4 | 0 (2) | — | — | — | — | no truth |
| G505 (quiet) | 0/2 | 0 (1) | — | — | — | — | no truth |
| G299 (busy) | 28/45 | 24 (31) | 90/90 | 0.45 | 0.45 | −0.08 | no |
| G341 (busy) | 5/25 | 5 (14) | 11/12 | 0.37 | 0.17 | −0.07 | no |
| G423 (busy) | 2/4 | 2 (4) | 3/6 | 0.23 | 0.14 | −0.21 | no |

- **Across the 48 variants** (two R2 inputs, three detectors, two thresholds, one or two frames, people with or without bags), no busy camera passes.
- **The permissive R2 input:** recall up to 0.51, at 51–74 windows per busy hour; G341 reaches a lower bound of +0.06, short of 0.10.
- **Placed objects:** the "people or bags" class set does not help. Of 91 eligible objects, 22 are reached at the chosen variant: gym equipment is mostly not one of the COCO bag classes.

## Detection by person size [M]

These crops are taken independently of R2. They cover the annotated person box's cells at 389 truth moments: still persons at the start of stillness, sit-downs and stand-ups 2 s after the event. A person counts as detected when a box overlaps the annotated one with an IoU of at least 0.3.

| Detector, threshold | < 34 px | 34–52 px | 52–100 px | ≥ 100 px | Precision, lower bound |
|---|---|---|---|---|---:|
| Nano 384, 0.3 | — (0) | — (0) | 0.56 (144) | 0.72 (249) | 0.15 |
| Medium 576, 0.3 | — | — | 0.55 | 0.75 | 0.14 |
| Medium native, 0.3 | — | — | 0.58 | 0.76 | 0.13 |
| Medium native, 0.5 | — | — | 0.37 | 0.53 | 0.15 |

- **No annotated truth person on the development cameras is under 52 px**, so small people (34–52 px, the busy test cameras) are **not measured**.
- **Native resolution brings little at these sizes** (+2 to +3 points over 576 px).
- **Detection is only 55–76 %, even for large people.** The 2 s offset is one cause: a person who stands up may already have moved out of the annotated box. Crowd occlusion in the gym is the other.
- **The precision bound is not a precision.** Unannotated people, most people in the gym, count as false.

## Posture [M]

Detector box (Medium native, thr 0.3) when it matches the annotated person, else the annotated box; then ViTPose and the frozen rule.

| Expected | Read as standing | sitting | lying | unknown | Correct |
|---|---:|---:|---:|---:|---:|
| sitting (sit-down + 2 s), 67 | 25 | 13 | 0 | 29 | 19 % |
| standing (stand-up + 2 s), 122 | 69 | 3 | 1 | 49 | 57 % |

- **By size:**
  - sitting is correct in 12 of 57 at 52–100 px and 1 of 10 at ≥ 100 px;
  - standing is correct in 23 of 48 and 46 of 74.
- **CAVIAR Rest_FallOnFloor (illustrative, development clip, not a criterion):** the fallen person (XML object 2, "drop down" then "inactive") is detected at all 5 frames from 28.4 s to 36.4 s, with confidence 0.65–0.90. Posture, in time order: standing, lying, standing, standing, lying, so **lying in 2 of 5**. Its box is almost square from this high camera.
- **Lying cannot be measured on MEVA** (no fall, no lying person).

## What this means for the architecture

- **Busy cameras:** R2 + detector is a **candidate source for I9**, not an alert.
  - What it adds is a cleaner candidate stream: a person is really there, and staying 10 s.
  - The alert question for busy scenes should become "a person lying down", which needs a posture model that works.
- **Quiet cameras:** every R2 report on the development cameras was false, and the detector removed them all. With 2 annotated still persons, recall on quiet scenes is still **not measured**.
- **Next, each with a new frozen plan:**
  - fix or replace the posture rule (keypoint-based "lying" with the box's angle, or a pose model with an explicit lying class), checked on falls;
  - find footage with real falls: MEVA has none; the CAVIAR development set has one;
  - measure small people (34–52 px) where they exist (the busy test cameras), once the method is frozen.

## Files

- **Code:**
  - `src/security_augmented/person_check.py`: crop geometry, keep rules, posture rule; no model loaded.
  - `tests/test_person_check.py`.
- **Script:** `experiments/cv_filter/r2_person.py`; `--smoke <path>` runs one quiet camera.
- **Output:** `r2_person.json`.
- **Weights:** in `~/.roboflow/models/` and the Hugging Face cache, not in the repository.
