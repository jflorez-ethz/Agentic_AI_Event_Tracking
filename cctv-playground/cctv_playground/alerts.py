"""The alert inbox: append-only JSON-lines files shared by the runner and the screen.

alerts.jsonl     one line per triaged candidate (escalated, dismissed or linked)
updates.jsonl    one line per later change to an alert, merged by all() in file order:
                   agent       the agent's findings on an alert shown first (its fields replace the alert's)
                   attach      a perception alert of the same event, added to the card
                   perception  a later piece, answer or label of the perception alert
decisions.jsonl  one line per guard decision (approve or dismiss)
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


UPDATE_KINDS = ("agent", "attach", "perception")


class AlertStore:
    def __init__(self, runtime_dir: str | Path):
        self.dir = Path(runtime_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.alerts_path = self.dir / "alerts.jsonl"
        self.decisions_path = self.dir / "decisions.jsonl"
        self.updates_path = self.dir / "updates.jsonl"

    @staticmethod
    def _read(path: Path) -> list[dict]:
        if not path.exists():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass  # a line still being written
        return rows

    @staticmethod
    def _append(path: Path, row: dict) -> None:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")

    def add(self, candidate: dict, verdict: dict, trace: list[dict], created_site_time: datetime) -> dict:
        alert = {
            "id": f"A-{len(self._read(self.alerts_path)) + 1:03d}",
            "created": created_site_time.isoformat(timespec="seconds"),
            "candidate": candidate,
            **verdict,
            "trace": trace,
        }
        self._append(self.alerts_path, alert)
        return alert

    def update(self, alert_id: str, kind: str, fields: dict, site_time: datetime) -> dict:
        """Append one update row for an alert; the alert's own line is never rewritten."""
        if kind not in UPDATE_KINDS:
            raise ValueError(f"Unknown update kind '{kind}'; use one of {', '.join(UPDATE_KINDS)}.")
        clash = set(fields) & {"alert_id", "kind", "site_time"}
        if clash:
            raise ValueError(f"Update fields may not set {', '.join(sorted(clash))}.")
        if alert_id not in {a["id"] for a in self._read(self.alerts_path)}:
            raise ValueError(f"No alert {alert_id} to update.")
        row = {"alert_id": alert_id, "kind": kind, "site_time": site_time.isoformat(timespec="seconds"), **fields}
        self._append(self.updates_path, row)
        return row

    def decide(self, alert_id: str, decision: str, site_time: datetime, note: str = "") -> None:
        self._append(self.decisions_path, {"alert_id": alert_id, "decision": decision,
                                           "site_time": site_time.isoformat(timespec="seconds"), "note": note})

    def _merged(self) -> list[dict]:
        alerts = self._read(self.alerts_path)
        by_id = {a["id"]: a for a in alerts}
        for row in self._read(self.updates_path):
            alert = by_id.get(row["alert_id"])
            if alert is None:
                continue
            fields = {k: v for k, v in row.items() if k not in ("alert_id", "kind", "site_time")}
            if row["kind"] == "agent":
                alert.update(fields)
                alert["updated"] = row["site_time"]
            elif row["kind"] == "attach":
                alert.setdefault("attached", []).append(fields["candidate"])
                alert["title"] = fields.get("title", alert.get("title"))
                alert["priority"] = fields.get("priority", alert.get("priority"))
            elif row["kind"] == "perception":
                alert.setdefault("updates", []).append({"site_time": row["site_time"], **fields})
        return alerts

    def all(self) -> list[dict]:
        decisions = {d["alert_id"]: d for d in self._read(self.decisions_path)}
        out = []
        for alert in self._merged():
            d = decisions.get(alert["id"])
            if alert["verdict"] == "escalate":
                alert["status"] = d["decision"] if d else "pending"
            else:
                alert["status"] = "closed by agent"
            out.append(alert)
        return out

    def open_alerts(self) -> list[dict]:
        return [a for a in self.all() if a["verdict"] == "escalate" and a["status"] in ("pending", "approved")]

    def handled_candidates(self) -> set[str]:
        """Candidates triaged, attached to a card, and perception updates applied (so a restart skips them)."""
        out = set()
        for alert in self._merged():
            out.add(alert["candidate"]["candidate_id"])
            out.update(c["candidate_id"] for c in alert.get("attached", []))
            out.update(u["update_id"] for u in alert.get("updates", []) if u.get("update_id"))
        return out

    def card_of(self, candidate_id: str) -> str | None:
        """The card (an alert that is not a follow-up) holding this candidate, as its own or attached."""
        for alert in self._merged():
            if alert.get("follows"):
                continue
            if alert["candidate"]["candidate_id"] == candidate_id or \
                    any(c["candidate_id"] == candidate_id for c in alert.get("attached", [])):
                return alert["id"]
        return None

    def clear(self) -> None:
        for p in (self.alerts_path, self.decisions_path, self.updates_path):
            p.unlink(missing_ok=True)
