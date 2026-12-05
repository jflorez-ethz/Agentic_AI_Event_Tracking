"""Scoring and the run log of a perception run (design 2026-12-04, section 9).

Scoring is on what the guard was shown, when it was shown: the pieces of a card's release, then of each
attached alert, update and follow-up as it was delivered. Never the final span from incidents.json.

- A label is found when an alert of a matching kind on its camera shows a piece that overlaps the label's
  span widened by 10 s on each side (perception works in 10-second pieces).
- Time to alert is the moment the guard can see the first such piece, minus the label's start.
- Cards that match no label are listed apart, to be checked by eye; they are not counted as false alerts.
- A look-alike with no alert at all says "no alert"; a real event with none is "missed by perception".
- A look-alike found only through updates of a card the guard already had for another event is "absorbed":
  shown, but nobody decided on it, so it is counted apart from right and wrong (correct is None).

run_log.jsonl has one line per card, and score() recomputes every KPI from those lines and the labels.

Joining with the perception registry (site rules design, section 9): each card and follow-up row carries the
perception chain's incident ids as written (`perception_alert_ids`; a hint card has none and carries the keys of
its hints in `perception_hint_keys`), and next to each wall-clock time the video time in microseconds
(`perception_time_us`, `guard_visible_us`, and `at_us`, `visible_us`, `spans_us` in `shown`). The wall-clock
strings are cut to the second, so the exact times come from the adapter (PerceptionDetector.join_index());
without it they are None.

Site rules (site rules design, section 5): each card and follow-up row says who explained a dismissed alert
(`explained_by`: agent, rule, rule+agent, or nothing) and by which rule (`rule_id`). The summary counts them.
An explained alert keeps the verdict name `dismiss`, so every number above keeps its meaning. The fields are
written whether or not a run used rules: without rules, a dismissal is explained by the agent.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from cctv_playground.perception import URGENT, is_hint, is_hint_id

TOLERANCE_S = 10
# Label type -> the card kinds that find it. Perception has no vehicle class: zone kinds find both.
FINDS = {
    "after_hours_person": {"after_hours_person", "after_hours_activity"},
    "after_hours_vehicle": {"after_hours_person", "after_hours_activity"},
    "person_down": {"person_down"},
    "fight": {"fight"},
    "unattended_object": {"unattended_object"},
}


def _t(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def _iso(t: datetime | None) -> str | None:
    return t.isoformat() if t is not None else None


def _first_id(candidate: dict) -> str:
    return candidate["candidate_id"].split("#")[0]


def _route(alert: dict) -> str | None:
    return alert.get("route") or alert["candidate"].get("route")


def _reached(alert: dict, by_id: dict) -> bool:
    if alert["verdict"] == "escalate":
        return True
    return alert["verdict"] == "linked" and by_id.get(alert.get("linked_to"), {}).get("verdict") == "escalate"


def _alert_ids(candidates: list[dict]) -> list[str]:
    """The perception chain's incident ids, as written in incidents.json. A hint has none."""
    return list(dict.fromkeys(c["perception"]["id"] for c in candidates
                              if (c.get("perception") or {}).get("id") and not is_hint(c)))


def _hint_keys(entries: list[dict]) -> list[str]:
    return list(dict.fromkeys(key for e in entries for key in e.get("hint_keys") or []))


def explained_by(row: dict) -> str | None:
    """Who explained a dismissed alert or row: "rule" (no agent call), "rule+agent" or "agent". Nothing for an
    alert that was not dismissed. An alert or a row written before the site rules existed holds no such field:
    its dismissal was the agent's."""
    if row.get("verdict") != "dismiss":
        return None
    return row.get("explained_by") or "agent"


def _triaged(alert: dict, by_id: dict, stats: dict | None, join: dict | None = None) -> dict:
    """One triaged row (a card's release or a follow-up) with the time the guard could see it."""
    cid = alert["candidate"]["candidate_id"]
    by = explained_by(alert)
    s = (stats or {}).get(cid) or {}
    j = (join or {}).get(cid) or {}
    released = _t(alert["candidate"]["detected_at"])
    visible, visible_us = None, None
    if _route(alert) == "shown_first":
        visible, visible_us = released, j.get("at_us")
    elif _reached(alert, by_id):
        visible = released + timedelta(seconds=s.get("seconds") or 0)
        visible_us = j["at_us"] + round((s.get("seconds") or 0) * 1_000_000) if j.get("at_us") is not None else None
    return {
        "alert": alert["id"], "candidate_id": cid, "perception_time": alert["candidate"]["detected_at"],
        "guard_visible": _iso(visible), "agent_s": s.get("seconds"), "verdict": alert["verdict"],
        "priority": alert["priority"],
        "dismissed_by": ("rule" if by == "rule" else "agent") if alert["verdict"] == "dismiss" else None,
        "reason": alert.get("reason"), "tools": [step["tool"] for step in alert.get("trace") or []],
        "cost_usd": s.get("cost_usd") if stats is not None else None,
        "perception_alert_ids": _alert_ids([alert["candidate"]]), "perception_hint_keys": _hint_keys([j]),
        "perception_time_us": j.get("at_us"), "guard_visible_us": visible_us,
        "explained_by": by, "rule_id": alert.get("rule_id") if by in ("rule", "rule+agent") else None,
        # 5 December 2026: who answered for this row (agentlab.providers), only for agent runs that record it
        **({"agent_provider": s["provider"], "agent_models": s.get("models_used") or [],
            "agent_budget_stop": bool(s.get("budget_stop"))} if "provider" in s else {}),
    }


def card_rows(alerts: list[dict], stats: dict | None, join: dict | None = None) -> list[dict]:
    """One row per card (an alert that is not a follow-up), from AlertStore.all().
    join: PerceptionDetector.join_index(), for the exact video times and the hint keys (None: they stay empty)."""
    join = join or {}
    by_id = {a["id"]: a for a in alerts}
    follow_ups: dict[str, list[dict]] = {}
    for a in alerts:
        if a.get("follows"):
            follow_ups.setdefault(a["follows"], []).append(a)
    rows = []
    for card in alerts:
        if card.get("follows"):
            continue
        own = _triaged(card, by_id, stats, join)
        follows = [_triaged(a, by_id, stats, join) for a in follow_ups.get(card["id"], [])]
        triaged = [(own, card["candidate"])] + list(zip(follows, (a["candidate"] for a in follow_ups.get(card["id"], []))))

        def latest_row(u: datetime) -> dict:
            """The card's latest triaged row released at or before u (its visible time and verdict count)."""
            before = [r for r, _ in triaged if _t(r["perception_time"]) <= u]
            return max(before, key=lambda r: _t(r["perception_time"])) if before else own

        def pieces_us(item_id: str | None) -> list | None:
            return (join.get(item_id) or {}).get("pieces_us")

        own_id = card["candidate"]["candidate_id"]
        shown = [{"row": "release", "at": own["perception_time"], "visible": own["guard_visible"],
                  "verdict": own["verdict"], "spans": card["candidate"].get("perception", {}).get("pieces", []),
                  "at_us": own["perception_time_us"], "visible_us": own["guard_visible_us"],
                  "spans_us": pieces_us(own_id)}]
        later = [("attach", c["detected_at"], c.get("perception", {}).get("pieces", []), c["candidate_id"])
                 for c in card.get("attached", [])]
        later += [("update", u.get("at") or u["site_time"], u.get("perception", {}).get("pieces", []), u.get("update_id"))
                  for u in card.get("updates", [])]
        for row, at, pieces, item_id in later:
            last = latest_row(_t(at))
            v = _t(last["guard_visible"]) if last["guard_visible"] else None
            at_us, v_us = (join.get(item_id) or {}).get("at_us"), last["guard_visible_us"]
            shown.append({"row": row, "at": at, "visible": _iso(max(_t(at), v)) if v else None,
                          "verdict": last["verdict"], "spans": pieces, "at_us": at_us,
                          "visible_us": max(at_us, v_us) if v and at_us is not None and v_us is not None else None,
                          "spans_us": pieces_us(item_id)})
        for f, c in triaged[1:]:
            shown.append({"row": "follow_up", "at": f["perception_time"], "visible": f["guard_visible"],
                          "verdict": f["verdict"], "spans": c.get("perception", {}).get("pieces", []),
                          "at_us": f["perception_time_us"], "visible_us": f["guard_visible_us"],
                          "spans_us": pieces_us(c["candidate_id"])})
        shown.sort(key=lambda s: _t(s["at"]))  # stable: the release stays first

        candidates = [card["candidate"], *card.get("attached", []), *(a["candidate"] for a in follow_ups.get(card["id"], []))]
        costs = [r["cost_usd"] for r in [own, *follows] if r["cost_usd"] is not None]
        rows.append({
            "card": card["id"],
            "perception_ids": list(dict.fromkeys(_first_id(c) for c in [card["candidate"], *card.get("attached", [])])),
            "camera": card["candidate"]["camera_id"], "kind": card["candidate"]["kind"],
            "kinds": list(dict.fromkeys(c["kind"] for c in candidates)), "title": card.get("title"),
            "route": _route(card), "perception_time": own["perception_time"], "guard_visible": own["guard_visible"],
            "agent_s": own["agent_s"], "verdict": own["verdict"], "priority": own["priority"],
            "dismissed_by": own["dismissed_by"], "reason": own["reason"], "tools": own["tools"],
            "cost_usd": round(sum(costs), 6) if stats is not None else None,
            "follow_ups": follows, "shown": shown, "matched_labels": [],
            "perception_alert_ids": _alert_ids([card["candidate"], *card.get("attached", [])]),
            "perception_hint_keys": _hint_keys([join.get(own_id) or {}] + [join.get(u.get("update_id")) or {}
                                                                          for u in card.get("updates", [])]),
            "perception_time_us": own["perception_time_us"], "guard_visible_us": own["guard_visible_us"],
            "explained_by": own["explained_by"], "rule_id": own["rule_id"],
            # the agent's provider and models of the card's own triage (agent runs that record them only)
            **{k: own[k] for k in ("agent_provider", "agent_models", "agent_budget_stop") if k in own},
        })
    return rows


def _overlaps(span: list[str], label, tolerance_s: float) -> bool:
    tol = timedelta(seconds=tolerance_s)
    return _t(span[0]) <= label.end + tol and _t(span[1]) >= label.start - tol


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def score(rows: list[dict], labels: list, tolerance_s: float = TOLERANCE_S) -> dict:
    """KPIs from the card rows and the labels. Fills each row's matched_labels."""
    for row in rows:
        row["matched_labels"] = []
    events = []
    for label in sorted(labels, key=lambda l: l.start):
        finders = FINDS.get(label.type, {label.type})
        cards, hits = [], []  # hits: (visible time or None, verdict, row type) of every overlapping entry
        for row in rows:
            if row["camera"] != label.camera_id or not finders & set(row["kinds"]):
                continue
            found = [s for s in row["shown"] if any(_overlaps(span, label, tolerance_s) for span in s["spans"])]
            if found:
                cards.append(row["card"])
                row["matched_labels"].append(label.id)
                hits += [(_t(s["visible"]) if s["visible"] else None, s["verdict"], s["row"]) for s in found]
        seen = sorted((v, verdict, row) for v, verdict, row in hits if v is not None)
        tta = round((seen[0][0] - label.start).total_seconds(), 2) if seen else None
        absorbed = bool(seen) and not label.real and all(row == "update" for _, _, row in seen)
        if absorbed:
            verdict = "absorbed"
        elif seen:
            verdict = seen[0][1]
        elif hits:
            verdict = hits[0][1]
        else:
            verdict = "missed by perception" if label.real else "no alert"
        events.append({"event": label.id, "camera": label.camera_id, "type": label.type,
                       "first_seen": f"{label.start:%H:%M:%S}", "real": label.real, "verdict": verdict,
                       "reached_a_person": bool(seen), "correct": None if absorbed else bool(seen) == label.real,
                       "time_to_alert_s": tta, "cards": cards})

    triaged = [r for row in rows for r in [row, *row["follow_ups"]]]
    sent = sum(1 for r in triaged if r["guard_visible"])
    candidates = sum(len(row["perception_ids"]) + len(row["follow_ups"]) for row in rows)
    # Object hints are not perception alerts: the baseline is what the perception chain alone would show.
    perception_alerts = len({pid for row in rows for pid in row["perception_ids"] if not is_hint_id(pid)})
    cards_reaching = sum(1 for row in rows if row["guard_visible"] or any(f["guard_visible"] for f in row["follow_ups"]))
    real = [e for e in events if e["real"]]
    urgent = [e for e in real if e["type"] in URGENT]
    tta = sorted(e["time_to_alert_s"] for e in events if e["reached_a_person"] and e["time_to_alert_s"] is not None)
    costs = [row["cost_usd"] for row in rows if row["cost_usd"] is not None]
    unmatched = [{k: row[k] for k in ("card", "camera", "title", "route", "perception_time", "verdict", "reason")}
                 for row in rows if not row["matched_labels"]]
    summary = {
        "perception_alerts": perception_alerts,
        "candidates": candidates,
        "cards": len(rows),
        "follow_ups": sum(len(row["follow_ups"]) for row in rows),
        "updates": sum(1 for row in rows for s in row["shown"] if s["row"] == "update"),
        "alerts_sent_to_a_person": sent,
        "alerts_reduction_pct": round(100 * (1 - sent / candidates), 1) if candidates else None,
        "cards_reaching_a_person": cards_reaching,
        "reduction_vs_perception_pct":
            round(100 * (1 - cards_reaching / perception_alerts), 1) if perception_alerts else None,
        "real_events_kept_pct": _pct(sum(1 for e in real if e["reached_a_person"]), len(real)),
        "urgent_events_kept_pct": _pct(sum(1 for e in urgent if e["reached_a_person"]), len(urgent)),
        "missed_urgent_events": sum(1 for e in urgent if not e["reached_a_person"]),
        "median_time_to_alert_s": tta[len(tta) // 2] if tta else None,
        "unmatched_cards": len(unmatched),
        "agent_cost_usd": round(sum(costs), 6) if costs else None,
        # Site rules: rows a rule explained (alone, or with the agent's video check), rows the agent explained
        # by itself, and rows written with no agent call at all.
        "explained_by_rule": sum(1 for r in triaged if explained_by(r) in ("rule", "rule+agent")),
        "explained_by_agent": sum(1 for r in triaged if explained_by(r) == "agent"),
        "agent_calls_saved": sum(1 for r in triaged if explained_by(r) == "rule"),
    }
    return {"summary": summary, "events": events, "unmatched": unmatched}


def write(path: Path, rows: list[dict]) -> None:
    path = Path(path)
    if path.exists():
        raise SystemExit(f"{path} already exists.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
