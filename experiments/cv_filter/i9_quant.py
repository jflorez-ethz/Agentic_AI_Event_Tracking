"""Quantised Qwen3-VL-2B on CPU with llama.cpp (official GGUF builds: F16, Q8_0, Q4_K_M; image encoder mmproj F16) on
the same 10 boards as i9_feasibility.py, with the same question, at the same 640 x 480 image budget. Offline: the
server listens on 127.0.0.1 only and nothing leaves the machine.

    .venv/bin/python experiments/cv_filter/i9_quant.py      # -> experiments/cv_filter/i9_quant.json

llama.cpp b12898 (MIT, CPU build, SHA-256 checked against the release digest) is expected in
~/.local/share/llama.cpp-b12898/llama-b12898/. Each board is resized to 640 x 480 (the transformers run's
640*480 pixel budget) and capped at 300 image tokens; greedy decoding, 64 new tokens at most, 10 threads, one slot.
One warm-up request (board 1) precedes the 10 timed ones.
"""
import base64
import io
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LLAMA = Path.home() / ".local/share/llama.cpp-b12898/llama-b12898"
BOARDS = ROOT / "data/meva/audit/planche/i9_boards.json"
PROMPT = json.loads((HERE / "i9_feasibility.json").read_text())["prompt"]
PORT = 8091
VARIANTS = ["F16", "Q8_0", "Q4_K_M"]


def gguf(name):
    from huggingface_hub import hf_hub_download
    return hf_hub_download("Qwen/Qwen3-VL-2B-Instruct-GGUF", name)


def board_jpeg(b):
    img = Image.open(ROOT / "data/meva/chain" / b["dir"] / b["board"]).convert("RGB").resize((640, 480), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=95)
    return base64.b64encode(buf.getvalue()).decode()


def ask(jpeg_b64):
    body = {"messages": [{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{jpeg_b64}"}},
        {"type": "text", "text": PROMPT}]}], "temperature": 0, "max_tokens": 64, "seed": 0}
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t = time.perf_counter()
    r = json.loads(urllib.request.urlopen(req, timeout=600).read())
    return r["choices"][0]["message"]["content"].strip(), r.get("usage", {}), time.perf_counter() - t


def serve(variant):
    model, mmproj = gguf(f"Qwen3VL-2B-Instruct-{variant}.gguf"), gguf("mmproj-Qwen3VL-2B-Instruct-F16.gguf")
    env = {**os.environ, "LD_LIBRARY_PATH": str(LLAMA)}
    p = subprocess.Popen([str(LLAMA / "llama-server"), "-m", model, "--mmproj", mmproj, "-t", "10", "-c", "4096",
                          "-np", "1", "--host", "127.0.0.1", "--port", str(PORT), "--image-max-tokens", "300"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
    t0 = time.perf_counter()
    while True:
        try:
            if json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2).read()).get("status") == "ok":
                return p, time.perf_counter() - t0
        except Exception:
            if p.poll() is not None:
                raise RuntimeError(p.stderr.read().decode()[-2000:])
            time.sleep(0.5)


def peak_rss_gb(pid):
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            return round(int(line.split()[1]) / 1e6, 2)


def main():
    boards = json.loads(BOARDS.read_text())
    jpegs = [board_jpeg(b) for b in boards]
    out = {"llama_cpp": "b12898 CPU build", "image": "board resized to 640x480, at most 300 image tokens",
           "prompt": PROMPT, "runs": []}
    for v in VARIANTS:
        p, load_s = serve(v)
        try:
            ask(jpegs[0])  # warm-up, not timed
            rows = []
            for b, j in zip(boards, jpegs):
                answer, usage, dt = ask(j)
                rows.append({"camera": b["camera"], "window": b["window"], "seconds": round(dt, 2),
                             "tokens_in": usage.get("prompt_tokens"), "tokens_out": usage.get("completion_tokens"),
                             "answer": answer})
                print(f"{v} {b['camera']} w{b['window']}: {dt:.1f} s, {usage.get('prompt_tokens')} in, "
                      f"{usage.get('completion_tokens')} out | {answer[:90]}", flush=True)
            out["runs"].append({"variant": v, "load_s": round(load_s, 1), "peak_rss_gb": peak_rss_gb(p.pid),
                                "boards": rows})
        finally:
            p.terminate()
            p.wait(timeout=30)
    (HERE / "i9_quant.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
