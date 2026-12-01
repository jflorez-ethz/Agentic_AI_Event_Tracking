"""Demo path to Gemini (triage_gemini.py): which boards are sent, the request, the cost estimate. A fake client only:
no network, no Gemini call."""
import json
from types import SimpleNamespace

import pytest

from security_augmented.triage_gemini import (IMAGE_TOKENS, QUESTION, SCHEMA, GeminiTriage, estimate_cost,
                                               plan_calls, question_tokens)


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
