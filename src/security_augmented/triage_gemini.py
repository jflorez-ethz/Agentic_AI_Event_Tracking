"""Demo path to Gemini for triage: only rule candidates are sent, one board each. Nothing is sent without an
explicitly authorized client (the same rule as gemini.GeminiAdapter.from_env).

Which boards go to Gemini, from one chain result (chain.run):
  R1   one call per intrusion incident whose opening was confirmed by the person detector (chain r1_confirm), on the
       board of its first window: one incident, one request (ARCHITECTURE.md). Unconfirmed or unchecked R1 incidents
       are not sent.
  R2   one call per sent window that carries at least one R2 triage-queue item, on that window's board.
Every other sent window stays local.

Each call: the board JPEG (one image, inline) and a fixed question; the answer is constrained to JSON
{"verdict": INTRUSION | PERSON_DOWN | NOTHING, "region": R1 | R2 | R3 | V | none, "reason": "..."}.

Cost (estimate_cost) follows the critique's accounting (ARCHITECTURE_CRITIQUE.md): per call, input tokens x input
price + (visible + thinking output tokens) x output price; Gemini 3 bills an image at a fixed 1,120 tokens at the
default (high) media resolution, whatever its pixel size. Prices are USD per million tokens, as recorded on
28 November 2026; the caller chooses the model and the price period.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field

QUESTION = ("This is a composite surveillance image. Rows R1 to R3 are zooms on the places where something moved, at "
            "three instants t1, t2, t3 (columns); row V is the whole scene at the same instants. The zoomed places were "
            "flagged by a rule: a forbidden zone, or something that stayed still. Is there a person in the flagged "
            "zone, a person lying on the ground, or nothing abnormal? Answer with the JSON schema only; 'region' is "
            "where you see it, 'reason' one short sentence about what is visible.")
VERDICTS = ("INTRUSION", "PERSON_DOWN", "NOTHING")
REGIONS = ("R1", "R2", "R3", "V", "none")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["verdict", "region", "reason"],
          "properties": {"verdict": {"type": "string", "enum": list(VERDICTS)},
                         "region": {"type": "string", "enum": list(REGIONS)},
                         "reason": {"type": "string"}}}

IMAGE_TOKENS = 1120  # Gemini 3, default (high) media resolution, per image
PRICES = {  # USD per million tokens (input, output incl. thinking), recorded 2026-11-28 (ARCHITECTURE_CRITIQUE.md)
    "gemini-3.5-flash-lite": {"2026": (0.30, 2.50), "2027": (0.30, 2.50)},
    "gemini-3.6-flash": {"2026": (0.75, 3.75), "2027": (1.50, 7.50)},
}
DEFAULT_MODEL = "gemini-3.6-flash"


@dataclass
class TriageCall:
    camera: str
    window: int
    rule: str  # "R1" or "R2"
    board: str | None  # board file name from chain.run (None when boards were not composed)
    incident: str | None = None
    cells: list = field(default_factory=list)


def plan_calls(result: dict) -> list[TriageCall]:
    """The calls a chain result would make, in window order. See the module docstring for the rule."""
    boards = {w["window"]: w.get("board") for w in result["windows_sent"]}
    calls = []
    for inc in result["incidents"]:
        if inc["cls"] != "intrusion":
            continue
        first = inc["evidence"][0]
        note = first.get("confirmation")
        if note and note.get("person"):
            calls.append(TriageCall(result["camera"], first["window"], "R1", boards.get(first["window"]), inc["id"],
                                    list(first["cells"])))
    by_window = {}
    for item in result["triage"]:
        if item["rule"] == "R2":
            by_window.setdefault(item["window"], []).extend(item["cells"])
    for k, cells in by_window.items():
        calls.append(TriageCall(result["camera"], k, "R2", boards.get(k), None, sorted(set(cells))))
    return sorted(calls, key=lambda c: (c.window, c.rule))


def question_tokens() -> int:
    """Rough text-token count of the question (about 4 characters per token)."""
    return len(QUESTION) // 4 + 1


def estimate_cost(n_calls: int, model: str = DEFAULT_MODEL, period: str = "2026", *, output_tokens: int) -> float:
    """USD for n_calls, each with one image, the question, and `output_tokens` billed output (visible + thinking)."""
    price_in, price_out = PRICES[model][period]
    per_call = ((IMAGE_TOKENS + question_tokens()) * price_in + output_tokens * price_out) / 1e6
    return n_calls * per_call


class GeminiTriage:
    """Sends planned calls. Built from an injected client (tests) or from the environment with authorization."""

    def __init__(self, client, *, model: str = DEFAULT_MODEL, max_output_tokens: int = 1024,
                 thinking_level: str = "LOW"):
        self.client, self.model = client, model
        self.config = {"response_mime_type": "application/json", "response_json_schema": SCHEMA,
                       "max_output_tokens": max_output_tokens, "thinking_config": {"thinking_level": thinking_level}}

    @classmethod
    def from_env(cls, *, authorized: bool, **kwargs):
        if authorized is not True:
            raise PermissionError("Explicit authorization is required before sending boards to Gemini")
        key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not key:
            raise PermissionError("Set GEMINI_API_KEY or GOOGLE_API_KEY for the authorized run")
        from google import genai
        return cls(genai.Client(api_key=key, vertexai=False), **kwargs)

    def ask(self, call: TriageCall, jpeg: bytes) -> dict:
        """One request: the board and the question. Returns the parsed answer with usage and latency."""
        contents = [{"role": "user", "parts": [{"text": QUESTION},
                                               {"inline_data": {"mime_type": "image/jpeg", "data": jpeg}}]}]
        start = time.monotonic()
        response = self.client.models.generate_content(model=self.model, contents=contents, config=self.config)
        latency_ms = round((time.monotonic() - start) * 1000)
        usage = getattr(response, "usage_metadata", None)
        data = json.loads(response.text)
        if (not isinstance(data, dict) or set(data) != {"verdict", "region", "reason"}
                or data["verdict"] not in VERDICTS or data["region"] not in REGIONS):
            raise ValueError(f"unexpected answer: {response.text[:200]}")
        return {**data, "camera": call.camera, "window": call.window, "rule": call.rule, "incident": call.incident,
                "model": self.model, "latency_ms": latency_ms,
                "usage": {k: v for k in ("prompt_token_count", "candidates_token_count", "thoughts_token_count",
                                         "total_token_count") if type(v := getattr(usage, k, None)) is int}}

    def run(self, calls, boards: dict) -> list[dict]:
        """Ask every planned call whose board exists; boards maps file name -> JPEG bytes (chain.run's output)."""
        out = []
        for c in calls:
            if c.board is None or c.board not in boards:
                raise ValueError(f"no board for window {c.window}: compose boards before sending")
            out.append(self.ask(c, boards[c.board]))
        return out
