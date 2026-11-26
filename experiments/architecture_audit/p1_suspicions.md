# P1 reduced: the 9 suspicion inspections (treatment arm), offline

Source: `experiments/p1_runs/reduced-20261126T143202-0bd6e32` (commit `0bd6e32`). No model call was made for this analysis.
Truth: KPI XML (`experiments/kpi/rules.json`) for LeftBag_*; `experiments/kpi/heldout_truth.json` for Browse2.
Frames to look at: `experiments/p1_runs/reduced-20261126T143202-0bd6e32/suspicion_frames/<video>/`. They are local only and not
committed, because the footage is third-party.

## Table

| Suspicion (first look) | Real event? (truth) | Inspection asked (250 ms frames) | Perception answered | Verification verdict | Why not resolved |
|---|---|---|---|---|---|
| PickedUp, `object_removed?` 40.0–41.0 s | **yes**, removal at 40.88 s | r1 and r3: 39.5–41.5 s; r2: 40.0–41.0 s. "Does the person lift the dark bag off the floor?" | all 3 repeats: **`object_removed`**, e.g. "bends down, touches, and lifts the dark bag off the floor… carrying it away" | **unsupported** in all 3 ("refuting the claim that evidence … is insufficient") | **It saw the removal; Verification judged the wrong question.** The code would have accepted `supported` (see below). |
| AtChair, `object_removed?` 34.5–36.5 s | **yes**, removal at 37.20 s | r1: 32–37 s (repaired); r2: 33–38 s; r3: 34–37 s. "Does the person grasp and lift the bag?" | all 3 repeats: `insufficient_evidence` (suspecting `object_removed`), "hand contact… not clearly visible" / "occlusion". In r1 it also returned `object_disappeared`: the bag is gone after F15. | first `supported` (of the insufficiency) was rejected; final verdict **insufficient** | **The answer did not see the grasp.** The `supported` attempts were rejected at `agents.py:1569` (`CorroborationRequired`): no new observation of category `object_removed`. |
| Browse2, `object_placed?` 30.0–31.0 s | **no** reference event (the case is already on the floor) | first request 25.0–30.0 s refused (`inspection_outside_candidate`, `agents.py:1403`: it ends where the citation starts); then 26.0–30.5 s or 26.0–31.0 s (repaired) | all 3 repeats: `insufficient_evidence`, "the case is already on the floor… setting down is not visible" | **insufficient** in all 3 (r2, r3: `supported` attempts rejected at `agents.py:1569` first) | **The suspicion was false.** Leaving it unresolved is correct. |

All 9 suspicions reached the guard as "unclear" in both arms, so nothing was lost.

## The PickedUp case in detail

- **Context.** Verification's context for a suspicion only adds `"suspected_category": "object_removed"` (`agents.py:1228-1229`). Nothing tells the model that its verdict now answers "did the suspected event happen?".
- **What the model did.** It judged the observation's own claim, "the evidence is insufficient":
  - in PickedUp it answered *unsupported* after seeing the lift;
  - in AtChair and Browse2 it answered *supported*, meaning "yes, it is insufficient".
- **What the code would have accepted.** For a suspicion, `verdict()` uses the suspected category (`agents.py:1513-1516`). In all 3 PickedUp repeats the new observation passes every check at `agents.py:1561-1571`:
  - its category is `object_removed`;
  - it comes from a new inspection and has frames the suspicion does not cite;
  - the `same_event` correspondence was validated, with a shared frame.
- `object_removed` is not a visibility transition, so no before/after pair is required. A `supported` verdict citing that observation would have resolved the suspicion as a removal, 3 times out of 3.

## What the evidence points to (one change)

Tell Verification, in its context or instructions for a suspicion slot, what the verdict means:

- *supported* = the suspected category happened (cite the new observation of that category);
- *unsupported* = new evidence shows it did not happen;
- *insufficient* = still not visible.

It would have resolved PickedUp (3/3). It would change nothing in AtChair, where Perception did not see the grasp, or in Browse2, where the suspicion was false. That is 3 of 9 cases (1 of 3 suspicions), small n. It is a prompt change, so it would need its own frozen test; it is not implemented.
