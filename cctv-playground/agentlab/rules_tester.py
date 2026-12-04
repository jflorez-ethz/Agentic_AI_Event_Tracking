"""The rule tester (design 2026-12-04-site-rules, section 6): what the rules would do on a recorded agent run.

It reads the candidates the recorded run triaged (first candidates and follow-ups, with what the run decided)
and the site's records, and replays the rules on them in code. No model call, no video read.

- For each rule under test: the alerts it matches and how many agent calls it would save.
- Warnings: a rule that explains an alert the recorded run sent to the guard; a rule that matches nothing; an
  alert matched by both an explain and an always_alert rule (always_alert wins); a rule with a video question
  (the video decides at run time).
- Before and after: alerts sent to the guard and alerts explained, in the recorded run and with the rules.
- A recorded run may itself have been made with rules. A row that a rule explained there has no agent verdict.
  When the tested rules do not explain it, it is counted apart ("to the agent, not recorded"), never as explained.
- Labels (ground truth) are looked at only when they are passed in. They never reach the assistant.

This module must not import an agent, a model library or anything that reads video.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from agentlab import audit
from agentlab.run_log import FINDS, TOLERANCE_S, explained_by
from cctv_playground.alerts import AlertStore
from cctv_playground.perception import is_hint, route_of
from cctv_playground.site import Site
from cctv_playground.site_rules import KIND_WORDS, SiteRules, cite, conditions, may_be_explained, match

ROOT = Path(__file__).resolve().parents[1]


def _n(count: int, word: str = "alert") -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _and(words: list[str]) -> str:
    return ", ".join(words[:-1]) + (" and " if len(words) > 1 else "") + words[-1] if words else ""


def recorded(run_dir: str | Path) -> list[dict]:
    """The candidates of a recorded agent run that a rule could have met: every first candidate and follow-up
    (one stored alert each), in order, with what the run decided. Candidates that were attached to a card and
    updates are left out, as at run time. A stored candidate is taken back to what perception delivered: its
    own route, and no question from a rule."""
    run_dir = audit.resolve_run_dir(str(run_dir), ROOT)
    alerts = AlertStore(run_dir).all()
    by_id = {a["id"]: a for a in alerts}
    out = []
    for a in alerts:
        cand = {k: v for k, v in a["candidate"].items() if k != "site_rule"}
        if "perception" in cand:
            cand["route"] = "agent_first" if is_hint(cand) else route_of(cand["kind"])
        by = explained_by(a)
        linked_on = a["verdict"] == "linked" and by_id.get(a.get("linked_to"), {}).get("verdict") == "escalate"
        out.append({"alert": a["id"], "candidate": cand, "candidate_id": cand["candidate_id"],
                    "camera": cand["camera_id"], "area": cand.get("zone"), "kind": cand["kind"],
                    "first_seen": cand["first_seen"], "detected_at": cand["detected_at"],
                    "verdict": a["verdict"], "linked_to": a.get("linked_to"), "explained_by": by,
                    "reason": a.get("reason"),
                    "rule_id": a.get("rule_id") if by in ("rule", "rule+agent") else None,
                    "sent_to_the_guard": a["verdict"] == "escalate" or linked_on,
                    "agent_call": by != "rule",
                    # a run made with rules: the always_alert rule that showed it, and what the agent said then
                    "forced_by": a.get("always_alert"), "agent_verdict": a.get("agent_verdict")})
    return out


def recorded_words(a: dict) -> str:
    """What the recorded run decided, in plain words. It never says an alert was real or false."""
    if a["verdict"] == "dismiss":
        if a["explained_by"] == "rule":
            return f"explained by rule {a['rule_id']}"
        if a["explained_by"] == "rule+agent":
            return f"explained by rule {a['rule_id']} and the agent"
        return "explained by the agent"
    if a["verdict"] == "linked":
        return f"linked to {a['linked_to']}"
    return "sent to the guard"


def _label_hits(cand: dict, labels: list) -> list[dict]:
    """The labelled events this candidate overlaps: same camera, a kind that finds the label, and one of its
    pieces within 10 s of the label's span (the tolerance of the run log)."""
    tol = timedelta(seconds=TOLERANCE_S)
    spans = (cand.get("perception") or {}).get("pieces") or [[cand["first_seen"], cand["detected_at"]]]
    hits = []
    for label in sorted(labels, key=lambda lab: lab.start):
        if label.camera_id != cand["camera_id"] or cand["kind"] not in FINDS.get(label.type, {label.type}):
            continue
        if any(datetime.fromisoformat(s) <= label.end + tol and datetime.fromisoformat(e) >= label.start - tol
               for s, e in spans):
            hits.append({"event": label.id, "real": bool(label.real)})
    return hits


def _counts(rows: list[tuple[bool, str | None]]) -> dict:
    """rows: (sent to the guard, who explained it or None) per alert."""
    return {"sent_to_the_guard": sum(1 for sent, _ in rows if sent),
            "explained": sum(1 for _, by in rows if by),
            "explained_by_rule": sum(1 for _, by in rows if by in ("rule", "rule+agent")),
            "explained_by_agent": sum(1 for _, by in rows if by == "agent")}


def try_rules(data: dict, site: Site, alerts: list[dict], records, only: str | None = None,
              labels: list | None = None) -> dict:
    """The report of the rules on the recorded alerts.

    data: a loaded rule file. alerts: recorded(run_dir). records: the site context, readable to the site end.
    only: test this one rule alone, whatever its status. Otherwise every active and draft rule is tested, each
    as if it were active. labels: the site's labels, only for --with-labels."""
    rules = data.get("rules") or []
    if only is not None:
        tested = [r for r in rules if r["id"] == only]
        if not tested:
            raise SystemExit(f"No rule {only} in the file. Its rules: {', '.join(r['id'] for r in rules) or 'none'}.")
    else:
        tested = [r for r in rules if r["status"] in ("active", "draft")]

    # What the run-time check would decide for each alert, with the tested rules switched on.
    book = SiteRules({"rules": [{**r, "status": "active"} for r in tested]}, site, records)
    decisions = {a["alert"]: book.decide(a["candidate"]) for a in alerts}
    errors = [f"The rules could not be checked for {aid} ({d['error']}). It is counted as the recorded run left it."
              for aid, d in decisions.items() if d.get("error")]

    def explains(rule: dict, a: dict) -> bool:
        d = decisions[a["alert"]]
        return d["action"] == "explain" and d["rule"]["id"] == rule["id"]

    report_rules = []
    for rule in tested:
        found = []
        for a in alerts:
            if rule["then"] == "explain" and not may_be_explained(a["candidate"]):
                continue
            try:
                evidence = match(rule, a["candidate"], site, records)
            except Exception:  # noqa: BLE001 - already listed in errors, from the decision
                evidence = None
            if evidence is not None:
                found.append((a, evidence))
        matches = []
        for a, evidence in found:
            row = {"alert": a["alert"], "candidate_id": a["candidate_id"], "camera": a["camera"], "area": a["area"],
                   "first_seen": a["first_seen"], "kind": a["kind"], "recorded": recorded_words(a),
                   "cited": cite(evidence)}
            if labels is not None:
                row["labels"] = _label_hits(a["candidate"], labels)
            matches.append(row)

        hit = [a for a, _ in found]
        explained = [a for a in hit if explains(rule, a)]
        saved = sum(1 for a in explained if a["agent_call"])
        warnings = []
        if not hit:
            warnings.append("It matches no alert of this run.")
            if (rule.get("evidence") or {}).get("roster"):
                areas = list(dict.fromkeys([site.camera(c).zone for c in rule["cameras"]] + rule["areas"]))
                warnings.append("It asks for a roster entry: check that the roster spells the area as the site "
                                f"does ({', '.join(areas)}).")
        if rule["then"] == "explain" and rule.get("look"):
            warnings.append(f"It has a video question. Its other conditions match {_n(len(hit))}; the video "
                            "decides at run time, and the agent is still called.")
        if rule["then"] == "explain":
            sent = [a["alert"] for a in explained if a["sent_to_the_guard"]]
            if sent:
                warnings.append(f"It explains {_n(len(sent))} that the recorded run sent to the guard: "
                                f"{', '.join(sent)}.")
            beaten: dict[str, list[str]] = {}
            for a in hit:
                d = decisions[a["alert"]]
                if d["action"] == "always_alert":
                    beaten.setdefault(d["rule"]["id"], []).append(a["alert"])
            for winner, ids in beaten.items():
                warnings.append(f"{_and(ids)} {'is' if len(ids) == 1 else 'are'} also matched by the always_alert "
                                f"rule {winner}: always_alert wins, so this rule does not explain "
                                f"{'it' if len(ids) == 1 else 'them'}.")
        if rule["then"] == "always_alert":
            was = [a["alert"] for a in hit if a["verdict"] == "dismiss"
                   and decisions[a["alert"]]["action"] == "always_alert"]
            if was:
                warnings.append(f"It sends to the guard {_n(len(was))} that the recorded run explained: "
                                f"{', '.join(was)}.")
        if labels is not None and rule["then"] == "explain":
            real = [m for m in matches if any(h["real"] for h in m["labels"])]
            events = list(dict.fromkeys(h["event"] for m in real for h in m["labels"] if h["real"]))
            if real and rule.get("look"):
                warnings.append(f"Its other conditions match {_n(len(real))} that overlap a labelled real event "
                                f"({', '.join(events)}). The video decides at run time.")
            elif real:
                warnings.append(f"Too broad: it explains {_n(len(real))} that overlap a labelled real event "
                                f"({', '.join(events)}).")
        places = [f"camera {c}" for c in rule["cameras"]] + [f"area {a}" for a in rule["areas"]]
        report_rules.append({"id": rule["id"], "name": rule["name"], "status": rule["status"], "then": rule["then"],
                             "look": rule.get("look"), "conditions": places + conditions(rule),
                             "kinds": list(rule["kinds"]), "matches": matches, "agent_calls_saved": saved,
                             "warnings": warnings})

    before = _counts([(a["sent_to_the_guard"], a["explained_by"]) for a in alerts])
    after_rows, saved = [], 0
    no_verdict, no_longer_forced = [], []  # rows of a run made with rules that these rules leave alone
    for a in alerts:
        action = decisions[a["alert"]]["action"]
        if action == "always_alert":
            after_rows.append((True, None))
        elif action == "explain":
            after_rows.append((False, "rule"))
            saved += a["agent_call"]
        elif a["explained_by"] == "rule":  # a rule explained it then, with no agent call: nobody knows the verdict
            no_verdict.append(a["alert"])
            after_rows.append((False, None))
        elif a["forced_by"] and a["agent_verdict"] in ("escalate", "dismiss"):  # as the agent decided then
            no_longer_forced.append(a["alert"])
            after_rows.append((a["agent_verdict"] == "escalate", "agent" if a["agent_verdict"] == "dismiss" else None))
        elif a["explained_by"] == "rule+agent" and action != "look":  # the agent did dismiss it
            after_rows.append((False, "agent"))
        else:  # no rule, or a video question: as the recorded run left it
            after_rows.append((a["sent_to_the_guard"], a["explained_by"]))
    warnings = []
    if no_verdict:
        warnings.append(f"{_n(len(no_verdict))} {'was' if len(no_verdict) == 1 else 'were'} explained by a rule in "
                        f"the recorded run and {'is' if len(no_verdict) == 1 else 'are'} not explained by these "
                        f"rules: {', '.join(no_verdict)}. The agent never decided on "
                        f"{'it' if len(no_verdict) == 1 else 'them'}, so what it would do is not recorded.")
    if no_longer_forced:
        warnings.append(f"{_n(len(no_longer_forced))} {'was' if len(no_longer_forced) == 1 else 'were'} sent to the "
                        f"guard by an always_alert rule in the recorded run and "
                        f"{'is' if len(no_longer_forced) == 1 else 'are'} not by these rules: "
                        f"{', '.join(no_longer_forced)}. It is counted as the agent decided then.")
    return {"site": site.name, "alerts": len(alerts), "rules": report_rules, "before": before,
            "after": {**_counts(after_rows), "not_recorded": len(no_verdict), "agent_calls_saved": saved},
            "warnings": warnings, "errors": errors, "with_labels": labels is not None}


def render(report: dict, title: str = "") -> str:
    """The report as plain text for the terminal."""
    does = lambda r: r["then"].replace("_", " ") + (" (video question)" if r.get("look") else "")  # noqa: E731
    lines = [title] if title else []
    lines += [f"{report['site']}: {_n(report['alerts'], 'recorded alert')} (first candidates and follow-ups). "
              "No model call, no video read.", ""]
    if not report["rules"]:
        lines.append("No active or draft rule to test.")
    else:
        lines.append(f"{'rule':<6} {'status':<7} {'does':<28} {'matches':>7} {'agent calls saved':>18}  name")
        for r in report["rules"]:
            lines.append(f"{r['id']:<6} {r['status']:<7} {does(r):<28} {len(r['matches']):>7} "
                         f"{r['agent_calls_saved']:>18}  {r['name']}")
    for r in report["rules"]:
        lines += ["", f"{r['id']}  {r['status']}  {r['name']}",
                  f"  Alerts: {_and([KIND_WORDS.get(k, k) for k in r['kinds']])}.",
                  f"  Conditions: {'; '.join(r['conditions'])}."]
        if r.get("look"):
            lines.append(f"  Question for the video: \"{r['look']}\"")
        for m in r["matches"]:
            line = (f"  {m['alert']}  {m['camera']}  {m['first_seen'][11:19]}  {KIND_WORDS.get(m['kind'], m['kind']):<26} "
                    f"recorded: {m['recorded']}")
            if "labels" in m:
                marks = [f"{'real event' if h['real'] else 'look-alike'} {h['event']}" for h in m["labels"]]
                line += f"   label: {', '.join(marks) or 'none'}"
            lines.append(line)
            if m["cited"]:
                lines.append(f"         {m['cited']}")
        if r["then"] == "explain" and not r.get("look") and r["matches"]:
            lines.append(f"  Would save {_n(r['agent_calls_saved'], 'agent call')}.")
        lines += [f"  Warning: {w}" for w in r["warnings"]]
    for e in report["warnings"] + report["errors"]:
        lines += ["", f"Warning: {e}"]
    b, a = report["before"], report["after"]
    lines += ["", f"{'Before and after':<22} {'recorded run':>13} {'with these rules':>17}",
              f"{'sent to the guard':<22} {b['sent_to_the_guard']:>13} {a['sent_to_the_guard']:>17}",
              f"{'explained':<22} {b['explained']:>13} {a['explained']:>17}",
              f"{'  by a rule':<22} {b['explained_by_rule']:>13} {a['explained_by_rule']:>17}",
              f"{'  by the agent':<22} {b['explained_by_agent']:>13} {a['explained_by_agent']:>17}"]
    if a["not_recorded"]:
        lines.append(f"{'to the agent, not recorded':<27} {'':>8} {a['not_recorded']:>17}")
    lines.append(f"{'agent calls saved':<22} {'':>13} {a['agent_calls_saved']:>17}")
    if report["with_labels"]:
        lines += ["", "Labels are shown because --with-labels was given. They are for development sites only."]
    return "\n".join(lines)
