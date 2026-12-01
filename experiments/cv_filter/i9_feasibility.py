"""I9 feasibility on CPU: small local vision-language models on 10 boards (I7) of G509 and G301. Nothing built, nothing
sent: weights downloaded once from Hugging Face, inference offline on this machine.

    .venv/bin/python experiments/cv_filter/i9_feasibility.py <model key>     # one model per process (memory)

Keys: smolvlm_256m, smolvlm2_500m, qwen3vl_2b, qwen3vl_2b_small (the same Qwen model with a 640 x 480 pixel budget),
qwen3vl_2b_small_int8 (the latter with PyTorch dynamic int8 quantisation of every nn.Linear: int8 weights, activations
quantised on the fly; peak memory then includes the float32 load before quantisation), and qwen3vl_2b_small_int8lm
(the same, applied to the language model only: the vision encoder and the output layer stay float32).
Appends one entry to experiments/cv_filter/i9_feasibility.json: per board the answer, wall time, input and output
tokens; the model's peak resident memory. Greedy decoding, 64 new tokens at most, float32, PyTorch's default threads.
The boards come from data/meva/chain/ (arch_chain.py, MEVA development cameras); data/meva/audit/planche/i9_boards.json
lists them in order.
"""
import json
import resource
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "i9_feasibility.json"
BOARDS = ROOT / "data/meva/audit/planche/i9_boards.json"

PROMPT = ("This is a composite surveillance image. Rows R1 to R3 are zooms on the places where something moved, at "
          "three instants t1, t2, t3 (columns); row V is the whole scene at the same instants. Treat the zoomed places "
          "as a forbidden zone. Question: is there a person in the forbidden zone, a person lying on the ground, or "
          "nothing abnormal? Start your answer with exactly one word: INTRUSION, PERSON_DOWN or NOTHING. Then give one "
          "short sentence saying what you see.")

MODELS = {
    "smolvlm_256m": ("HuggingFaceTB/SmolVLM-256M-Instruct", "smolvlm", None),
    "smolvlm2_500m": ("HuggingFaceTB/SmolVLM2-500M-Video-Instruct", "smolvlm", None),
    "qwen3vl_2b": ("Qwen/Qwen3-VL-2B-Instruct", "qwen", None),
    "qwen3vl_2b_small": ("Qwen/Qwen3-VL-2B-Instruct", "qwen", 640 * 480),
    "qwen3vl_2b_small_int8": ("Qwen/Qwen3-VL-2B-Instruct", "qwen", 640 * 480),
    "qwen3vl_2b_small_int8lm": ("Qwen/Qwen3-VL-2B-Instruct", "qwen", 640 * 480),
}


def load(key):
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor
    repo, family, max_pixels = MODELS[key]
    kw = {}
    if max_pixels:
        kw = {"min_pixels": 64 * 32 * 32, "max_pixels": max_pixels}
    proc = AutoProcessor.from_pretrained(repo, **kw)
    model = AutoModelForImageTextToText.from_pretrained(repo, dtype=torch.float32).eval()
    if key.endswith("_int8"):
        from torch.ao.quantization import quantize_dynamic
        model = quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8)
    elif key.endswith("_int8lm"):  # the language model only; the vision encoder and lm_head stay float32
        from torch.ao.quantization import quantize_dynamic
        model.model.language_model = quantize_dynamic(model.model.language_model, {torch.nn.Linear}, dtype=torch.qint8)
    return proc, model, family


def ask(proc, model, family, image):
    import torch
    if family == "smolvlm":
        messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": PROMPT}]}]
        text = proc.apply_chat_template(messages, add_generation_prompt=True)
        inputs = proc(text=text, images=[image], return_tensors="pt")
    else:
        messages = [{"role": "user", "content": [{"type": "image", "image": image}, {"type": "text", "text": PROMPT}]}]
        inputs = proc.apply_chat_template(messages, tokenize=True, add_generation_prompt=True, return_dict=True,
                                          return_tensors="pt")
    n_in = int(inputs["input_ids"].shape[1])
    with torch.no_grad():
        out = model.generate(**inputs, max_new_tokens=64, do_sample=False)
    new = out[0, n_in:]
    return proc.decode(new, skip_special_tokens=True).strip(), n_in, int(new.shape[0])


def main(key):
    import torch
    from PIL import Image
    boards = json.loads(BOARDS.read_text())
    t0 = time.perf_counter()
    proc, model, family = load(key)
    load_s = time.perf_counter() - t0
    rows = []
    for i, b in enumerate(boards):
        img = Image.open(ROOT / "data/meva/chain" / b["dir"] / b["board"]).convert("RGB")
        t = time.perf_counter()
        answer, n_in, n_out = ask(proc, model, family, img)
        dt = time.perf_counter() - t
        rows.append({"camera": b["camera"], "window": b["window"], "board": b["board"], "seconds": round(dt, 2),
                     "tokens_in": n_in, "tokens_out": n_out, "answer": answer})
        print(f"{key} {i + 1}/10 {b['camera']} w{b['window']}: {dt:.1f} s, {n_in} in, {n_out} out | {answer[:90]}",
              flush=True)
    entry = {"model": key, "repo": MODELS[key][0], "max_pixels": MODELS[key][2], "threads": torch.get_num_threads(),
             "load_s": round(load_s, 1), "peak_rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2),
             "boards": rows}
    data = json.loads(OUT.read_text()) if OUT.exists() else {"prompt": PROMPT, "runs": []}
    data["runs"] = [r for r in data["runs"] if r["model"] != key] + [entry]
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
