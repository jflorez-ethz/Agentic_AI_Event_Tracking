"""Hybrid path (ARCHITECTURE.md, version 1, second draft, sections 4 to 6; step 1 of the plan). Local except for the
optional Gemini adapter, which refuses to exist without explicit authorization; tests use a fake client.

One window, one call (4.1)
  The reasons of a window are pooled before its board is composed: V3 sent it; R1 fired in it (pieces the optional
  detector accepted, and pieces it turned down); a "person still" candidate (an R2 piece where the detector found a
  person) falls in it; an "object" candidate became eligible in it (step 2 produces these; `objects` accepts them).
  A window V3 closed goes if a rule claims it. The call key is (camera, session, window start, question version):
  one key, one call, whatever the reasons, and never two calls for a key, even after a restart (CallJournal).

Zooms (4.2)
  Named Z1-Z3 on the board and in the answer; V is the whole scene. Order: one zoom per R1 piece, then per person
  candidate, then per object candidate, then V3's own cells (still_change, active, motion peak), three at most. A
  piece is shown on every zoom whose covered cells hold one of its cells (planche.covered_cells); a piece without a
  zoom is "not shown" and counted.

Question v3 and answer (4.3)
  Layout, a common base (FIGHT, PERSON_DOWN, OBJECT_LEFT), and one clause per flagged zoom and role. The answer is
  {"findings": [0 to 3 x {"verdict", "region", "reason"}], "summary"}; INTRUSION is allowed only when an R1 clause is
  present, regions are the zooms present and V. The question never says that an event happened.

What each finding does (4.4)
  INTRUSION on a zoom showing an R1 piece      label "confirmed"; if the detector had turned the piece down, it opens
                                               the intrusion now (the detector delays an intrusion, never removes it)
  INTRUSION elsewhere (other zoom, V)          logged "outside zone"; no label, no incident
  no INTRUSION while an R1 piece is shown       label "not_confirmed": the incident and its pre-alert stay
  PERSON_DOWN, FIGHT                           open or feed an incident anchored on the zoom's cells (<= 4), or on the
                                               whole scene for V or a board without zooms
  OBJECT_LEFT on a zoom showing an object      opens an "object left" incident
  OBJECT_LEFT anywhere else                    no alert: logged as a hint for the object automaton (step 2)
  A rejected R1 piece that is never judged (not shown, or no valid answer) opens an intrusion labelled "unverified"
  when that is known: the detector alone can never remove an intrusion.

Failures and degraded mode (4.5)
  Serving order R1, person, object, V3; a request times out after 15 s; one retry, only for a window carrying a rule
  candidate; a window not sent 20 s after its end is "not judged" (object candidates wait instead, and are shown
  "unverified" after 10 minutes); an invalid, truncated or refused answer is a failure. Degraded mode starts after 3
  consecutive not-judged windows or when the oldest waiting request is older than 30 s, and ends with a valid answer
  once nothing waits longer than 30 s. R1 pre-alerts never depend on a call.

Boards: each board is kept at a path fixed by its camera and content, BOARD_DIR/<camera>/<sha256>.jpg (relative to
the repository root; store_boards writes them), whatever script made it. Every signal carries {"path", "sha256",
"window", "zoom"}, and every incident its first signal's board.

What the operator sees (ALERT_FORMAT.md): each incident keeps Gemini's answers about it (class, zoom, sentence,
summary, time), the R1 intrusions included; findings that open nothing (intrusion outside a zone, object hints) and
the camera's status (degraded periods, windows not judged, pieces not shown) are kept in the registry beside the
incidents. Operator actions kept in the registry's ActionLog are replayed at their time.

Clock (6): every time is on the video's axis. A replay with a fake or archived client delivers each answer at its
sending time plus its latency (6.3); the registry records window end, local decision, sending, answer and
registration for each signal.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .incidents import (FIGHT, INTRUSION, MAX_CELLS, OBJECT_LEFT, PERSON_DOWN, Candidate, Registry)

US = 1_000_000
QUESTION_VERSION = "v3"
BOARD_DIR = "data/boards"
ROLES = ("R1", "person", "object")
PRIORITY = {"R1": 0, "person": 1, "object": 2, "V3": 3}
REQUEST_TIMEOUT_US = 15 * US
STALE_US = 20 * US
DEGRADED_FAILURES = 3
DEGRADED_WAIT_US = 30 * US
OBJECT_UNVERIFIED_US = 600 * US
MAX_FINDINGS = 3
BASE_VERDICTS = ("PERSON_DOWN", "FIGHT", "OBJECT_LEFT")
VERDICT_CLASS = {"PERSON_DOWN": PERSON_DOWN, "FIGHT": FIGHT, "OBJECT_LEFT": OBJECT_LEFT}

LAYOUT = ("This is a composite surveillance image. Rows Z1 to Z3 are zooms at full resolution on flagged places, at "
          "three instants t1, t2, t3 (columns); row V is the whole scene at the same instants; empty grey tiles mean "
          "no zoom. ")
BASE = ("In any zoom or in V, report FIGHT if people are hitting, pushing, kicking or wrestling each other, "
        "PERSON_DOWN if a person is lying or collapsed on the ground, and OBJECT_LEFT if an object (bag, box, package) "
        "is left with no one attending it. People standing, walking or sitting, background, furniture and parked "
        "vehicles are not findings. ")
CLAUSES = {
    "R1": ("{z} is a FORBIDDEN ZONE: any person visible in {z} at any instant is an INTRUSION, whatever their number, "
           "size, distance, direction or behaviour; people walking normally, passing through or far away are intruders "
           "too. Report it as INTRUSION with region {z}. "),
    "person": ("In {z}, something has stayed still for at least 30 seconds and a person is there. A person standing, "
               "sitting or waiting there is not a finding; report PERSON_DOWN only if they are lying or collapsed. "),
    "object": ("In {z}, the first instant was taken before; no person has stayed near this place for 60 seconds. "
               "Report OBJECT_LEFT for {z} only if an object absent at the first instant is present afterwards. "),
}
ENDING = ("Judge only what is visible. Answer with the JSON schema only: 'findings', a list of at most 3 items, each "
          "with 'verdict', 'region' (the zoom or V where you see it) and 'reason', one short sentence about what is "
          "visible, an empty list when there is nothing to report; and 'summary', one short sentence about the scene.")


# ---------- union of reasons, per window ----------

def _get(w, name, default=None):
    return w.get(name, default) if isinstance(w, dict) else getattr(w, name, default)


def window_union(ws, reg: Registry, objects: dict | None = None) -> tuple[list[dict], dict]:
    """The windows that go to Gemini, with their reasons and rule pieces, from the filter windows and the registry
    that incidents.process filled (R1 incidents, R1 pieces the detector turned down, R2 triage items with the
    detector's note). objects: window index -> list of cell lists (object candidates, step 2). Returns (entries,
    side) where side counts what is not sent: R2 pieces without a person (waiting for the object automaton) and R2
    pieces never checked by the detector."""
    pieces: dict[int, list] = {}
    for inc in reg.incidents:
        if inc.cls != INTRUSION:
            continue
        for ev in inc.evidence:
            if ev["rule"] == "R1":
                pieces.setdefault(ev["window"], []).append(
                    {"role": "R1", "cells": list(ev["cells"]), "anchor": list(inc.anchor), "rejected": False,
                     "note": ev.get("confirmation")})
    side = {"object_pending": [], "r2_unchecked": []}
    for r in reg.rejected:
        if r["rule"] == "R1":
            pieces.setdefault(r["window"], []).append(
                {"role": "R1", "cells": list(r["cells"]), "anchor": list(r.get("anchor") or r["cells"]),
                 "rejected": True, "note": r.get("confirmation")})
        else:
            side["object_pending"].append({k: r[k] for k in ("window", "cells", "start_us", "end_us")})
    for t in reg.triage:
        note = t.get("confirmation")
        if note is None:
            side["r2_unchecked"].append({k: t[k] for k in ("window", "cells")})
        elif note.get("person"):
            pieces.setdefault(t["window"], []).append(
                {"role": "person", "cells": list(t["cells"]), "anchor": list(t["cells"]), "rejected": False,
                 "note": note})
    for k, lists in (objects or {}).items():
        for item in lists:
            cells = sorted(item["cells"] if isinstance(item, dict) else item)
            piece = {"role": "object", "cells": cells, "anchor": cells, "rejected": False, "note": None}
            if isinstance(item, dict) and item.get("object"):
                piece["object"] = dict(item["object"])  # objects.meta: piece, before_us, still_start_us, ...
            pieces.setdefault(int(k), []).append(piece)
    out = []
    for w in ws:
        k = _get(w, "index")
        ps = sorted(pieces.get(k, []), key=lambda p: ROLES.index(p["role"]))  # stable within a role
        send = bool(_get(w, "send"))
        reasons = (["V3"] if send else []) + sorted({p["role"] for p in ps}, key=ROLES.index)
        if not reasons:
            continue
        end = _get(w, "end_us")
        avail = _get(w, "available_at_us")
        ready = end if ps or avail is None else max(end, avail)  # a pre_buffer window is decided one window later
        out.append({"window": k, "start_us": _get(w, "start_us"), "end_us": end, "ready_us": ready,
                    "reasons": reasons, "v3_reasons": list(_get(w, "reasons") or []), "pieces": ps})
    return out, side


def focus(entry: dict, w) -> list[tuple[int, str]]:
    """Zoom order (4.2): one representative cell per piece, R1 pieces first (their most moving cell), then person,
    then object candidates (their first cell); planche.compose then adds V3's own cells."""
    motion = list(_get(w, "motion_cells") or [])
    out = []
    for p in entry["pieces"]:
        if p["role"] == "R1":
            rep = min(p["cells"], key=lambda c: (-(motion[c] if c < len(motion) else 0.0), c))
        else:
            rep = min(p["cells"])
        out.append((rep, p["role"]))
    return out


# ---------- calls ----------

def call_key(camera: str, session: str, start_us: int, version: str = QUESTION_VERSION) -> str:
    return f"{camera}|{session}|{int(start_us)}|{version}"


@dataclass
class HybridCall:
    key: str
    camera: str
    session: str
    window: int
    start_us: int
    end_us: int
    ready_us: int
    reasons: list
    board: str | None
    zooms: list  # [{"name", "cells", "roles"}]
    pieces: list  # union pieces, each with "zooms": [names] ([] = not shown)
    question: str
    verdicts: list
    regions: list
    version: str = QUESTION_VERSION
    board_sha256: str | None = None
    frame_size: list | None = None

    @property
    def priority(self) -> int:
        return min(PRIORITY[r] for r in self.reasons)

    @property
    def retry_allowed(self) -> bool:
        return any(r in ROLES for r in self.reasons)

    @property
    def has_object(self) -> bool:
        return "object" in self.reasons


def zoom_plan(entry: dict, regions: list) -> tuple[list, list]:
    """(zooms, pieces): each zoom with the cells it covers and the roles of the pieces it shows; each piece with the
    zooms that show it."""
    zooms = [{"name": r["name"], "cells": list(r.get("cells") or [r["cell"]]), "roles": []} for r in regions]
    pieces = []
    for p in entry["pieces"]:
        shown = [z["name"] for z, r in zip(zooms, regions)
                 if set(p["cells"]) & set(z["cells"]) or (r.get("why") == p["role"] and r["cell"] in p["cells"])]
        pieces.append({**p, "zooms": shown})
        for z in zooms:
            if z["name"] in shown and p["role"] not in z["roles"]:
                z["roles"].append(p["role"])
    for z in zooms:
        z["roles"].sort(key=ROLES.index)
    return zooms, pieces


def zoom_anchor(cells: list, grid: int = 4) -> list:
    """The cells of a finding on a zoom (5.1: 4 at most, one 2x2 block): the zoom's own cell (first in `cells`, as
    planche.covered_cells gives them), then the most covered cells that keep the set inside one 2x2 block. A zoom on
    a small frame covers the whole grid; its first four cells are not a block."""
    out = []
    for c in cells:
        rows, cols = {x // grid for x in out + [c]}, {x % grid for x in out + [c]}
        if max(rows) - min(rows) <= 1 and max(cols) - min(cols) <= 1:
            out.append(c)
        if len(out) == MAX_CELLS:
            break
    return out


def compose_question(zooms: list) -> tuple[str, list, list]:
    """(question, permitted verdicts, permitted regions) for one call (4.3)."""
    clauses = "".join(CLAUSES[role].format(z=z["name"]) for z in zooms for role in z["roles"])
    verdicts = (["INTRUSION"] if any("R1" in z["roles"] for z in zooms) else []) + list(BASE_VERDICTS)
    regions = [z["name"] for z in zooms] + ["V"]
    return LAYOUT + BASE + clauses + ENDING, verdicts, regions


def answer_schema(verdicts, regions) -> dict:
    item = {"type": "object", "additionalProperties": False, "required": ["verdict", "region", "reason"],
            "properties": {"verdict": {"type": "string", "enum": list(verdicts)},
                           "region": {"type": "string", "enum": list(regions)},
                           "reason": {"type": "string"}}}
    return {"type": "object", "additionalProperties": False, "required": ["findings", "summary"],
            "properties": {"findings": {"type": "array", "maxItems": MAX_FINDINGS, "items": item},
                           "summary": {"type": "string"}}}


def plan(result: dict, session: str = "s0") -> list[HybridCall]:
    """The calls of a hybrid chain result (chain.run with hybrid=True and boards composed), one per window, in
    window order."""
    if "hybrid" not in result:
        raise ValueError("not a hybrid chain result")
    calls = []
    for e in result["hybrid"]["windows"]:
        if "regions" not in e:
            raise ValueError("compose boards before planning calls: the zooms decide the question")
        zooms, pieces = zoom_plan(e, e["regions"])
        q, verdicts, regions = compose_question(zooms)
        calls.append(HybridCall(call_key(result["camera"], session, e["start_us"]), result["camera"], session,
                                e["window"], e["start_us"], e["end_us"], e["ready_us"], list(e["reasons"]),
                                e.get("board"), zooms, pieces, q, verdicts, regions,
                                board_sha256=e.get("board_sha256"), frame_size=result["hybrid"].get("frame_size")))
    keys = [c.key for c in calls]
    if len(set(keys)) != len(keys):
        raise AssertionError("two calls share a key")
    return calls


def parse_answer(text: str, call: HybridCall) -> list[dict]:
    """The findings of a valid answer; ValueError for anything else (invalid JSON, extra keys, a verdict or region
    not permitted for this call, more than 3 findings). Repeated findings (same verdict and region) count once."""
    data = json.loads(text)
    if not isinstance(data, dict) or set(data) != {"findings", "summary"} or not isinstance(data["findings"], list):
        raise ValueError(f"unexpected answer: {text[:200]}")
    if len(data["findings"]) > MAX_FINDINGS:
        raise ValueError("more than 3 findings")
    out, seen = [], set()
    for f in data["findings"]:
        if (not isinstance(f, dict) or set(f) != {"verdict", "region", "reason"} or f["verdict"] not in call.verdicts
                or f["region"] not in call.regions or not isinstance(f["reason"], str)):
            raise ValueError(f"unexpected finding: {f!r}")
        if (f["verdict"], f["region"]) not in seen:
            seen.add((f["verdict"], f["region"]))
            out.append(f)
    return out


# ---------- boards ----------

def board_path(camera: str, sha256: str) -> str:
    """Where a board is kept, relative to the repository root: fixed by the camera and the board's content."""
    return f"{BOARD_DIR}/{camera}/{sha256}.jpg"


def board_ref(call: HybridCall, zoom: str | None = None) -> dict:
    return {"path": board_path(call.camera, call.board_sha256) if call.board_sha256 else None,
            "sha256": call.board_sha256, "window": call.window, "zoom": zoom}


def store_boards(result: dict, boards: dict, root) -> list[Path]:
    """Write the hybrid windows' boards (chain.run's {name: JPEG}) at root/board_path; returns the paths written.
    A board already there with the same content is left as it is."""
    import hashlib
    written = []
    for e in result["hybrid"]["windows"]:
        if not e.get("board") or e["board"] not in boards:
            continue
        data = boards[e["board"]]
        sha = hashlib.sha256(data).hexdigest()
        if e.get("board_sha256") not in (None, sha):
            raise ValueError(f"window {e['window']}: board bytes differ from the recorded SHA-256")
        path = Path(root) / board_path(result["camera"], sha)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        written.append(path)
    return written


# ---------- persistence ----------

class CallJournal:
    """Final outcome per call key, appended to a JSON-lines file when a path is given: a key found here is never
    asked again, even after a restart."""

    def __init__(self, path=None):
        self.path, self.records = (Path(path) if path else None), {}
        if self.path and self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self.records[rec["key"]] = rec

    def get(self, key: str):
        return self.records.get(key)

    def record(self, rec: dict) -> None:
        if rec["key"] in self.records:
            raise ValueError(f"key already recorded: {rec['key']}")
        self.records[rec["key"]] = rec
        if self.path:
            with self.path.open("a") as f:
                f.write(json.dumps(rec, sort_keys=True) + "\n")


# ---------- replay ----------

class AnswerError(Exception):
    """A refused or failed request; latency_ms is how long it took to fail."""

    def __init__(self, message, latency_ms: int = 0):
        super().__init__(message)
        self.latency_ms = latency_ms


def _schedule(calls, answer, journal: CallJournal, concurrency: int, log: dict) -> list[dict]:
    """Serve the calls with `concurrency` workers in priority order; returns final outcomes (one per key) and
    extra events (object shown unverified), each with its time on the video axis."""
    queue = sorted(calls, key=lambda c: (c.ready_us, c.window))
    pending: list[tuple[int, int, HybridCall]] = []  # (ready_us, attempt, call)
    free = [0] * max(1, concurrency)
    out, i, failures_in_row, degraded_since = [], 0, 0, None
    flagged_objects = set()

    def enter_degraded(t):
        nonlocal degraded_since
        if degraded_since is None:
            degraded_since = t
            log["technical"].append({"kind": "analysis_unavailable", "at_us": t})

    def leave_degraded(t):
        nonlocal degraded_since
        if degraded_since is not None:
            log["degraded"].append([degraded_since, t])
            degraded_since = None

    def final(call, status, at, **kw):
        nonlocal failures_in_row
        rec = {"key": call.key, "status": status, "at_us": at, **kw}
        journal.record(rec)
        out.append(rec)
        if status == "judged":
            failures_in_row = 0
        else:
            failures_in_row += 1
            log["not_judged"].append({"window": call.window, "reason": kw.get("reason")})
            log["uncovered_us"].append([call.start_us, call.end_us])
            if failures_in_row >= DEGRADED_FAILURES:
                enter_degraded(at)

    while i < len(queue) or pending:
        wk = min(range(len(free)), key=lambda j: free[j])
        earliest = min([p[0] for p in pending] + ([queue[i].ready_us] if i < len(queue) else []))
        t = max(free[wk], earliest)
        while i < len(queue) and queue[i].ready_us <= t:
            pending.append((queue[i].ready_us, 1, queue[i]))
            i += 1
        ready = [p for p in pending if p[0] <= t]
        oldest = t - min(p[2].ready_us for p in ready)
        log["max_wait_us"] = max(log["max_wait_us"], oldest)
        if oldest > DEGRADED_WAIT_US:
            enter_degraded(t)
        best = min(ready, key=lambda p: (p[2].priority, p[2].ready_us, p[2].window, p[1]))
        pending.remove(best)
        _, attempt, call = best
        rec = journal.get(call.key)
        if rec is not None:  # answered before a restart: never asked again
            log["journal_hits"] += 1
            out.append({**rec, "from_journal": True})
            continue
        if call.has_object and call.key not in flagged_objects and t - call.ready_us > OBJECT_UNVERIFIED_US:
            flagged_objects.add(call.key)
            out.append({"key": call.key, "status": "object_unverified", "at_us": call.ready_us + OBJECT_UNVERIFIED_US})
        if not call.has_object and t - call.end_us > STALE_US:
            final(call, "not_judged", t, reason="stale", attempts=attempt - 1)
            continue
        log["attempts"] += 1
        got, latency, reason, findings = None, 0, None, None
        try:
            got = answer(call)
            latency = int(got.get("latency_ms", 0)) * 1000
        except AnswerError as exc:
            latency, reason = exc.latency_ms * 1000, str(exc)
        if reason is None and latency > REQUEST_TIMEOUT_US:
            latency, reason = REQUEST_TIMEOUT_US, "timeout"
        if reason is None:
            try:
                findings = parse_answer(got["text"], call)
            except (ValueError, KeyError, TypeError) as exc:
                reason = "invalid"
                log["invalid_answers"].append({"window": call.window, "error": str(exc)[:120]})
        done = t + latency
        free[wk] = done
        if reason is None:
            final(call, "judged", done, findings=findings, sent_us=t, response_us=done, attempts=attempt,
                  usage=got.get("usage"), summary=json.loads(got["text"]).get("summary"))
            waiting = [p[2] for p in pending] + [q for q in queue[i:] if q.ready_us <= done]
            if degraded_since is not None and all(done - c.ready_us <= DEGRADED_WAIT_US for c in waiting):
                leave_degraded(done)
        elif call.retry_allowed and attempt < 2:
            pending.append((done, attempt + 1, call))
        else:
            final(call, "not_judged", done, reason=reason, sent_us=t, attempts=attempt)
    if degraded_since is not None:
        end = max([o["at_us"] for o in out] + [0])
        leave_degraded(end)
    return out


def replay(calls: list[HybridCall], answer, *, journal: CallJournal | None = None, registry: Registry | None = None,
           concurrency: int = 1) -> tuple[Registry, dict]:
    """Replay a camera's calls against `answer(call) -> {"text", "latency_ms", "usage"?}` (a fake or archived client,
    or HybridGemini.answer_fn for an authorized run), applying, in time order, the R1 pre-alerts at each window's
    end and each final outcome at its time. Returns the registry and the log of counters."""
    sizes = [c.frame_size for c in calls if c.frame_size]
    reg = registry or Registry(frame_size=sizes[0] if sizes else None)
    if reg.frame_size is None and sizes:
        reg.frame_size = list(sizes[0])
    journal = journal if journal is not None else CallJournal()
    log = {"calls": len(calls), "attempts": 0, "journal_hits": 0, "not_judged": [], "uncovered_us": [],
           "invalid_answers": [], "degraded": [], "technical": [], "max_wait_us": 0, "outside_zone": [],
           "object_hints": [], "judged_no_object": [], "not_shown": [], "windows_with_findings": 0, "findings": 0,
           "actions_unknown": []}
    by_key = {c.key: c for c in calls}
    for c in calls:
        for p in c.pieces:
            if not p["zooms"]:
                log["not_shown"].append({"window": c.window, "role": p["role"], "cells": p["cells"]})
                reg.camera_status["not_shown"].append({"window": c.window, "role": p["role"], "cells": p["cells"],
                                                       "start_us": c.start_us, "end_us": c.end_us})
    events = []
    for c in calls:
        for n, p in enumerate(c.pieces):
            if p["role"] == "R1" and not p["rejected"]:
                events.append((c.end_us, 0, c.window, ("rule", c.key, n)))
    for o in _schedule(calls, answer, journal, concurrency, log):
        events.append((o["at_us"], 1, by_key[o["key"]].window, ("outcome", o)))
    for a in (reg.actions.actions if reg.actions is not None else []):
        events.append((a["at_us"], 2, -1, ("action", a)))
    reg.camera_status["degraded"].extend(log["degraded"])
    reg.camera_status["technical"].extend(log["technical"])
    spans = {c.window: (c.start_us, c.end_us) for c in calls}
    reg.camera_status["not_judged"].extend({**x, "start_us": spans[x["window"]][0], "end_us": spans[x["window"]][1]}
                                           for x in log["not_judged"])
    piece_incident: dict[tuple, str] = {}
    for _, _, _, ev in sorted(events, key=lambda e: e[:3]):
        if ev[0] == "rule":
            _, key, n = ev
            c, p = by_key[key], by_key[key].pieces[n]
            _, inc = reg.add(Candidate(INTRUSION, c.camera, p["cells"], c.start_us, c.end_us, "R1", c.window), p["note"],
                             anchor=p["anchor"], times={"window_end_us": c.end_us, "local_decision_us": c.end_us},
                             board=board_ref(c, p["zooms"][0] if p["zooms"] else None))
            piece_incident[(key, n)] = inc.id
        elif ev[0] == "action":
            a = ev[1]
            if any(i.id == a["id"] for i in reg.incidents):
                reg.replay_action(a)
            else:
                log["actions_unknown"].append(a)
        else:
            apply_outcome(reg, by_key[ev[1]["key"]], ev[1], piece_incident, log)
    log["degraded_s"] = sum(b - a for a, b in log["degraded"]) / US
    log["incidents"] = len(reg.incidents)
    log["notifications"] = {}
    for inc in reg.incidents:
        for n in inc.notifications:
            log["notifications"][n["kind"]] = log["notifications"].get(n["kind"], 0) + 1
    return reg, log


def apply_outcome(reg: Registry, call: HybridCall, outcome: dict, piece_incident: dict, log: dict) -> None:
    """Apply one final outcome with the matrix of 4.4. An outcome already applied (same key) changes nothing."""
    status = outcome["status"]
    if status == "object_unverified":
        for p in call.pieces:
            if p["role"] == "object":
                _, inc = reg.add(Candidate(OBJECT_LEFT, call.camera, p["cells"], call.start_us, call.end_us, "object",
                                           call.window), at_us=outcome["at_us"], source="failed_judgement",
                                 key=call.key, times={"window_end_us": call.end_us, "local_decision_us": call.ready_us},
                                 board=board_ref(call, p["zooms"][0] if p["zooms"] else None))
                reg.label(inc.id, "unverified", at_us=outcome["at_us"], key=call.key)
                if inc.object is None and p.get("object"):
                    inc.object = dict(p["object"])
        return
    if call.key in reg.applied_keys:
        return
    reg.applied_keys.add(call.key)
    at = outcome["at_us"]
    times = {"window_end_us": call.end_us, "local_decision_us": call.ready_us, "sent_us": outcome.get("sent_us"),
             "response_us": outcome.get("response_us")}
    zoom_names = {z["name"] for z in call.zooms}

    def answer_of(f, shown_on=None):
        """What the operator sees of one answer: the finding's class, zoom and sentence (None when the answer found
        nothing for this incident), the summary sentence and the times. The board points at the finding's zoom, or
        at the zoom that showed the piece (shown_on) when nothing was found."""
        region = f["region"] if f else None
        zoom = region if region in zoom_names else shown_on
        return {"key": call.key, "window": call.window, "verdict": f["verdict"] if f else None, "region": region,
                "reason": f["reason"] if f else None, "summary": outcome.get("summary"),
                "sent_us": outcome.get("sent_us"), "response_us": outcome.get("response_us"),
                "board": board_ref(call, zoom)}

    def open_intrusion(p, source, label, f=None):
        zoom = f["region"] if f else (p["zooms"][0] if p["zooms"] else None)
        _, inc = reg.add(Candidate(INTRUSION, call.camera, p["cells"], call.start_us, call.end_us, "R1", call.window),
                         p["note"], anchor=p["anchor"], at_us=at, times=times, source=source, key=call.key,
                         board=board_ref(call, zoom))
        reg.label(inc.id, label, at_us=at, key=call.key)
        if f is not None:
            reg.record_answer(inc.id, answer_of(f))

    if status != "judged":
        for p in call.pieces:
            if p["role"] == "R1" and p["rejected"]:
                open_intrusion(p, "failed_judgement", "unverified")
        return
    findings = outcome["findings"]
    if findings:
        log["windows_with_findings"] += 1
        log["findings"] += len(findings)
    zooms = {z["name"]: z for z in call.zooms}
    hit = {f["region"] for f in findings if f["verdict"] == "INTRUSION"}
    for n, p in enumerate(call.pieces):
        if p["role"] != "R1":
            continue
        if not p["zooms"]:
            if p["rejected"]:  # never shown, so never judged
                open_intrusion(p, "failed_judgement", "unverified")
            continue
        confirmed = bool(set(p["zooms"]) & hit)
        found = next((f for f in findings if f["verdict"] == "INTRUSION" and f["region"] in p["zooms"]), None)
        if p["rejected"]:
            if confirmed:
                open_intrusion(p, "model", "confirmed", found)
        else:
            inc_id = piece_incident[(call.key, n)]
            reg.label(inc_id, "confirmed" if confirmed else "not_confirmed", at_us=at, key=call.key)
            if not any(a["key"] == call.key for a in reg.get(inc_id).answers):  # one answer per call and incident
                reg.record_answer(inc_id, answer_of(found, p["zooms"][0]))
    for f in findings:
        z = zooms.get(f["region"])
        if f["verdict"] == "INTRUSION":
            if z is None or "R1" not in z["roles"]:
                log["outside_zone"].append({"window": call.window, "region": f["region"], "reason": f["reason"]})
                reg.secondary.append({"kind": "intrusion_outside_zone", **answer_of(f)})
            continue
        full = z is None
        cells = [] if full else zoom_anchor(z["cells"])
        if f["verdict"] == "OBJECT_LEFT" and (full or "object" not in z["roles"]):
            log["object_hints"].append({"window": call.window, "region": f["region"], "cells": cells,
                                        "reason": f["reason"]})
            reg.secondary.append({"kind": "object_hint", "cells": cells, "t_us": at, **answer_of(f)})
            continue
        note = {"finding": f}
        if f["verdict"] == "OBJECT_LEFT":  # on an object candidate: anchor on the piece, keep its history
            piece = next(p for p in call.pieces if p["role"] == "object" and f["region"] in p["zooms"])
            cells, note["object"] = piece["cells"], piece.get("object")
        _, inc = reg.add(Candidate(VERDICT_CLASS[f["verdict"]], call.camera, cells, call.start_us, call.end_us,
                                   "model", call.window), note, full_frame=full, at_us=at, times=times,
                         source="model", key=call.key, board=board_ref(call, None if full else f["region"]))
        if note.get("object") and inc.object is None:
            inc.object = dict(note["object"])
        reg.record_answer(inc.id, answer_of(f))
    objects_hit = {f["region"] for f in findings if f["verdict"] == "OBJECT_LEFT"}
    for p in call.pieces:
        if p["role"] == "object" and p["zooms"] and not set(p["zooms"]) & objects_hit:
            log["judged_no_object"].append({"window": call.window, "cells": p["cells"]})


# ---------- Gemini adapter (authorized runs only) ----------

class HybridGemini:
    """One request per call: the question text and the board JPEG; the schema of this call. Built from an injected
    client (tests) or from the environment with explicit authorization."""

    def __init__(self, client, *, model: str = "gemini-3.6-flash", max_output_tokens: int = 1024,
                 thinking_level: str = "LOW"):
        self.client, self.model = client, model
        self.max_output_tokens, self.thinking_level = max_output_tokens, thinking_level

    @classmethod
    def from_env(cls, *, authorized: bool, **kwargs):
        if authorized is not True:
            raise PermissionError("Explicit authorization is required before sending boards to Gemini")
        key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not key:
            raise PermissionError("Set GEMINI_API_KEY or GOOGLE_API_KEY for the authorized run")
        from google import genai
        return cls(genai.Client(api_key=key, vertexai=False), **kwargs)

    def request(self, call: HybridCall, jpeg: bytes) -> dict:
        config = {"response_mime_type": "application/json",
                  "response_json_schema": answer_schema(call.verdicts, call.regions),
                  "max_output_tokens": self.max_output_tokens,
                  "thinking_config": {"thinking_level": self.thinking_level}}
        contents = [{"role": "user", "parts": [{"text": call.question},
                                               {"inline_data": {"mime_type": "image/jpeg", "data": jpeg}}]}]
        return {"model": self.model, "contents": contents, "config": config}

    def ask(self, call: HybridCall, jpeg: bytes) -> dict:
        start = time.monotonic()
        try:
            response = self.client.models.generate_content(**self.request(call, jpeg))
        except Exception as exc:  # network, quota, refusal: a failure, handled by the replay
            raise AnswerError(f"error: {type(exc).__name__}", round((time.monotonic() - start) * 1000)) from exc
        usage = getattr(response, "usage_metadata", None)
        return {"text": response.text or "", "latency_ms": round((time.monotonic() - start) * 1000),
                "model_version": getattr(response, "model_version", None),
                "usage": {k: v for k in ("prompt_token_count", "candidates_token_count", "thoughts_token_count",
                                         "total_token_count") if type(v := getattr(usage, k, None)) is int}}

    def answer_fn(self, boards: dict):
        def answer(call: HybridCall) -> dict:
            if call.board is None or call.board not in boards:
                raise ValueError(f"no board for window {call.window}")
            return self.ask(call, boards[call.board])
        return answer


def calls_json(calls) -> list[dict]:
    return [{**asdict(c), "priority": c.priority} for c in calls]
