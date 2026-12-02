"""Demo path to Gemini (triage_gemini.py): which boards are sent, the request, the cost estimate. A fake client only:
no network, no Gemini call."""
import json
from types import SimpleNamespace

import pytest

from security_augmented.triage_gemini import (IMAGE_TOKENS, QUESTION, SCHEMA, GeminiTriage, estimate_cost,
                                               max_cost, plan_calls, question_tokens, real_cost,
                                               select_calls, TriageCall)


def result():
    """A chain result: one confirmed intrusion (2 windows), one unconfirmed intrusion, R2 items in two windows."""
    return {"camera": "G509",
            "windows_sent": [{"window": k, "board": f"b{k}.jpg"} for k in (3, 4, 7, 9, 12)],
            "incidents": [
                {"id": "G509-0001", "cls": "intrusion",
                 "evidence": [{"window": 3, "cells": [9], "confirmation": {"person": True}},
                              {"window": 4, "cells": [9, 10], "confirmation": {"person": True}}]},
                {"id": "G509-0002", "cls": "intrusion", "evidence": [{"window": 9, "cells": [10]}]},  # not checked
                {"id": "G509-0003", "cls": "immobile", "evidence": [{"window": 12, "cells": [5]}]}],
            "triage": [{"window": 7, "cells": [1], "rule": "R2"}, {"window": 7, "cells": [2, 6], "rule": "R2"},
                       {"window": 12, "cells": [5], "rule": "R2"}]}


def test_only_confirmed_r1_incidents_and_r2_windows_are_sent_once_each():
    calls = plan_calls(result())
    assert [(c.window, c.rule, c.board, c.incident, c.cells) for c in calls] == [
        (3, "R1", "b3.jpg", "G509-0001", [9]),  # one request per incident, on its first window
        (7, "R2", "b7.jpg", None, [1, 2, 6]),  # one request per window, its R2 cells pooled
        (12, "R2", "b12.jpg", None, [5])]
    # window 4 merged into the incident, window 9 unconfirmed: not sent


class FakeClient:
    def __init__(self, text):
        self.requests, self.text = [], text
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, **kw):
        self.requests.append(kw)
        usage = SimpleNamespace(prompt_token_count=1300, candidates_token_count=30, thoughts_token_count=120,
                                total_token_count=1450)
        return SimpleNamespace(text=self.text, usage_metadata=usage)


def test_request_carries_one_board_and_the_schema_and_parses_the_answer():
    fake = FakeClient(json.dumps({"verdict": "INTRUSION", "region": "R1", "reason": "A man walks down the stairs."}))
    triage = GeminiTriage(fake, model="gemini-3.6-flash")
    (call,) = [c for c in plan_calls(result()) if c.rule == "R1"]
    (answer,) = triage.run([call], {"b3.jpg": b"\xff\xd8jpeg"})
    req = fake.requests[0]
    parts = req["contents"][0]["parts"]
    assert parts[0]["text"] == QUESTION and parts[1] == {"inline_data": {"mime_type": "image/jpeg", "data": b"\xff\xd8jpeg"}}
    assert req["model"] == "gemini-3.6-flash" and req["config"]["response_json_schema"] == SCHEMA
    assert req["config"]["thinking_config"] == {"thinking_level": "LOW"} and req["config"]["max_output_tokens"] == 1024
    assert answer["verdict"] == "INTRUSION" and answer["incident"] == "G509-0001"
    assert answer["usage"]["thoughts_token_count"] == 120


def test_invalid_answers_and_missing_boards_are_errors():
    with pytest.raises(ValueError):
        GeminiTriage(FakeClient('{"verdict": "MAYBE", "region": "R1", "reason": "x"}')).run(
            plan_calls(result())[:1], {"b3.jpg": b"x"})
    with pytest.raises(ValueError):
        GeminiTriage(FakeClient("{}")).run(plan_calls(result())[:1], {})


def test_no_client_without_explicit_authorization(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    with pytest.raises(PermissionError):
        GeminiTriage.from_env(authorized=False)


def test_cost_estimate_follows_the_token_accounting():
    n_in = IMAGE_TOKENS + question_tokens()
    assert estimate_cost(1, "gemini-3.6-flash", "2026", output_tokens=200) == pytest.approx((n_in * 0.75 + 200 * 3.75) / 1e6)
    assert estimate_cost(10, "gemini-3.5-flash-lite", "2026", output_tokens=0) == pytest.approx(10 * n_in * 0.30 / 1e6)
    assert estimate_cost(1, "gemini-3.6-flash", "2027", output_tokens=200) == pytest.approx((n_in * 1.5 + 200 * 7.5) / 1e6)


def test_real_cost_uses_reported_tokens_and_max_cost_bounds_it():
    usage = {"prompt_token_count": 1300, "candidates_token_count": 30, "thoughts_token_count": 120}
    assert real_cost(usage, "gemini-3.6-flash", "2026") == pytest.approx((1300 * 0.75 + 150 * 3.75) / 1e6)
    assert real_cost({}, "gemini-3.6-flash", "2026") == 0
    bound = max_cost(1, "gemini-3.6-flash", "2026")
    assert bound == pytest.approx((2 * (IMAGE_TOKENS + question_tokens()) * 0.75 + 1024 * 3.75) / 1e6)
    assert real_cost(usage, "gemini-3.6-flash", "2026") < bound
    assert max_cost(10, "gemini-3.6-flash", "2026") == pytest.approx(10 * bound)


def test_select_calls_caps_at_10_r1_first_alternating_cameras():
    a = [TriageCall("A", k, "R1" if k < 3 else "R2", f"a{k}") for k in range(8)]
    b = [TriageCall("B", k, "R2", f"b{k}") for k in range(8)]
    picked = select_calls({"A": a, "B": b}, max_calls=50)
    assert len(picked) == 10
    assert [(c.camera, c.window, c.rule) for c in picked[:5]] == [("A", 0, "R1"), ("A", 1, "R1"), ("A", 2, "R1"),
                                                                    ("A", 3, "R2"), ("B", 0, "R2")]
    assert select_calls({"A": a}, max_calls=2) == a[:2]


# ---------- Gemini never withdraws a pre-alert; v2 questions per rule ----------

def test_a_nothing_from_gemini_on_an_r1_incident_keeps_the_pre_alert_and_the_incident_open():
    from security_augmented.incidents import INTRUSION, Candidate, Registry
    from security_augmented.triage_gemini import apply_answers
    reg = Registry()
    _, inc = reg.add(Candidate(INTRUSION, "G509", [9], 680_000_000, 690_000_000, "R1", 68),
                     {"person": True, "confidence": 0.9})
    pre_alert = inc.pre_alert_at_us
    assert pre_alert == 690_000_000  # sent to the operator when the window ended, before any Gemini call
    apply_answers(reg, [{"incident": inc.id, "verdict": "NOTHING", "region": "none", "reason": "walking normally"}])
    assert inc.state == "open" and inc.pre_alert_at_us == pre_alert and inc.verification == "not_confirmed"
    assert reg.open() == [inc]
    apply_answers(reg, [{"incident": inc.id, "verdict": "INTRUSION", "region": "R1", "reason": "two people"}])
    assert inc.verification == "confirmed" and inc.state == "open"


def test_each_call_gets_the_question_of_its_rule():
    from security_augmented.triage_gemini import question_for
    fake = FakeClient(json.dumps({"verdict": "NOTHING", "region": "none", "reason": "Empty stairs."}))
    triage = GeminiTriage(fake)
    calls = plan_calls(result())
    triage.run(calls, {c.board: b"x" for c in calls})
    texts = [r["contents"][0]["parts"][0]["text"] for r in fake.requests]
    assert texts == [question_for(c.rule) for c in calls] and texts[0] != texts[1]
    r1 = question_for("R1")
    assert "Any person visible in a zoom" in r1 and "walking normally" in r1 and "whatever their number" in r1
    assert "OBJECT_LEFT" in question_for("R2") and "FIGHT" in question_for("V3")
