"""Shared machinery of the pilot (gemini_pilot.py, ARCHITECTURE.md 11) and of the general evaluation (general_eval.py,
ARCHITECTURE.md 15): decoding a video into chain inputs, preparing a source (chain.run, hybrid path, boards, calls),
the sender (archived answers, per-attempt record, spending ceiling), the 'send' gate, and latency statistics.

Nothing here sends anything by itself: a sender asks the `ask(call) -> {"text", "latency_ms", "usage"}` it is given,
HybridGemini.answer_fn for an authorized run, or a fake.
"""
import hashlib
import json
import math
import subprocess
import sys
from dataclasses import fields
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from security_augmented.activity_filter import US  # noqa: E402
from security_augmented.chain import ChainConfig, run  # noqa: E402
from security_augmented.hybrid import (REQUEST_TIMEOUT_US, AnswerError, CallJournal, HybridCall,  # noqa: E402
                                       calls_json, parse_answer, plan, replay, store_boards)
from security_augmented.triage_gemini import IMAGE_TOKENS, PRICES, real_cost  # noqa: E402

STEP_US = 200_000  # 5 frames per second, as every cache and decoder of the project
ANALYSIS_W = 384
MAX_OUTPUT_TOKENS = 1024


def sha(data) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


# ---------- inputs ----------

def decode(path: Path, start_s: float = 0.0, end_s: float | None = None):
    """(grey analysis frames [(t_us, frame)], frame_at, (W, H), duration_us) for a video or a part of it, at 5 fps.
    Native frames are kept as JPEG in memory (a 1080p clip of two minutes stays under 300 MB)."""
    import cv2
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                       "stream=width,height", "-of", "json", str(path)],
                                      capture_output=True, text=True, check=True).stdout)["streams"][0]
    W, H = int(probe["width"]), int(probe["height"])
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start_s}", "-i", str(path)]
    if end_s is not None:
        cmd += ["-t", f"{end_s - start_s}"]
    cmd += ["-vf", "fps=5", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size, h = W * H * 3, round(H * ANALYSIS_W / W / 2) * 2
    grey, jpegs = [], []
    while True:
        raw = proc.stdout.read(size)
        if len(raw) < size:
            break
        rgb = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
        grey.append((len(jpegs) * STEP_US, cv2.resize(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), (ANALYSIS_W, h),
                                                      interpolation=cv2.INTER_AREA)))
        jpegs.append(cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 95])[1])
    proc.wait()
    if proc.returncode != 0 or not jpegs:
        raise RuntimeError(f"could not decode {path}")

    def frame_at(t_us):
        k = min(len(jpegs) - 1, max(0, round(t_us / STEP_US)))
        return cv2.cvtColor(cv2.imdecode(jpegs[k], cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    return grey, frame_at, (W, H), len(jpegs) * STEP_US


def prepare_source(name: str, frames, duration_us: int, frame_at, cfg: ChainConfig, out_dir: Path, session: str):
    """Run the real chain (V3, rules, detector, object branch, boards, question v3) on one source, keep its boards
    (out_dir/<name>/ and data/boards/<camera>/<sha256>.jpg), and return its calls as JSON-ready dicts."""
    res, boards = run(frames, duration_us, frame_at, cfg)
    calls = plan(res, session)
    d = out_dir / name
    d.mkdir(parents=True, exist_ok=True)
    for b, data in boards.items():
        (d / b).write_bytes(data)
    store_boards(res, boards, ROOT)
    rows = []
    for c in calls_json(calls):
        c.pop("priority", None)
        c["board_file"] = rel(d / c["board"]) if c["board"] else None
        c["question_sha256"] = sha(c["question"])
        rows.append(c)
    return {"name": name, "camera": cfg.camera, "duration_s": duration_us / US, "windows": res["windows"],
            "v3_windows": res["hybrid"]["v3_windows"], "calls": rows}


def rel(p: Path) -> str:
    """A path relative to the repository root when it lies inside it, absolute otherwise (tests)."""
    p = Path(p).resolve()
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


def call_of(row: dict) -> HybridCall:
    names = {f.name for f in fields(HybridCall)}
    return HybridCall(**{k: v for k, v in row.items() if k in names})


def load_boards(rows) -> dict:
    """{board name: bytes} of a source's calls, each checked against the SHA-256 written when it was prepared."""
    out = {}
    for r in rows:
        if not r["board"]:
            continue
        data = (ROOT / r["board_file"]).read_bytes()
        if r.get("board_sha256") and sha(data) != r["board_sha256"]:
            raise SystemExit(f"board changed since preparation: {r['board_file']}")
        out[r["board"]] = data
    return out


# ---------- cost ----------

def call_bound(question: str, model: str, period: str) -> float:
    """Upper bound of one call: output at its cap, input at twice the estimate (image and question)."""
    pi, po = PRICES[model][period]
    return (2 * (IMAGE_TOKENS + len(question) // 4 + 1) * pi + MAX_OUTPUT_TOKENS * po) / 1e6


def guaranteed(calls, per_call) -> float:
    """Every call at its bound, twice for a window that carries a rule candidate (one retry is allowed there)."""
    return sum(per_call(c) * (2 if c.retry_allowed else 1) for c in calls)


# ---------- sending ----------

class Sender:
    """Wraps ask(call) for hybrid.replay: every attempt is appended to an archive (JSON lines) with its answer,
    tokens, cost, latency, schema check and the 15 s limit; an attempt found in the archive is returned again without
    asking (an interrupted run resumes without paying twice). Before each new attempt, the spending ceiling is
    checked against the attempt's bound: past it, the attempt fails ('budget') and the run goes on."""

    def __init__(self, ask, archive: Path, ceiling_usd: float, bound, model: str, period: str = "2026"):
        self.ask, self.archive, self.ceiling, self.bound = ask, Path(archive), ceiling_usd, bound
        self.model, self.period = model, period
        self.records, self.attempt_no, self.asked, self.refused = {}, {}, 0, 0
        if self.archive.exists():
            for line in self.archive.read_text().splitlines():
                if line.strip():
                    r = json.loads(line)
                    self.records[(r["key"], r["attempt"])] = r

    @property
    def spent(self) -> float:
        return sum(r.get("usd", 0.0) for r in self.records.values())

    def _write(self, rec):
        self.records[(rec["key"], rec["attempt"])] = rec
        self.archive.parent.mkdir(parents=True, exist_ok=True)
        with self.archive.open("a") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")

    def __call__(self, call: HybridCall) -> dict:
        n = self.attempt_no.get(call.key, 0) + 1
        self.attempt_no[call.key] = n
        old = self.records.get((call.key, n))
        if old is not None:
            if old.get("error"):
                raise AnswerError(old["error"], old.get("latency_ms", 0))
            return {"text": old["text"], "latency_ms": old["latency_ms"], "usage": old.get("usage")}
        if self.spent + self.bound(call) > self.ceiling + 1e-12:
            self.refused += 1
            raise AnswerError("budget", 0)
        self.asked += 1
        base = {"key": call.key, "attempt": n, "camera": call.camera, "window": call.window,
                "reasons": call.reasons, "board_sha256": call.board_sha256}
        try:
            got = self.ask(call)
        except AnswerError as exc:
            self._write({**base, "error": str(exc), "latency_ms": exc.latency_ms, "usd": 0.0})
            raise
        usage = got.get("usage") or {}
        try:
            parse_answer(got["text"], call)
            valid, why = True, None
        except (ValueError, KeyError, TypeError) as exc:
            valid, why = False, str(exc)[:200]
        self._write({**base, "text": got["text"], "latency_ms": got["latency_ms"], "usage": usage,
                     "model_version": got.get("model_version"), "usd": round(real_cost(usage, self.model, self.period), 7)
                     if usage else 0.0, "valid_schema": valid, "schema_error": why,
                     "over_15s": got["latency_ms"] * 1000 > REQUEST_TIMEOUT_US})
        return got


def confirm_send(n_calls: int, bound_usd: float, ceiling_usd: float) -> bool:
    """True only when 'send' is typed at an interactive terminal."""
    print(f"\n{n_calls} calls; guaranteed maximum {bound_usd:.4f} USD; ceiling {ceiling_usd:.2f} USD")
    if not sys.stdin.isatty():
        print("Not an interactive terminal: nothing is sent.")
        return False
    return input("Type 'send' to send, anything else to stop: ").strip() == "send"


def run_source(rows, ask, *, journal: Path | None = None):
    """Replay one source's calls against ask (a Sender), with a call journal; returns (registry, log)."""
    calls = [call_of(r) for r in rows]
    return replay(calls, ask, journal=CallJournal(journal) if journal else CallJournal())


# ---------- statistics ----------

def quantile(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def latency_stats(records) -> dict:
    lat = [r["latency_ms"] / 1000 for r in records if r.get("valid_schema")]
    over = sum(x > REQUEST_TIMEOUT_US / US for x in lat)
    share = over / len(lat) if lat else 0.0
    p99 = quantile(lat, 0.99)
    rule = ("limit stays at 15 s" if share <= 0.05 else
            f"limit becomes {min(30, math.ceil(p99))} s (p99, capped at 30 s); staleness and degraded thresholds "
            f"move by the same number of seconds (ARCHITECTURE.md 11.3)")
    return {"valid_answers": len(lat), "median_s": quantile(lat, 0.5), "p95_s": quantile(lat, 0.95), "p99_s": p99,
            "max_s": max(lat) if lat else None, "over_15s": over, "share_over_15s": round(share, 4),
            "rule_11_3": rule}


def fake_ask(seed: str = "fake"):
    """A deterministic fake Gemini: mostly empty findings after 4 to 9 s; every 13th answer after 16 s (over the
    limit), every 17th not JSON, every 11th a finding on the first region allowed (or V). Sends nothing."""
    def ask(call: HybridCall) -> dict:
        h = int(sha(f"{seed}|{call.key}")[:8], 16)
        latency = 4000 + h % 5000
        usage = {"prompt_token_count": 1400, "candidates_token_count": 40, "thoughts_token_count": 200,
                 "total_token_count": 1640}
        if h % 17 == 0:
            return {"text": "{\"findings\": [", "latency_ms": latency, "usage": usage}
        if h % 13 == 0:
            latency = 16000
        findings = []
        if h % 11 == 0:
            verdict = call.verdicts[0]
            findings = [{"verdict": verdict, "region": call.regions[0], "reason": "fake finding"}]
        return {"text": json.dumps({"findings": findings, "summary": "fake"}), "latency_ms": latency, "usage": usage}
    return ask
