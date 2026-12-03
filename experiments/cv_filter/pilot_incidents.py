"""Replay the real pilot (ARCHITECTURE.md 11) from its archived answers and call journals, with the current code,
and list every incident: class, anchor cells, times and the windows it holds. Asks nothing: a call missing from the
journal stops the script.

    .venv/bin/python experiments/cv_filter/pilot_incidents.py   ->  experiments/cv_filter/gemini_pilot_incidents.json
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import send_common as sc  # noqa: E402

RUN = HERE / "pilot"
US = 1_000_000


def never(call):
    raise SystemExit(f"not in the journal, nothing is asked: {call.key}")


def main():
    m = json.loads((RUN / "manifest.json").read_text())
    out = {"from": "experiments/cv_filter/pilot (answers.jsonl, journal_<source>.jsonl)", "sources": []}
    for s in m["sources"]:
        sender = sc.Sender(never, RUN / "answers.jsonl", 0.0, lambda c: 0.0, "gemini-3.6-flash")
        reg, log = sc.run_source(s["calls"], sender, journal=RUN / f"journal_{s['name']}.jsonl")
        assert sender.asked == 0
        incs = []
        for i in reg.incidents:
            incs.append({"id": i.id, "class": i.cls, "anchor": i.anchor, "full_frame": i.full_frame,
                         "source": i.source, "opened_s": i.opened_us / US, "last_end_s": i.last_end_us / US,
                         "first_notification_s": i.notifications[0]["at_us"] / US,
                         "first_notification": i.notifications[0]["kind"],
                         "windows": [{"window": e["window"], "start_s": e["start_us"] / US, "end_s": e["end_us"] / US,
                                      "cells": e["cells"], "rule": e["rule"], "full_frame": e.get("full_frame", False),
                                      "received_s": e["clock"]["incident_us"] / US} for e in i.evidence]})
        out["sources"].append({"source": s["name"], "incidents": incs})
        print(f"{s['name']}: {len(incs)} incidents")
    (HERE / "gemini_pilot_incidents.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
