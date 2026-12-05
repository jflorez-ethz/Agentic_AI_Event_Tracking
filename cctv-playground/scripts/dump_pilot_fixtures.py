"""Replay the archived perception pilot answers through the perception registry and write the alerts
in the alert format (version 3). No API call: a call missing from the archive stops the script."""
import json
import sys
from datetime import datetime
from pathlib import Path

repo, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(repo / "src"))
sys.path.insert(0, str(repo / "experiments" / "cv_filter"))

import send_common as sc  # noqa: E402
from security_augmented.hybrid import CallJournal, replay  # noqa: E402
from security_augmented.incidents import Registry  # noqa: E402

RUN = repo / "experiments" / "cv_filter" / "pilot"


def never(call):
    raise SystemExit(f"not in the archive, nothing is asked: {call.key}")


manifest = json.loads((RUN / "manifest.json").read_text())
out.mkdir(parents=True, exist_ok=True)
for s in manifest["sources"]:
    sender = sc.Sender(never, RUN / "answers.jsonl", 0.0, lambda c: 0.0, "gemini-3.6-flash")
    calls = [sc.call_of(r) for r in s["calls"]]
    sizes = [c.frame_size for c in calls if c.frame_size]
    # MEVA camera G509 starts at 16:10:00 on 11 March 2018; the other sources have no wall clock.
    origin = datetime(2018, 3, 11, 16, 10, 0) if s["name"] == "G509" else None
    reg = Registry(origin=origin, frame_size=sizes[0] if sizes else None)
    reg, _ = replay(calls, sender, journal=CallJournal(RUN / f"journal_{s['name']}.jsonl"), registry=reg)
    assert sender.asked == 0
    incidents = reg.to_json()
    (out / f"incidents_{s['name']}.json").write_text(json.dumps(incidents, indent=1, ensure_ascii=False))
    (out / f"status_{s['name']}.json").write_text(json.dumps(reg.status_json(), indent=1, ensure_ascii=False))
    kinds = {}
    for i in incidents:
        kinds[i["cls"]] = kinds.get(i["cls"], 0) + 1
    print(f"{s['name']}: {len(calls)} calls, {len(incidents)} alerts {kinds}")
