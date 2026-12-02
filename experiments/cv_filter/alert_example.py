"""A real G509 intrusion in the alert format (ALERT_FORMAT.md), for the operator screen. Local; nothing is sent.

    .venv/bin/python experiments/cv_filter/alert_example.py     # -> experiments/cv_filter/alert_example_G509.json

The hybrid chain runs on the first 5 minutes of G509 with the demo zone (NOT VALIDATED) and RF-DETR Nano on R1, the
boards are stored at their fixed path (data/boards/G509/<sha256>.jpg), and the calls are answered by a FAKE client
(no finding, 4 s; no Gemini call). The registry has the camera's wall clock (MEVA: 2018-03-11 16:10:00, site local
time, no time zone given by MEVA) and stable ids. Then four operator actions are SIMULATED, as the screen would make
them: display at 191 s, card opened at 200 s, acknowledged at 205 s, closed at 240 s with a reason. The file keeps the
incident before and after these actions, the hybrid window and the camera status.
"""
import datetime
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import arch_chain as ac  # noqa: E402

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.chain import ChainConfig, run  # noqa: E402
from security_augmented.hybrid import plan, replay, store_boards  # noqa: E402
from security_augmented.incidents import ActionLog, IncidentIds, Registry  # noqa: E402

CAM, T1, SESSION = "G509", 300, "alert-example"


def fake(call):
    return {"text": json.dumps({"findings": [], "summary": "FAKE CLIENT: no Gemini call was made."}),
            "latency_ms": 4000}


def main():
    entry, frames, frame_at, size, zone, clock = ac.clip_inputs(CAM, 0, T1, demo_zone=True)
    cfg = ChainConfig(camera=CAM, filter=ac.V3, zone=zone, clock_start_s=clock, source_size=size, r1_confirm=True,
                      hybrid=True)
    res, boards = run(frames, T1 * US, frame_at, cfg)
    stored = store_boards(res, boards, ROOT)
    origin = datetime.datetime.strptime(f"{entry['date']} {entry['start']}", "%Y-%m-%d %H-%M-%S")
    assert origin.hour * 3600 + origin.minute * 60 + origin.second == res["clock_start_s"]
    with tempfile.TemporaryDirectory() as tmp:
        reg = Registry(origin=origin, ids=IncidentIds(Path(tmp) / "ids.json"), session=SESSION,
                       actions=ActionLog(Path(tmp) / "actions.jsonl"))
        reg, log = replay(plan(res, SESSION), fake, registry=reg)
        intr = next(i for i in reg.incidents if i.cls == "intrusion")
        before = next(d for d in reg.to_json() if d["id"] == intr.id)
        reg.displayed(intr.id, 191 * US)
        reg.card_opened(intr.id, 200 * US)
        reg.acknowledge(intr.id, "operator-demo", 205 * US)
        reg.close(intr.id, "operator-demo", 240 * US, "Demonstration: walker on the stairs, no action needed")
        after = next(d for d in reg.to_json() if d["id"] == intr.id)
        status = reg.status_json()
    win = next(e for e in res["hybrid"]["windows"] if e["window"] == intr.evidence[0]["window"])
    out = {"note": "Chain and registry are real (G509, demo zone NOT VALIDATED, RF-DETR Nano); the answers come from "
                   "a FAKE client (no Gemini call); the operator actions after 'incident' are SIMULATED.",
           "camera": CAM, "origin_wall": origin.isoformat(), "boards_stored": len(stored),
           "incident": before, "incident_after_simulated_operator": after,
           "window": {k: win[k] for k in ("window", "start_us", "end_us", "ready_us", "reasons", "board",
                                           "board_sha256", "regions")},
           "camera_status": status}
    (HERE / "alert_example_G509.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(intr.id, "pre-alert", before["pre_alert_at_us"] / US, "s", before["pre_alert_at_wall"], "| board",
          before["board"]["path"], "| stored", len(stored))


if __name__ == "__main__":
    main()
