"""Acceptance of step 1 (ARCHITECTURE.md version 1, section 13.1): the hybrid path on 20 minutes of G509 (demo zone,
R1 checked by RF-DETR Nano) and of G299 (committed configuration), with a FAKE client. Nothing is sent anywhere.
Development cameras only.

    .venv/bin/python experiments/cv_filter/hybrid_dry_run.py

Checks, per camera:
  - V3 windows: 21 on G509, 112 on G299 (i9_gemini_calls*.json); windows claimed by a rule alone counted on top;
  - one call per key; two chain runs identical (result and board bytes); two replays identical;
  - restart: a second replay on the same call journal asks nothing;
  - G509: the first intrusion's pre-alert is at 190 s, before any answer, and stays (open, same time) after an empty,
    a late (over 15 s) and an invalid answer.
Boards go to data/meva/chain/hybrid_<camera>/ and to data/boards/<camera>/<sha256>.jpg (the path the incidents carry;
both local, gitignored); the summary, without images, to
experiments/cv_filter/hybrid_dry_run.json.
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))
import arch_chain as ac  # noqa: E402

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.chain import ChainConfig, run  # noqa: E402
from security_augmented.hybrid import CallJournal, plan, replay, store_boards  # noqa: E402

T0, T1 = 0, 1200
CASES = [("G509", True, 21), ("G299", False, 112)]  # camera, demo zone and R1 check, expected V3 windows
SESSION = "dry-run"


def fake(kind):
    """Fake client: every answer empty (no finding), 4 s; 'late': 16 s (over the 15 s limit); 'invalid': not JSON."""
    def answer(call):
        if kind == "late":
            return {"text": json.dumps({"findings": [], "summary": "late"}), "latency_ms": 16_000}
        if kind == "invalid":
            return {"text": "{\"findings\": [", "latency_ms": 3_000}
        return {"text": json.dumps({"findings": [], "summary": "nothing"}), "latency_ms": 4_000}
    return answer


def main():
    out = {"step": "ARCHITECTURE.md version 1, step 1 (hybrid path), dry run with a fake client",
           "window_s": [T0, T1], "client": "fake: empty answers, 4 s", "cameras": {}}
    ok = True
    for cam, demo, expected_v3 in CASES:
        assert cam not in ac.TEST_CAMERAS
        entry, frames, frame_at, size, zone, clock = ac.clip_inputs(cam, T0, T1, demo_zone=demo)
        cfg = ChainConfig(camera=cam, filter=ac.V3, zone=zone, clock_start_s=clock, source_size=size,
                          r1_confirm=demo, hybrid=True)
        a, boards_a = run(frames, (T1 - T0) * US, frame_at, cfg)
        b, boards_b = run(frames, (T1 - T0) * US, frame_at, cfg)
        ac.save(a, boards_a, f"hybrid_{cam}_{T0:04d}-{T1:04d}")
        store_boards(a, boards_a, HERE.parents[1])  # data/boards/<camera>/<sha256>.jpg, the path incidents carry
        calls = plan(a, SESSION)
        h = a["hybrid"]
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / "calls.jsonl"
            asked = []
            reg1, log1 = replay(calls, lambda c: asked.append(c.key) or fake("empty")(c), journal=CallJournal(journal))
            reg2, log2 = replay(plan(a, SESSION), fake("empty"))
            again = []
            reg3, log3 = replay(plan(a, SESSION), lambda c: again.append(c.key) or fake("empty")(c),
                                journal=CallJournal(journal))
        roles = {}
        for c in calls:
            for r in c.reasons:
                roles[r] = roles.get(r, 0) + 1
        row = {"zone": "demo (NOT VALIDATED)" if demo else "committed (none)", "r1_detector": demo,
               "windows": a["windows"], "v3_windows": h["v3_windows"], "expected_v3_windows": expected_v3,
               "rule_only_windows": h["rule_only_windows"], "calls": len(calls), "calls_per_hour": len(calls) * 3,
               "calls_by_reason": roles, "unique_keys": len({c.key for c in calls}) == len(calls),
               "two_chain_runs_identical": a == b and boards_a == boards_b,
               "two_replays_identical": reg1.to_json() == reg2.to_json() and log1 == log2,
               "restart_asks": len(again), "first_replay_asks": len(asked),
               "object_pending_pieces": len(h["object_pending"]),
               "pieces_not_shown": log1["not_shown"], "max_wait_s": log1["max_wait_us"] / US,
               "degraded_s": log1["degraded_s"], "not_judged": len(log1["not_judged"]),
               "incidents": [{"id": i.id, "cls": i.cls, "anchor": i.anchor, "opened_s": i.opened_us / US,
                              "pre_alert_at_s": None if i.pre_alert_at_us is None else i.pre_alert_at_us / US,
                              "verification": i.verification, "windows": [e["window"] for e in i.evidence],
                              "notifications": [[n["kind"], n["at_us"] / US] for n in i.notifications]}
                             for i in reg1.incidents]}
        row_ok = (row["v3_windows"] == expected_v3 and row["unique_keys"] and row["two_chain_runs_identical"]
                  and row["two_replays_identical"] and row["restart_asks"] == 0 and row["first_replay_asks"] == len(calls))
        if cam == "G509":
            checks = {}
            for kind in ("empty", "late", "invalid"):
                reg, log = replay(plan(a, SESSION), fake(kind))
                first = min((i for i in reg.incidents if i.cls == "intrusion"), key=lambda i: i.opened_us)
                answers = [n["at_us"] for i in reg.incidents for n in i.notifications if n["kind"] == "label"]
                checks[kind] = {"pre_alert_at_s": first.pre_alert_at_us / US, "state": first.state,
                                "verification": first.verification, "intrusions": sum(i.cls == "intrusion"
                                                                                      for i in reg.incidents),
                                "not_judged": len(log["not_judged"]), "attempts": log["attempts"],
                                "pre_alert_before_any_answer": all(first.pre_alert_at_us < t for t in answers)}
            row["pre_alert_checks"] = checks
            row_ok &= all(c["pre_alert_at_s"] == 190.0 and c["state"] == "open" and c["pre_alert_before_any_answer"]
                          for c in checks.values())
        row["accepted"] = row_ok
        ok &= row_ok
        out["cameras"][cam] = row
        print(cam, "| V3", row["v3_windows"], "expected", expected_v3, "| rule only", row["rule_only_windows"],
              "| calls", len(calls), roles, "| identical", row["two_chain_runs_identical"], row["two_replays_identical"],
              "| restart asks", row["restart_asks"], "| accepted", row_ok, flush=True)
    out["accepted"] = ok
    (HERE / "hybrid_dry_run.json").write_text(json.dumps(out, indent=1) + "\n")
    if not ok:
        raise SystemExit("acceptance failed")


if __name__ == "__main__":
    main()
