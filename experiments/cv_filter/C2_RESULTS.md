# Cost reduction, part 1: step 0, C1 filter, C2 offline replay (2026-11-27)

Brief: [docs/cost_reduction_brief.md](../../docs/cost_reduction_brief.md). Everything here is offline. There were no VLM calls and nothing was spent. The frozen KPI tables and runs were only read.

**Labels.** Every number carries one of these:
- **[M]** measured: recorded by a run, or timed on this machine.
- **[D]** derived from measured values, for example dollars = measured tokens × the price in `experiments/kpi/rules.json`.
- **[S]** simulated on traces: the archived first-look output is reused for the windows the filter keeps.
- **[A]** deployment assumption.

Rules were frozen before the data was used:
- [c2_rules.json](c2_rules.json), commit `0be4336`, before any run on CAVIAR.
- [frozen_params.json](frozen_params.json), commit `c1d452b`, before the test videos.

## Step 0: inventory

| Item | What exists | Missing, and what that blocks | What can still be done |
|---|---|---|---|
| Videos | 16 CAVIAR clips in `data/raw` (9 dev, 7 held out), with sha256 pinned in `experiments/kpi/rules.json` and `heldout_truth.json`. Lossless `_pts` copies where the original has no usable PTS. | **No long negative sequences, and almost no calm footage** (see C2). This blocks any claim about savings on a real site. | Replay the filter on a long-sequence dataset (MEVA, below). That is offline and free. |
| XML | 25 CAVIAR XML files in `data/annotations`. Held-out truth is frozen in `experiments/kpi/heldout_truth.json`. | LeftBag_BehindChair has no bag track: its two events are manual labels with low confidence. The XML misses short handling of objects (LeftBag at 1.5–6 s, see `experiments/kpi/README.md`). | Nothing beyond what is already documented. |
| Images actually sent | Every call records its frames: id, display_index, PTS, source_time_us and rgb24 sha256, plus the image size (384×288). The pixels are not stored, but decoding the source reproduces them, and the hash checks it. | Nothing. | Citation validity can be checked offline (already done in the KPI tables). |
| Raw requests | Not stored. Role requests can be rebuilt byte for byte offline (`experiments/architecture_audit/replay.py`, P1b golden). Perception requests are rebuilt from `gemini.py` and the recorded frames. | Byte-exact Perception requests from the frozen runs. This blocks nothing in practice: the code shows what was sent. | **Visual history checked in the code: it does not accumulate.** Each Perception call is a single user turn that holds only its own window's frames (`gemini.py`, `prepare`). Role calls send JSON text only, no images (`agents.py`, `GeminiDecider.__call__`). Text context per Verification call measured from 1.2k to 9.1k prompt tokens [M]. |
| Raw responses | Role decisions are archived as returned (`decision`, or `raw_text` when not JSON). Perception responses are stored parsed, and raw only on failure. | Raw Perception text from successful calls. This blocks auditing unparsed content only. | None needed for cost. |
| Usage | **Tokens are logged for every call** in all 16 frozen runs [M]: prompt, candidates and thoughts per Perception window, per targeted inspection and per role call, plus elapsed_ms. | — | A per-call trace is derived from them (below). |
| Billing | **No provider invoice or console export in the repository.** Every dollar figure is tokens × the stated price [D]. | Reconciling calls against the provider's statement (brief section 5). | Export the Gemini billing report (AI Studio / Cloud Billing) for 24–26 Nov and compare it with the sum of `calls.json`. |
| Wall clock | Frozen runs only have elapsed_ms per call. | Real time to alert: the KPI time-to-alert is a lower bound for this reason. | **Added today** (below). |
| Generation settings | Model id and returned version, thinking level (HIGH) and max_output_tokens are recorded [M]. | `temperature`, `top_p` and `media_resolution` are **never set**, so provider defaults apply and the response does not report them. The ~1,077 tokens per image [M] (`experiments/image_input_study/STEP1.md`) matches the documented default of 1,120. | Configuration B sets `media_resolution` explicitly. |
| Retries | Role calls record every transport attempt and its HTTP status [M]. Perception sends with attempts=1 by construction. | — | — |
| Local hardware | Not recorded by the frozen runs. | — | **Added today.** This machine: Intel i7-1355U, 12 logical CPUs, 31 GiB, no usable GPU [M]. |
| Tracking results | `experiments/person_tracking`: RF-DETR / YOLO + ByteTrack, below the MVP threshold. | — | Not used: the filter has no identity and no tracking. |
| Clips used for tuning | All 9 dev clips were used to tune prompts or the system. The 7 held-out clips were never given to the agents before the KPI held-out run. Since then, several (Browse2, BehindChair, Wiggle) were examined in P1 diagnoses. | The held-out set is only **partially clean for the agents**. It was clean for the filter until today's single frozen test run. | A fresh test set is needed for 9 December claims about the agents. |

### Instrumentation added (step 0)

- **Per HTTP request, media and roles** (`agents.py`, `RoleHTTPBudget`): `sent_unix_ms`, `received_unix_ms` and `request_bytes`. These are read from the outgoing request, which is not modified.
- **Per role call:** `started_unix_ms`.
- **Per live run** (`workflow.py`, `analysis.json` → `instrumentation`):
  - host: CPU, cores, RAM, OS, Python;
  - `run_started_unix_ms`;
  - `alerts_emitted_unix_ms`: in batch mode every alert is emitted when the analysis returns;
  - the generation parameters that are not set.
- **Per-call trace:** `python -m security_augmented.call_trace RUN_DIR` writes `calls.json` according to [docs/trace_schema.json](../../docs/trace_schema.json). Each call lists its fields as measured, derived or not_recorded.
  - Older runs get honest nulls.
  - Perception calls are matched to HTTP timestamps by call order, only when the counts agree.
  - Tested on the 16 frozen runs (`tests/test_call_trace.py`): the schema is valid, and the per-call dollars add up to `kpi.py`'s total.

### What configuration A costs, by stage [D from M], launch rate

| Stage | Dev (9 videos, 394 s) | Test (7 videos, 288 s) |
|---|---:|---:|
| First look (44 / 33 windows) | $1.083 (48 %) | $0.803 (47 %) |
| Targeted inspections | $0.268 (12 %) | $0.148 (9 %) |
| Investigation | $0.207 (9 %) | $0.164 (10 %) |
| Verification | $0.647 (29 %) | $0.554 (33 %) |
| Reporting | $0.040 (2 %) | $0.028 (2 %) |
| **Total** | **$2.245** | **$1.697** |

- The first look is about $0.025 per 10 s window [D].
- Within a first-look call, images are 98 % of the input [M], and thinking tokens are about 89 % of the output [M].
- **What drives cost:**
  - first look: the number of windows × 20 images × the tokens per image;
  - agents: the number of observations and candidates, not the video's length.

## C1: the filter

[src/security_augmented/activity_filter.py](../../src/security_augmented/activity_filter.py), tests in [tests/test_activity_filter.py](../../tests/test_activity_filter.py) (10 synthetic tests, all passing). It uses FFmpeg + OpenCV 4.10, has no model and no identity, and is not wired into the pipeline.

**Starting point and how it differs.** The existing MOG2 stationary-object detector (`experiments/stationary_objects`) failed its blind test on AtChair: 0/2 events. The small dark bag on dark furniture was foreground for only 0.2 s, and it was below the 120 px² minimum. The filter does a different job. It is a **gate, not a detector**: it only has to notice that something moves, not find the object. It keeps the two lessons of trial 2 for its background model: shadows off, and a long history.

**Signals, every 200 ms on the source clock** (first frame at or after each tick, as the first look selects):
- **motion:** |grey(t) − grey(t − 200 ms)| > 12, after a 5 px blur, 3×3 opening and blobs ≥ 12 px, at 192 px width;
- **changed:** blobs that differ from a MOG2 background with 120 s of history.

**Window score:** the maximum over the window of the minimum of 2 consecutive motion values, so a single noisy sample cannot open a window.

**Decision for window k.** It is made when window k ends, using only the frames available then:
- **activity:** score ≥ `motion_threshold`;
- **post_buffer:** one of the `post_windows` windows after an active window;
- **still_change** (a scene that has become still again): the window is quiet but differs from the background. It is sent once, then every 6 windows while the difference lasts. New activity resets it. This covers a left object or a person lying still;
- **pre_buffer:** if activity starts less than 2 s into window k, window k−1 is sent too. It goes late, when k ends, and its delay is counted.
- The change test is off for the first 5 s.

**Provenance.** Every sample keeps display_index, PTS and source_time_us. Every window keeps its peak sample, and the union box of its moving blobs in source pixels with the samples that produced it. The box is **recorded, never used to crop**: a crop policy would be a separate change to the first look.

**Measured compute on this machine [M].** 682 s of video took 15.7 s of wall time and 80.6 s of CPU in total (Python with OpenCV threads, plus the FFmpeg decode). That is about 83 s of wall time and about 425 CPU-s per video-hour [D, linear scaling] at 384×288, roughly 0.12 of one core in real time.
- **[A]:** a 1080p camera costs about 20× more pixels to decode. The filter would need a downscaled substream from the camera, or hardware decoding.
- **Development time [M]:** about half a day for the filter, its tests and the replay.

## C2: offline replay on the frozen KPI runs

`experiments/cv_filter/replay.py dev|test` replays the filter on exactly the first-look windows of the frozen runs (same sources, sha256 checked). Raw results are in `dev_grid.json` and `test.json`.

**Definitions.** All are in `c2_rules.json`. Matching uses ±2 s and the lenient categories.

**What the replay counts:**
- the first-look calls avoided, and their measured cost;
- incidents **lost entirely**: no window showing them is sent;
- **first-look evidence lost**: configuration A's first window with a matching observation is not sent, and no later sent window has one;
- incidents **delayed**.

**Scene types.** These are taken from the XML movement labels, independently of the filter. A window is:
- calm if fewer than 10 % of its frames show a moving person;
- active if at least 90 % do;
- mixed otherwise.

### Development grid (9 videos, 44 windows, 8 incidents)

| motion_threshold | post 0: removed | $ avoided [S] | lost | post 1: removed | lost |
|---|---:|---:|---|---:|---|
| 0.0005 | 1 | 0.019 | 0 | 0 | 0 |
| 0.001 | 2 | 0.046 | 0 | 0 | 0 |
| 0.002 | 3 | 0.058 | 0 | 0 | 0 |
| **0.004 (frozen)** | **4** | **0.080** | **0** | 0 | 0 |
| 0.008 (best admissible) | 7 | 0.133 | 0 | 3 | 0 |
| 0.016 | 16 | 0.341 | **2** (AtChair removal, the fall) | 10 | 1 (the fall) |
| ≥ 0.032 | 34 | 0.816 | **7 of 8** | 34 | 7 of 8 |

- **No grid point delays an incident**, and the pre-buffer never fires. Above 0.008 the filter loses incidents outright.
- **Frozen point**, chosen by the pre-written rule (most windows removed among admissible points, then one grid step lower as a margin): `motion_threshold` 0.004, `post_windows` 0.
- **Dev at the frozen point:**
  - 4/44 windows removed (9 %) [S];
  - $0.080 of $1.083 first-look cost [S], which is **3.6 % of the total run cost**;
  - 0 incidents lost, 0 first-look evidence lost, 0 delayed.

**AtChair specifically** (the case the MOG2 detector missed). Both evidence windows of the removal at 37.2 s are sent, and A's first-look evidence of the removal is kept. The placement at 18.36 s was never seen by A in the first place, so the filter cannot lose it. One of its two evidence windows (20–30 s) is removed. That window was mixed, and A saw only `person_moved` in it.

### Test, once, at the frozen point (7 held-out videos, 33 windows, 5 incidents)

| Measure | Result |
|---|---|
| Windows removed | 2/33 (6 %) [S] |
| First-look cost avoided | $0.052 of $0.803 launch ($0.104 at the January rate) [S]: **3.1 % of total run cost** |
| Incidents lost entirely / first-look evidence lost / delayed | **0 / 0 / 0** [S] |
| Not seen by A anyway | LeftBag_BehindChair placement and removal (the low-confidence manual labels) |

**A warning sign the criteria do not catch.** In Rest_WiggleOnFloor the filter removes window 30–40 s (score 0.0025). In that window, A's first look had a `possible person_fell` suspicion about the person still on the floor after the fall at 27.76 s. The incident itself is kept (window 20–30 s is sent), so the frozen rules count this as no loss. But it is exactly the "scene that becomes still again" case: a person lying almost still. `still_change` only fired in the next window. With `post_windows` 1 this window would have been sent. Dev chose `post_windows` 0 because it removes more. Changing that now would be a post-test change and must be labelled as such.

### By scene type

| Scene | Dev windows (removed) | Test windows (removed) |
|---|---:|---:|
| Calm | 1 (1) | 0 |
| Mixed | 18 (2) | 12 (2) |
| Active | 25 (1) | 20 (0) |
| Unlabelled (XML ends) | — | 1 (0) |

- The one calm window in all 77 windows is removed, as it should be.
- On continuously active scenes the filter removes almost nothing, also as it should.
- **One wrong removal by the filter's own standard:** Meet_WalkSplit, 20–25 s. The XML marks a walking person in every frame and A described them, but motion was exactly 0. A small, distant, low-contrast walker produced no blob ≥ 12 px. That event is routine, but it shows a **sensitivity limit** that would matter for a distant fall or a distant object being left.

### What CAVIAR can and cannot show

- **It can show:** that the gate does not lose any of the 13 incidents at the frozen point (8 dev, 5 test). It does not delay them. It costs almost nothing to run. On continuously active scenes it saves almost nothing (2–9 % of first-look windows, about 3 % of the total run cost) [S].
- **It cannot show:**
  - savings on a real site: CAVIAR clips are 25–66 s long, chosen because something happens, and 1 of 77 windows is calm;
  - false sends on long empty periods: lighting changes, reflections, night, camera noise;
  - the delay and buffer behaviour over hours;
  - the knock-on effect on agent cost: removing a window changes Investigation's input, and only C3 measures that.
- Any savings figure for a site is therefore **[A]: savings ≈ calm share of the site's hours × 48 % of cost** (the first look's share of cost [D]), minus the windows kept by the buffers.
- **A concrete source of long negatives: MEVA** (mevadata.org, Kitware / IARPA).
  - **Licence:** CC BY 4.0, attribution required; privacy and publicity rights are not licensed.
  - **Content:** about 330 h of ground-camera video, indoor and outdoor, in 5-minute clips, of which about 184 h are annotated with activities.
  - **Access:** free download from the public AWS S3 bucket `mevadata-public-01`.
  - **What it would let us check, offline and for free:** the share of windows removed on hours of real quiet footage, false sends from lighting and noise, and whether windows containing an annotated activity are ever removed.
  - **Not checked:** the number and resolution of the ground cameras, and whether showing identifiable people in our video needs consent (ask mevadata@kitware.com).

## Decision for 2 December, and the cheapest paid test

**Recommendation:** do not spend integration days on C3 (wiring the filter into the pipeline). The integration days should go to **B: an explicit low `media_resolution` for the first look**. Keep C as measured, offline evidence for the site business case.

**Why, for the submission:**
- On CAVIAR, C saves about 3 % of total cost [S]. Measuring it end to end (C3) would cost paid runs to confirm a 3 % effect, which is below the run-to-run variance already seen in P1.
- B targets the 48 % first-look share directly:
  - images are 98 % of its input [M];
  - at "low" (280 tokens per image instead of about 1,077), first-look input falls about 74 % [D, documented price per image, not measured];
  - that is about 20 % of total cost [D, `image_input_study/STEP1.md`];
  - and it changes one configuration field.
- **The simplest competitor that could beat B:** keeping A unchanged. That happens if low resolution makes Perception miss an incident.

**For a real site the answer flips.** C is the main lever: a typical site camera spends most of its hours calm [A], and the filter costs about 0.12 of a core [M]. B and C combine.

**What would change this:**
- B loses an incident, or makes Perception less precise, on the paid test below. B is then rejected, and A stays the submission.
- A free MEVA replay removes ≥ 50 % of windows without removing an annotated activity. That makes C the headline of the business case and justifies C3 after 9 December. If it does remove annotated activities, the filter needs the post-buffer or a lower threshold first.

**Cheapest paid test that would confirm the B decision: about $0.90.**
- **Inputs:**
  - the 6 dev windows that hold A's first-look evidence of an incident (LeftBag 30–40 s and 50–58 s, LeftBox 20–30 s, PickedUp 40–50 s, AtChair 30–40 s, FallOnFloor 20–30 s);
  - 6 dev control windows.
- **Design:** first look only, default vs `media_resolution` low, 2 repeats each. That is 48 Perception calls at about $0.025 (default) and $0.013 (low) [D].
- **Pass:**
  - every incident window still yields a matching observation in both repeats at low;
  - no new security observation on the controls;
  - the variance between the two default repeats bounds what counts as a difference.
- **Prerequisite:** this needs a small `--media-resolution` flag and a first-look-only runner, both buildable offline first. They are not written yet.
- **Not covered:** the effect on agent cost. That would need a full-pipeline arm, about $0.70 per video per repeat [M, P1].
