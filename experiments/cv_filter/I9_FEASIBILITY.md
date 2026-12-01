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
