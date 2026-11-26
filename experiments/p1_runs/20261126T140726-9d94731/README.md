# ABORTED — do not score

Full P1 set started 2026-11-26 14:07:26 at commit 9d94731 (rules `p1_rules.json` + `p1_rules_correction_1.json`).
Stopped by hand at about 14:13 because the API credit was running out (about $10 left).

State when stopped: 10 run folders have a `meta.json`. Four finished (exit 0): LeftBox and LeftBag, both arms of
repeat 1. Six were killed (exit 143): Rest_FallOnFloor, LeftBag_PickedUp and LeftBag_AtChair, both arms. Three more
(Walk2 in both arms, TwoEnterShop1front treatment) had started and have no `meta.json`. The launcher log is
`experiments/p1_runs/p1_full.log`.

This set is incomplete and is not P1: `p1_score.py` refuses any set whose README starts with "# ABORTED".
The reduced P1 that replaces it is defined in `experiments/architecture_audit/p1_rules_correction_2.json`.
Its runs must be new; none of the runs in this folder count toward it.

## Update (2026-11-26, after the reduced P1)

The stop did not hold. The launcher was running under `nohup`, so only the runs in flight were killed (exit 143); xargs went on
with the queue. By 15:05 all 96 runs had folders: 90 finished with exit 0. From about 15:01 in repeat 3, Gemini answered
HTTP 402 (credit exhausted), and runs then finished in seconds with failed evidence and still exit 0. The finished runs cost
about $9.36 at launch rates (`p1_score.py --spent`); the cost of the killed ones is not recorded. This set ran alongside the
reduced P1 (14:32–14:58), which contains no 402 error. The set stays ABORTED and is never scored.
