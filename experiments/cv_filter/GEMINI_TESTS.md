# Gemini on rule candidates: first batch, fixes, second batch ready (2 December 2026)

**Labels.** [M] measured on this machine or reported by Gemini. [E] estimated. [B] checked by eye on the boards (Claude).

## 1. Gemini never withdraws a pre-alert [M]

- **Before:** nothing in the code connected Gemini's answers to the incident registry, so a NOTHING could not suppress anything. It could not confirm anything either.
- **Now:** `triage_gemini.apply_answers` records an answer on the incident as a label only (`Registry.label`). INTRUSION gives `confirmed`; anything else gives `not_confirmed`.
- **A label never changes the incident's state or its pre-alert.** The pre-alert was sent when the R1 window ended, before any call; only the operator closes an incident (ARCHITECTURE.md, D5).
- **Test:** `test_a_nothing_from_gemini_on_an_r1_incident_keeps_the_pre_alert_and_the_incident_open`.

## 2. The miss on board 4 (G509 window 68), and question v2

- **The board [B]:** two people on the forbidden stairs, one coming down towards the camera in a checked shirt, the other going up with a backpack.
- **Gemini's answer [M]:** "People are walking normally up the stairs through the underpass", NOTHING.
- **Why, most likely: the v1 question invited a judgement of normality.**
  - It did not say which rule had flagged the zooms ("a forbidden zone, or something that stayed still").
  - It asked about "a person in the flagged zone, a person lying on the ground, or nothing abnormal".
  - Two people walking normally read as "nothing abnormal".
- **Question v2** (`triage_gemini.question_for`, PROMPT_VERSION v2; v1 is kept as sent, `QUESTION_V1`) states the rule of each board:
  - **R1:** "The zoomed places are a FORBIDDEN ZONE. Any person visible in a zoom at any instant is an INTRUSION, whatever their number, size, distance, direction or behaviour: people walking normally, passing through or far away are intruders too." PERSON_DOWN only if that person is lying; NOTHING only if no person is visible.
  - **R2:** "Something stayed still … for at least 30 seconds." PERSON_DOWN for a person lying or collapsed; OBJECT_LEFT for an object left with no one attending it; NOTHING for background, furniture, a parked vehicle, or people standing, walking or seated.
  - **V3** (motion only, used in the second batch for the fight): FIGHT, PERSON_DOWN, OBJECT_LEFT or NOTHING.
  - The answer schema gains OBJECT_LEFT and FIGHT.
- **Not yet verified:** v2 has never been sent. Board 4 is case S01 of the second batch.

## 3. R2 candidates confirmed by the detector [M]

- **Rule:** in the path to Gemini, an R2 candidate is now sent only if RF-DETR Nano finds a person in its cells, as for R1.
  - It is `ChainConfig.r2_confirm`, off by default.
  - A candidate without a person goes to the registry's `rejected` list, renamed from `r1_rejected` since it now holds both rules.
- **Consequence:** a left object with nobody near it is never sent. R2's object role is lost in this path.

Calls per hour, 20 minutes per camera (development cameras; `i9_gemini_calls.py --r2-confirm`, [i9_gemini_calls_r2confirm_G509-G301-G299-G341.json](i9_gemini_calls_r2confirm_G509-G301-G299-G341.json)):

| Camera | Zones | Calls/h before (R1 confirmed + all R2) | Calls/h with R2 confirmation | R1 / R2 calls in 20 min (with confirmation) |
|---|---|---:|---:|---|
| G509 | demo zone (stairs) | 24 | **18** | 6 / 0 |
| G509 | committed (no zone) | 6 | **0** | 0 / 0 |
| G301 | demo zone (garage) or committed | 9 | **0** | 0 / 0 |
| G299 (gym) | committed | 108 | **93** | 0 / 31 |
| G341 | committed | 45 | **21** | 0 / 7 |

- **On quiet cameras, every R2 candidate disappears**, consistent with the first batch: Gemini rejected all 4 R2 boards.
- **The gym keeps almost everything:** someone is nearly always standing in the flagged cells, so the detector says "person" and the call is made.

## 4. Cost per hour from the measured tokens [M]

**First batch:** 10 calls to gemini-3.6-flash, 0.01745 USD in total. Mean per call: 1,178 input tokens, 196 thinking, 34 output, so **0.00174 USD per call** at the 2026 Flash price.

| Camera (R2 confirmation on) | Calls/h | Flash 2026 | Flash from January 2027 | Flash-Lite [E] |
|---|---:|---:|---:|---:|
| G509, demo zone | 18 | 0.031 | 0.063 | 0.017 |
| G299 (gym) | 93 | **0.162** | **0.325** | 0.086 |
| G341 | 21 | 0.037 | 0.073 | 0.020 |
| G509 / G301, no zone | 0 | 0 | 0 | 0 |

- **Without R2 confirmation,** G299 would cost 0.188 and 0.377 USD per hour.
- **Every figure is far below the operator's 1.56 USD per camera-hour.**
- **The Flash-Lite figures reuse Flash's measured tokens [E]:** Lite's thinking may differ.
- **This replaces the estimates of I9_FEASIBILITY.md:** the measured thinking, about 200 tokens, is below the "typical" guess of 400.

## 5. Second, hard batch: prepared before the run (run on 2 December, results in section 7)

**Script:** [gemini_second_batch.py](gemini_second_batch.py). **Cases with expected answers, written before any call:** [gemini_second_batch_cases.json](gemini_second_batch_cases.json). **Boards:** `data/gemini_batches/second/`, local and gitignored.

| Group | Cases | Expected |
|---|---|---|
| multi_person | S01: G509 w68, two people on the forbidden stairs (board 4 of the first batch) | INTRUSION |
| distant | S02: G341, five or six people at the bus shelter (demo zone, NOT VALIDATED); S03: G423, one distant person in the corridor (demo zone) | INTRUSION, INTRUSION |
| gym | S04–S08: G299 R2 candidates confirmed by the detector: seated audience, people standing and talking | NOTHING ×5 (S08 also accepts OBJECT_LEFT: a bag on the floor among people) |
| caviar_fall | S09–S12: the four known falls, 4 s after, centred on the person | PERSON_DOWN ×4 (S12 also accepts FIGHT) |
| caviar_object | S13–S17: the five object placements, 8 s after, centred on the object | OBJECT_LEFT ×5 (S17: the bag is hidden behind an armchair, very hard) |
| caviar_fight | S18: Fight_OneManDown, the two men grapple at t3 | FIGHT |

- **Expected answers were written by looking at each board [B].** The file keeps the description ("seen") and, for 2 ambiguous boards, the other acceptable answer.
- **Each board's SHA-256 is recorded.** The script refuses to send a board that differs from the one looked at, and refuses any case without an expected answer.
- **How to run it:** it prints the 18 cases and the maximum cost, **0.105 USD** with Flash in 2026 (output at its cap, input at twice the estimate; about 0.031 at the measured mean), then sends only if `send` is typed at an interactive terminal. `GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_second_batch.py`.
- **These are not realistic candidates.** The CAVIAR boards are built at the event time, as if a rule had flagged them: on these clips no rule does (point 6). They test Gemini's judgement, not the path.
- **CAVIAR is 384×288,** so the "zooms" magnify nothing and people are about 25 px tall. A black guitar case is always present on the right of the CAVIAR hall.
- **Fights:** the only local fight is Fight_OneManDown, whose XML marks a "fighting" group from 7.68 to 14.72 s. Other fights will be tested on CHAD once it is labelled (chad_eval_plan.json).
- **Two demo zones were added for this batch,** both marked NOT VALIDATED: `zones/G341_demo.json` (cells 6–7) and `zones/G423_demo.json` (cells 5–6).
  - Each gave only one confirmed incident in 20 minutes: consecutive people merge into the same incident.

## 6. Important events that never reach Gemini [M]

**Videos where every event is known:** the 16 CAVIAR KPI videos (checked on images, every clip reviewed at 1 frame/s), plus the fight of Fight_OneManDown. That is 14 events: 4 falls, 5 placements, 4 removals and 1 fight ([caviar_reach.py](caviar_reach.py), [caviar_reach.json](caviar_reach.json)).

The demo path was replayed: no forbidden zone (none is defined on CAVIAR), R2 in triage mode, with and without R2 confirmation. An event counts as reaching Gemini if a call is made on a window ending within [t − 10 s, t + 60 s]. This is a generous criterion: time only.

| | Events |
|---|---:|
| Reach Gemini (demo path) | **0 / 14** |
| Reach Gemini with R2 confirmation | **0 / 14** |
| V3 sent a window near the event | 14 / 14 |
| Clip ends less than 30 s after the event (R2's dwell cannot complete) | 12 / 14 |

- **Not one known event reaches Gemini** through rule candidates.
  - On 12 of them, R2 cannot fire because the clip ends too soon.
  - On the other two, the box placed with 34 s left and the fight, R2 raises nothing, and no rule exists for fights.
  - R1 cannot fire without a forbidden zone.
- **V3 alone saw a window near every event,** so sending every V3 window would reach all 14 (section 9).
  - **Correction:** an earlier version of this line said this would cost "108 calls per hour in the gym". That was wrong. 108 per hour is the R2 candidates of G299; every V3 window of G299 is 112 of 120 in 20 minutes, so **336 calls per hour**.
- **CAVIAR clips are short (25–66 s) and staged,** so the 30 s dwell is a hard handicap here. Real falls on long footage may behave differently; this is not measured.
- **For the demo,** falls, left objects and fights reach Gemini only if a rule flags them. Today no rule does in time on these clips. The gap is the rules, not Gemini.

## 7. Second batch results (run by the owner, 2 December 2026) [M]

[gemini_second_batch.json](gemini_second_batch.json): gemini-3.6-flash, question v2, 18 calls, **11/18 correct, 0.03449 USD**.

| Case | Expected | Gemini | Verdict |
|---|---|---|---|
| S01 multi-person (board 4 of batch 1) | INTRUSION | INTRUSION | correct: v2 fixes the miss |
| S02, S03 distant | INTRUSION | INTRUSION ×2 | correct |
| S04 gym | NOTHING | OBJECT_LEFT ("a dark bag left unattended on the bleachers") | wrong |
| S05–S07 gym | NOTHING | NOTHING ×3 | correct |
| S08 gym | NOTHING (OBJECT_LEFT accepted) | OBJECT_LEFT | correct (accepted) |
| S09 fall | PERSON_DOWN | NOTHING ("a person is walking across the atrium normally") | wrong |
| S10–S12 falls | PERSON_DOWN | PERSON_DOWN ×3 | correct |
| S13, S14, S15, S17 objects | OBJECT_LEFT | NOTHING ×4 | wrong |
| S16 object | OBJECT_LEFT | OBJECT_LEFT | correct |
| S18 fight | FIGHT | PERSON_DOWN ("a person collapses and lies on the floor") | wrong |

### Each failure, looked at on its board [B]

| Case | What the board shows | Class |
|---|---|---|
| S04 | Zoom R2 shows a dark bag and a jacket lying on the bleachers behind the refreshment table at all three instants. Gemini's statement is literally true; at a gym event, belongings on the bleachers are normal. | **expectation debatable**: the question does not say that belongings among a crowd are normal |
| S09 | The person lies on the floor at t1, then walks at t2 and t3. The board was taken 4 s after the fall, and the person was already getting up. | **Gemini error on a borderline board**: the fall is visible at one instant out of three |
| S13 | The bag is about 10 px, right next to the black guitar case that is always in the scene; the owner is still walking at t1–t2. | **bad board**: object too small at CAVIAR's 384×288, next to a permanent look-alike |
| S14 | The bag left by the orange chairs cannot be told apart from the furniture, even by eye. | **bad board**: event not visible |
| S15 | The bag is a dot near the desk. **The owner walks around the hall during the whole window** (the clip's truth: placed at 20.4 s, picked up again at 40.9 s). | **expectation debatable**: "left with no one attending it" is not true while the owner is in view |
| S17 | The bag is hidden behind an armchair (manual truth); nothing is visible. | **bad board**: event not visible |
| S18 | The window (0–10 s) catches the fight only at t3 (9.8 s), as two small grappling figures; at t2 someone crouches on the floor. | **bad board**: window badly placed; PERSON_DOWN is defensible |

- **Of the 7 failures:** 1 is a Gemini error (S09, on a borderline board), 4 are bad boards (S13, S14, S17, S18) and 2 are debatable expectations (S04, S15).
- **Counting only boards where the event is visible and the expectation holds, Gemini is right on 11 of 12.**
- **The weak point for objects is not Gemini but the board:** CAVIAR objects are 5–15 px, and a 10 s window cannot show "left behind".

## 8. Both batches by event type [M]

| Event type | Batch 1 (v1) | Batch 2 (v2) | Together | Note |
|---|---:|---:|---:|---|
| Intrusion (R1, person in the forbidden zone) | 5/6 | 3/3 | **8/9** | the only miss was fixed by question v2 |
| Rule candidate with nothing to report (R2 on quiet cameras, gym) | 4/4 | 4/5 (+ S08 accepted) | **8/9** | S04 debatable |
| Person down (CAVIAR falls) | — | 3/4 | **3/4** | S09 borderline board |
| Object left (CAVIAR) | — | 1/5 | **1/5** | 3 bad boards, 1 debatable |
| Fight (CAVIAR) | — | 0/1 | **0/1** | badly placed window; more fights need CHAD |
| **All** | **9/10** | **11/18** | **20/28** | |

- **Cost over the 28 calls:** 0.05194 USD. That is a mean of 1,220 input tokens, 216 thinking and 35 output, so **0.00186 USD per call** in 2026 and 0.00371 from January 2027.
- **These are small samples, chosen by hand.** They show which kinds of boards work, not rates.

## 9. Sending every V3 window to Gemini [M]

**Calls:** V3's sent windows in 20 minutes (i9_gemini_calls*.json) × 3. **Cost:** at the mean measured over both batches.

| Camera | V3 sent (20 min) | Calls per hour | Flash 2026 | Flash from January 2027 | Share of the operator (1.56 USD/h), 2026 / 2027 |
|---|---:|---:|---:|---:|---|
| G509 (quiet) | 21/120 | 63 | 0.117 | 0.234 | 7 % / 15 % |
| G301 (quiet) | 19/120 | 57 | 0.106 | 0.211 | 7 % / 14 % |
| G299 (gym) | 112/120 | **336** | 0.623 | 1.246 | 40 % / **80 %** |
| G341 (busy) | 119/120 | **357** | 0.662 | 1.324 | 42 % / **85 %** |

- **Every camera stays under the operator, but busy cameras reach 80–85 % of it from January 2027.** This leaves no room for a bigger model, retries or longer thinking.
- **The token means come from 28 boards,** mostly of quiet scenes and CAVIAR. Gym boards used more thinking (163–391 tokens), so busy-camera costs may be underestimated.
- **On CAVIAR this path sends a board near every one of the 14 known events** (V3 sent a window ending within [t − 10 s, t + 60 s] of each, caviar_reach.json).
  - **Transmitted does not mean recognised.** Section 7 shows that falls are mostly recognised (3/4), but objects and fights are not, because a single 10 s window rarely shows them well.

## 10. Left objects: two options (not implemented)

**(a) A time rule: an object still, with no person near it, for N seconds.**
- **How:** reuse R2's stillness signal and RF-DETR the other way round. A still R2 piece where the detector finds no person in the cell and its neighbours, continuously for N s (for example 60 s), becomes an "object left" candidate. It is sent with the R2 question and an OBJECT_LEFT hint. RF-DETR's bag classes (backpack, handbag, suitcase) can raise its priority but cannot be required: CAVIAR's bags are too small for it.
- **For:** built from existing parts (stillness.py, person_detect.py, the registry), deterministic, testable offline, and it tells Gemini when the owner is gone.
- **Against:**
  - Ghosts and still background with nobody near are exactly R2's false alarms (14 of 20 "nothing visible", R2_STILL.md), so many candidates go to Gemini.
  - It cannot be validated on CAVIAR: 8 of the 9 object events happen less than 30 s before the clip ends (caviar_reach.json).

**(b) A board that covers more time: before the placement, then 30–60 s after.**
- **How:** instants taken from a longer local buffer, for example 10 s before the still run started, at its start, then 30 and 60 s later. The board shows the owner with the bag, then the bag alone.
- **For:** it gives Gemini the story ("someone put it there and left"), which a 10 s window cannot.
- **Against:**
  - It still needs a trigger, so it does not replace (a).
  - It needs a buffer of 60–90 s of native frames (ARCHITECTURE.md planned 30 s), and changes to planche.compose.
  - CAVIAR objects stay 5–15 px whatever the timing.

**Recommendation for 11 December: (a) as the trigger, with one change taken from (b).** Replace the board's first instant by a frame from just before the still run started, so that Gemini sees the before and the after. It is the most reliable because the rule, not Gemini, carries the "nobody near for N s" condition, which Gemini cannot see in one window. It is also the simplest: one new branch in the existing R2 path and one optional instant in compose.

## 11. The conflict between R2's person confirmation and left objects

R2's person confirmation (section 3) drops every R2 candidate without a person, which is exactly the left-object case.

**Proposal: branch R2 on the detector's answer instead of filtering on it.**
- **Person in the piece:** a "person still" candidate, R2 question, PERSON_DOWN or NOTHING expected. This is today's confirmed path.
- **No person in the piece, still for at least N s (option a):** an "object left" candidate, with a longer dwell (60 s instead of 30) to thin out ghosts, and a per-camera hourly cap so that a ghost storm cannot flood Gemini.
- **Neither yet:** wait. Nothing is dropped silently; what is waiting is visible in the registry.

**This needs:**
- an `r2_route` hook in incidents.process returning "person", "object" or "wait" (instead of the boolean `r2_confirm`);
- a per-piece timer of "no person since";
- a `cls` ("immobile_person" or "object_left") carried to `plan_calls` so that the question can say which.

Not implemented.

## Files

- **Code:**
  - `src/security_augmented/triage_gemini.py`: question v2, `apply_answers`.
  - `src/security_augmented/incidents.py`: `r2_confirm`.
  - `src/security_augmented/chain.py`: `r2_confirm`; the `rejected` list.
- **Tests:** `tests/test_triage_gemini.py`, `tests/test_chain.py`.
- **Scripts:** `i9_gemini_calls.py` (`--r2-confirm`, measured-token costs), `caviar_reach.py`, `gemini_second_batch.py`.
- **Zones:** `zones/G341_demo.json`, `zones/G423_demo.json`.
