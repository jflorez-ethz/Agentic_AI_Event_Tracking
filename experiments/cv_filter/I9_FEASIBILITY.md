# I9 feasibility: a small vision-language model on CPU for triage (1 December 2026)

Feasibility only: nothing was built besides the measuring script. The boards are from step I7 and come from MEVA development cameras. Model weights were downloaded once from Hugging Face; inference ran offline on this machine, and no image was sent anywhere.

**Script:** [i9_feasibility.py](i9_feasibility.py). **Raw results:** [i9_feasibility.json](i9_feasibility.json), with every answer and timing.

## Answer

1. **One board every 10 s per camera is not sustainable on this CPU, even for a single camera.**
   - The only model whose answers make sense, Qwen3-VL-2B with a 640×480 pixel budget, takes 9.3–14.1 s per board (median 11.8 s) using the whole CPU.
   - Even with the answer cut to one word, 9.3 s per board leaves nothing for V3, the stillness signal and the detector.
2. **What the CPU can carry is quiet cameras, where boards are rare.**
   - V3 sends 20–28 % of the windows on quiet cameras, so about one board every 35–50 s per camera on average. That is 3 to 4 quiet cameras per machine at full load, with a queue during bursts.
   - Busy cameras send almost every window: 1 camera already exceeds the CPU.
3. **The two SmolVLM models are not usable for this question.**
   - SmolVLM-256M answers NOTHING to everything, including the man walking down the forbidden stairs.
   - SmolVLM2-500M answers almost at random: PERSON_DOWN for parked cars, NOTHING for the man.
4. **Qwen3-VL-2B gets the intrusion/nothing distinction right, but not "lying".**
   - At 640×480 it gives the right first word on 10 of 10 boards: 2 intrusions and 8 nothing.
   - But both intrusion answers add "a person is lying on the ground", which is false: the man is walking.
   - At full resolution it calls the second intrusion PERSON_DOWN.
   - **Person down cannot be trusted from this model as prompted.** No board here shows a real fall, so that part is not tested at all.

## Machine and setup

- **CPU:** Intel Core i7-1355U (13th gen, 15 W laptop part), 2 performance and 8 efficient cores, 12 threads; PyTorch used 10.
- **Memory:** 31 GB of RAM. No usable GPU (R2_PERSON.md).
- **Inference:** float32, greedy decoding, 64 new tokens at most, one board at a time, each model in its own process.
- **Timing:** one board's preprocessing and generation, after the model is loaded (load time is 3–5 s, paid once).
- **Prompt, the same for all, in English** (small models follow English better): it describes the board (rows R1–R3 are zooms, row V the scene, three instants) and asks the owner's question, "is there a person in the forbidden zone, a person lying on the ground, or nothing abnormal?", to be answered with one first word: INTRUSION, PERSON_DOWN or NOTHING, then one sentence. The exact text is in the JSON.
- **The zooms are to be taken as the forbidden zone.** Whether a place is forbidden is decided by R1's geometry, not by the model; the model only has to say whether a person is there.

## The 10 boards and the expected answers

These come from the replays in `data/meva/chain/` (arch_chain.py, first 5 minutes) and were checked by eye on the boards.

| Camera, window | Sent because | What the board shows | Expected |
|---|---|---|---|
| G509 w12 | still_change | empty stairs and railings | NOTHING |
| G509 w15 | pre_buffer | no zoom, empty stairs | NOTHING |
| G509 w16 | activity | grass, nobody | NOTHING |
| G509 w18 | activity (R1 in the demo zone) | a man with a backpack walking down the stairs | INTRUSION |
| G509 w19 | activity (R1 in the demo zone) | the same man, lower on the stairs | INTRUSION |
| G301 w8 | activity | garage door opening, a van inside | NOTHING |
| G301 w11 | activity | white van leaving the garage | NOTHING |
| G301 w12 | activity | van on the road, compression smears | NOTHING |
| G301 w17 | activity | white SUV on the road | NOTHING |
| G301 w24 | activity | dark SUV on the road | NOTHING |

**Limits of this set.**
- 10 boards, only 2 with a person, and none with a person down. It can show that a model is unusable; it cannot show that one is good enough.
- The boards come from 2 cameras, by day.

## Results

| Model (licence) | Parameters | Input tokens | Seconds per board, median (min–max) | Peak memory | Right first word | Persons found |
|---|---:|---:|---:|---:|---:|---:|
| SmolVLM-256M-Instruct (Apache-2.0) | 0.26 B | 986 | 12.8 (11.2–12.9) | 2.1 GB | 8/10 | 0/2 |
| SmolVLM2-500M-Video-Instruct (Apache-2.0) | 0.51 B | 986 | 14.6 (12.6–15.1) | 2.9 GB | 1/10 | 0/2 |
| Qwen3-VL-2B-Instruct, default resolution (Apache-2.0) | 2.1 B | 1,650 | 50.7 (50.5–55.8) | 13.0 GB | 9/10 | 1/2 |
| **Qwen3-VL-2B-Instruct, 640×480 budget** | 2.1 B | 420 | **11.8 (9.3–14.1)** | 13.0 GB | **10/10** | **2/2** |

- **Where the time goes.** With Qwen at 640×480, a 3-token answer takes 9.3 s and a 25-token sentence about 13.8 s. Reading the board costs about 9 s, and each word written about 0.2 s.
- **SmolVLM's 8/10 is not a score:** it answers NOTHING everywhere, and 8 boards have nothing.
- **SmolVLM2-500M needs `num2words`.** It is not in the project; it was supplied only for this run with `uv run --with num2words`, without changing `.venv` or the lock file.
- **Qwen's descriptions are wrong in a way that matters:** "a person is lying on the ground in the forbidden zone" for a man walking. A triage that used its PERSON_DOWN answer would raise false fall alerts.

## Is one board per 10 s per camera sustainable?

| Case | Boards per camera-minute | CPU needed per camera with Qwen 640×480 (≈ 9.3–11.8 s per board) | Cameras per machine |
|---|---:|---:|---:|
| Worst case: a board every 10 s | 6 | 93–118 % of the CPU | **less than 1** |
| Busy camera (V3 sends 87–96 % of windows) | 5.2–5.8 | 81–113 % | about 1, with no headroom |
| Quiet camera (V3 sends 20–28 %) | 1.2–1.7 | 19–33 % | **3 to 4**, queueing during bursts |

The SmolVLM models are about as slow per board (12–15 s), because their image splitting produces 986 input tokens. Their small size buys nothing here.

## What could change the answer (not measured)

- **Shorter output:** asking for the first word only (3 tokens) saves 2–4 s per board, measured above. It is still not enough for 10 s.
- **Quantised weights** (8- or 4-bit, e.g. a GGUF build run with llama.cpp): often several times faster on CPU. Untested here, and quantisation can change the answers.
- **The Iris Xe integrated GPU with OpenVINO:** not installed, not tested.
- **Smaller boards:** at 640×480 the 480×270 zooms are already scaled down. A smaller budget loses the detail the zooms exist for.
- **Another machine:** a desktop CPU or any supported GPU. This laptop's CPU is the bottleneck, not the method.
- **Fewer boards:** only boards that rules raise (R1 candidates, R2 candidates in triage) instead of every sent window. On G509's first 5 minutes that is 2 boards instead of 5.

## Recommendation for I9

- **Qwen3-VL-2B at a 640×480 budget is the only candidate worth keeping**, as a check on candidates: "is there a person in these zooms?". It is not a fall detector.
- **It is too slow on this laptop to see every sent window.** Feed it only the R1 and R2 candidates, and measure the queue on a real hour before promising latency.
- **Before relying on it for falls,** test it on the CHAD falls once they are labelled (chad_eval_plan.json). This test had none.

## Quantised Qwen3-VL-2B (2 December 2026)

**Answer: none of the quantised versions I could run gets under 10 s without losing correctness.** The 4-bit and block-wise 8-bit versions could not be run (see below).

| Version (640×480 budget, same 10 boards and prompt) | Seconds per board, median (min–max) | Peak memory | Right first word | Answers |
|---|---:|---:|---:|---|
| float32, transformers (reference, above) | 11.8 (9.3–14.1) | 13.0 GB | 10/10 | sensible, but "lying" is wrong |
| PyTorch dynamic int8, every linear layer | 8.1 (6.6–9.0) | 20.2 GB | 0/10 | broken: it repeats the options ("INTRUSION, PERSON_DOWN or NOTHING."), says INTRUSION on cars |
| PyTorch dynamic int8, language model only (vision in float32) | 8.8 (8.6–15.0) | 17.4 GB | 0/10 | broken the same way; on G509 w19 it ignores the format and describes the man |

- **PyTorch dynamic int8** (`torch.ao.quantization.quantize_dynamic`, marked deprecated in favour of `torchao`) uses one scale per weight tensor.
  - It cuts the time by about a quarter, but the model stops following the instruction.
  - The peak memory is higher than in float32, because the float32 weights are loaded before being converted.
- **The official GGUF builds were prepared but not run.** They are Q8_0 (8-bit), Q4_K_M (4-bit) and F16, all `Qwen/Qwen3-VL-2B-Instruct-GGUF`, Apache-2.0, with the F16 image encoder.
  - They quantise by small blocks, which usually keeps the answers far better than one scale per tensor.
  - The script, [i9_quant.py](i9_quant.py), runs llama.cpp b12898 (MIT, CPU build, SHA-256 checked against the release digest, in `~/.local/share/`) as a server on 127.0.0.1. It also runs F16 under llama.cpp, to separate the engine's effect from the quantisation's.
  - **Starting that downloaded binary was refused by the session's permission check.** It needs the owner's approval: run `.venv/bin/python experiments/cv_filter/i9_quant.py` yourself, or allow it.
- **4-bit in PyTorch** would need new packages (`torchao` or `optimum-quanto`), not installed here.

## Demo path to Gemini (not called)

**Code:** `src/security_augmented/triage_gemini.py`, tested with a fake client (`tests/test_triage_gemini.py`). No Gemini call has been made.

- **What is sent, and only that:**
  - R1: one call per intrusion incident confirmed by RF-DETR Nano, on the board of its first window. One incident means one request.
  - R2: one call per sent window that carries an R2 candidate in the triage queue.
  - Every other window stays local.
- **Each call:** one board (JPEG, inline) and a fixed question. The answer is constrained to JSON: verdict INTRUSION, PERSON_DOWN or NOTHING; region; one sentence.
  - Thinking is set to LOW, with at most 1,024 output tokens, thinking included.
- **Safeguard:** no client can be created without `authorized=True` and an API key, as for the existing adapter.
- **Input per call:** 1,120 image tokens (Gemini 3, default resolution, whatever the board's size) plus about 122 question tokens, so about 1,242 tokens.

**Calls counted on 20 minutes per camera** (`i9_gemini_calls.py`, development cameras, R1 confirmation on):

| Camera | Zones | Sent windows | R1 calls (confirmed incidents) | R2 calls | Calls per hour |
|---|---|---:|---:|---:|---:|
| G509 | committed (no forbidden zone) | 21/120 | 0 | 2 | 6 |
| G509 | demo zone (stairs, NOT VALIDATED) | 21/120 | 6 | 2 | 24 |
| G301 | committed | 19/120 | 0 | 3 | 9 |
| G301 | demo zone (garage, NOT VALIDATED) | 19/120 | 0 (7 vehicle pieces rejected by the detector) | 3 | 9 |

**Estimated cost per camera-hour, USD.** Three assumptions for billed output per call: answer only (60 tokens), LOW thinking as typically guessed (400), the cap (1,024). Prices are those recorded on 28 November 2026.

| Camera, zones | Flash-Lite (2026 and 2027) | Flash, 2026 | Flash, from January 2027 |
|---|---|---|---|
| G509, demo zone (24 calls/h) | 0.013 / 0.033 / 0.070 | 0.028 / 0.058 / 0.115 | 0.056 / 0.117 / 0.229 |
| G509, committed (6 calls/h) | 0.003 / 0.008 / 0.018 | 0.007 / 0.015 / 0.029 | 0.014 / 0.029 / 0.057 |
| G301, either (9 calls/h) | 0.005 / 0.012 / 0.026 | 0.010 / 0.022 / 0.043 | 0.021 / 0.044 / 0.086 |

- **The ceiling is far below the operator's 1.56 USD per camera-hour.** Even the worst case, G509 with the demo zone on Flash in 2027 at the output cap, costs 0.23 USD per hour.
- **These are estimates [E]:**
  - The thinking tokens are unknown until a real call.
  - 20 minutes per camera is a short sample.
  - On busy cameras R2 produces many more candidates (R2_STILL.md: 84 queue items per busy camera-hour).
  - The G509 demo zone counts 6 confirmed intrusions in 20 minutes, because people use those stairs; a real forbidden zone would be chosen where nobody should be.

### Busy cameras (G299, G341)

Same path and counting: 20 minutes each, development cameras, no demo zone on these cameras, so R1 never fires and every call is an R2 candidate ([i9_gemini_calls_G299-G341.json](i9_gemini_calls_G299-G341.json)).

| Camera | Sent windows | Calls (20 min) | Calls per hour | Flash-Lite | Flash, 2026 | Flash, from January 2027 |
|---|---:|---:|---:|---|---|---|
| G299 (gym) | 112/120 | 36 | 108 | 0.056 / 0.148 / 0.317 | 0.125 / 0.263 / 0.515 | 0.250 / 0.525 / 1.031 |
| G341 | 119/120 | 15 | 45 | 0.024 / 0.062 / 0.132 | 0.052 / 0.109 / 0.215 | 0.104 / 0.219 / 0.429 |

USD per camera-hour; the three figures are 60 / 400 / 1,024 billed output tokens per call, as above.

- **Busy cameras send 5 to 18 times more calls than the quiet ones,** almost all R2 candidates, which do not beat chance there (R2_STILL.md, R2_PERSON.md).
- **On G299, Flash in 2027 at the output cap reaches 1.03 USD per hour,** two thirds of the operator's 1.56. With the typical thinking guess it is 0.53.
- **The R2 + detector filter (R2_PERSON.md) would cut these calls** (49 to 31 reported windows per busy hour on the development cameras). It is not in the demo path yet.

## First real calls: ready, not run

[gemini_first_calls.py](gemini_first_calls.py) sends at most 10 candidate boards from G509 and G301 (demo zones, R1 confirmed by the detector), then stops.

- **Before sending, it shows what will go:** it writes the boards to `data/meva/gemini_first_calls/` for review, and prints the list and the maximum cost (output at its 1,024-token cap, input at twice the estimate).
- **It sends only after confirmation:** 'send' typed at an interactive terminal.
- **What it records per call:** the answer, the input, thinking and output tokens, the real cost from the reported tokens, the response time and the model version. Results go to `gemini_first_calls.json`.
- **It has not been run.** The owner runs it with their key: `GEMINI_API_KEY=... .venv/bin/python experiments/cv_filter/gemini_first_calls.py`.
- **On the first 20 minutes it should pick 10 of the 11 candidate calls:** G509's 6 confirmed intrusions first, then R2 candidates alternating G509 and G301.
