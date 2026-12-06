# Validation handoff for Julian

5 December 2026, updated 6 December for `v1.1` (the guard screen). From Christian (perception chain), with Joshua's agent layer. Everything here is in the repository at the tag below, except where marked *local only*.

## 1. The version to validate

| | |
|---|---|
| **Tag to validate** | **`v1.1`** on `main` (group repository): the version shown on 11 December |
| Guard screen | new in `v1.1` (Joshua, `cctv-playground/screen/`). `v1.1` = `v1-final` + the screen + a fix to the rules assistant's token count; `git diff v1-final v1.1 -- src tests` is empty |
| Perception chain as evaluated | `v1-gel` (commit `83f835a`). `v1-final` differs only by the English translation of texts and labels (`3dd4f12`): `git diff v1-gel v1-final -- src tests` |
| Agent layer as evaluated | `agent-v1` (Joshua, 4 December). `v1-final` adds Joshua's site rules (off unless `--site-rules`; his golden replay test shows results without them are unchanged), the perception-join tools, and, for the rehearsal: model choice Claude/Gemini (`--provider`, default Claude = evaluated), a spending cap per run, a clip on every card, and a fix to the free key check |
| Rehearsal version | `v1-integration-provider-3` (same code as `v1-final` apart from this file, the README and one run-log field) |

Checks that must pass on `v1.1` (all free, no model call):

```bash
.venv/bin/python -m pytest -q                                   # 528 tests, about 16 min
.venv/bin/python experiments/cv_filter/i1_check.py              # "OK" for G326, G421, G424
.venv/bin/python experiments/cv_filter/arch_chain.py --demo-zone --cameras G509 --r1-confirm   # G509 fallback demo, identical runs
cd cctv-playground && .venv/bin/python -m pytest -q tests       # 776 tests, about 2 min
.venv/bin/python -m pip install -r requirements-screen.txt && .venv/bin/python -m pytest -q screen/tests   # the screen's server tests (380 per Joshua)
cd screen/web && npm install && npm test && npm run test:browser   # the screen's Vitest and Playwright tests (Playwright needs `npx playwright install chromium` once)
```

## 2. Where the results and run records are

**Perception chain, general evaluation (3 December, frozen `v1-gel`):**

| File | What |
|---|---|
| `experiments/cv_filter/GENERAL_EVAL_RESULTS.md` | the results for the team: verdicts, intervals, failure analysis, limits |
| `experiments/cv_filter/general_eval_results.json`, `general_eval_report.md` | the scorer's output: recall by class and source, intervals, false alerts, cost, latencies |
| `experiments/cv_filter/general_eval_analysis.json` | the 17 missed fights, 2 missed falls and 136 incidents with no event, one by one |
| `experiments/cv_filter/ARCHITECTURE.md` §15 | the evaluation plan and the **pass/fail criteria written before the run** (15.6, 15.7) |
| `experiments/cv_filter/general_eval_truth.json`, `general_eval_cuts.json`, `truth/` | ground truth (dataset annotations, plus AI annotations where data was missing; Christian checked 10: 9 right), cut intervals, SHA-256 |
| `data/eval/run/answers.jsonl` | every Gemini answer: tokens, cost, latency, schema check (1,230 calls) |
| `data/eval/run/results/<unit>.json` | per video: the incidents in alert format (`incidents`), camera status (`status`), call log |
| `data/eval/run/journals/`, `manifest.json`, `selection.json` | one outcome per call; what was run and what was kept |
| `experiments/cv_filter/pilot/`, `gemini_pilot_report.md` | the technical pilot before the freeze (152 calls) |

**Agent layer (Joshua):** `cctv-playground/README.md` (results), `cctv-playground/results/` (model comparison, 3 triage runs). Agent runs write `cctv-playground/runs/triage/<date-time>/` (*local only*, git-ignored): `alerts.jsonl`, `updates.jsonl`, `audit.jsonl`, `decisions.jsonl`, `run_log.jsonl` (one line per card), `run.json` (provider, models, cost), `evidence/` (clips).

**Rehearsal (5 December):** perception output `cctv-playground/perception_runs/g509-rehearsal-20261205-1257/G509/` (committed, images excluded); agent runs `runs/triage/20261205-141931` and `20261205-144731` (*local only*, on Christian's machine; the second was checked on screen). Summary: `experiments/cv_filter/ARCHITECTURE.md` §13.4.

## 3. How to run each part again

| Part | Command (from the repository root) | Paid? |
|---|---|---|
| Score the general evaluation from the recorded answers | `git checkout --detach v1-gel && .venv/bin/python experiments/cv_filter/general_eval.py --score`, then `git diff` (it rewrites the result files; on `v1-gel` they should come out identical) | free |
| The chain's evaluation replayed through the agent layer | `cd cctv-playground && .venv/bin/python scripts/never_seen.py import ../data/eval/run never_seen/all && .venv/bin/python scripts/never_seen.py summary never_seen/all` | free |
| Check a perception folder against the agent's field list | `cd cctv-playground && .venv/bin/python scripts/check_perception_run.py perception_runs/<run>` | free |
| Agent and guard's screen on the rehearsal folder | `PROVIDER=gemini bash rehearsal/g509/replay_agent.sh` (or `PROVIDER=auto`) | about 0.01 USD, capped at 0.30 |
| Whole rehearsal (video analysis, agent, screen) | `bash rehearsal/g509/rehearse.sh` | at most 0.10 USD for Gemini, plus the agent |
| Free key check | `cd cctv-playground && .venv/bin/python scripts/check_provider.py --provider gemini` | free |
| Guard screen on the recorded runs | `cd cctv-playground && .venv/bin/python -m screen.server --no-model` (after `npm run build` in `screen/web`; see the root README) | free with `--no-model` |

Keys: `GEMINI_API_KEY` (video analysis; agent on Gemini), `ANTHROPIC_API_KEY` (agent on Claude). The videos are not in git: `data/` holds MEVA, CHAD, UCF-Crime, Le2i and ABODA locally (Christian's machine). Every paid script shows the maximum cost and waits for `send`.

## 4. What is already measured

| Measure | Value | Where |
|---|---|---|
| Recall, person down (60 events, never-seen videos) | 58/60 (96.7 %, interval 91.7–100 %), median 6.5 s, worst 12.4 s: **success** | GENERAL_EVAL_RESULTS.md §1 |
| Recall, fight (60 events) | 43/60 (71.7 %, 60–83 %), median 12.3 s: **failure** | same |
| False alerts, quiet cameras (2.15 h) | 0.93 per hour (0–2.64): **undetermined** (threshold 2) | §2 |
| Cost, quiet cameras | 0.63 USD per camera-hour in 2027, review included (0.43–1.01), against 1.56 USD for an operator: **success** | §2 |
| Busy camera (G424 only, 20 min) | 3.0 false alerts per hour, 1.41 USD/h: undetermined | §2 |
| Gemini latency | median 3.1 s, p99 7.1 s; 3 of 1,230 above 15 s | report |
| Delay **to the registry** (not to a screen) | the medians above, from the annotated start to the incident | §1 |
| Agent, development site (7 cameras, 3 runs) | 8 of 10 real events, median time to alert 11.5 s, 0.05 USD per run | `cctv-playground/README.md` |
| Agent, never-seen replay | linking halves the cards (268 alerts → 133 cards), no fall lost; ABODA hints: 10 of 12 bags reach the guard, 17 of 18 hint cards not filtered | same |
| Delay **to the screen**, rehearsal | 1 event (G509): 19.8 s and 20.4 s on two agent runs (exact microsecond fields; the wall-clock fields give 19 s) | ARCHITECTURE.md §13.4 |

## 5. What is not measured (to say so in the video)

- **Abandoned object:** only 1 case allowed 60 s without its owner (ABODA); not evaluated. The agent's object check (Joshua) is measured on ABODA hints only.
- **Intrusion:** only a fictitious demo zone (G509), drawn by us and not validated by the business; no recall figure.
- **Busy cameras:** one camera (G424). Motion filtering saves almost nothing in a crowd (MEVA_CEILING.md).
- **Night and infrared:** never tested (all MEVA footage is daytime). Fire: not covered.
- **Delay to the screen on the evaluation set:** only on the rehearsal (1 event). Measured to the registry everywhere else.
- **Guard's review time:** estimated at 20 s per alert in the cost; never timed.
- **Agent on Gemini:** used in the rehearsal, never evaluated (Claude is the evaluated setting).
- **False alerts:** the interval is too wide to decide; more hours of normal video would settle it.
- **Guard screen:** a replay of recorded runs, not live; no login and no security review; never used by a real guard. Its tests were run by Joshua; on 6 December they had not yet been run on Christian's machine.

## 6. Delay to the guard's screen: joining Joshua's run log to our registry

Each line of `cctv-playground/runs/triage/<run>/run_log.jsonl` is one card. The fields to use:

| Run-log field | Meaning | Joins with (our registry, `perception_runs/<run>/<camera>/incidents.json`) |
|---|---|---|
| `perception_alert_ids` | our incident ids, as written | `id`, e.g. `G509-20180311-0001` |
| `perception_time_us` | when the card was released to the agent layer, in **video microseconds** | after `clock.incident_us` (an intrusion waits for its first label, at most 15 s) |
| `guard_visible_us` | when the guard could see the card, in video microseconds (empty if never shown) | — |
| `shown[]` with `at_us`, `visible_us`, `spans_us` | the same for each update and follow-up, and the 10 s pieces shown | `evidence[].start_us`, `end_us` |
| `perception_time`, `guard_visible` | the same times as site clock time | `*_wall` fields; `run.json` `origin` = site time of video second 0 |
| `agent_s`, `cost_usd`, `agent_provider`, `agent_models` | agent time and cost for this card | — |

**Delay to the screen = `guard_visible_us` − T0**, where T0 is the observable start of the event in video microseconds. T0 comes from the ground truth (`general_eval_truth.json`, in seconds of the original video). For a cut unit, subtract the cut's start (the `__<start>-<end>` in the unit's file name; `scripts/never_seen.py` does this with `cut_offset_s`). The registry never knows T0: `opened_us` is the start of the first 10 s window, not the event's start.

**Use the `_us` fields, not the wall-clock ones.** The wall-clock times are cut to the second at release, so they can be up to 1 s early.

Worked example, rehearsal run `20261205-144731`: `perception_alert_ids = ["G509-20180311-0001"]`; that incident has `opened_us = 180000000` (16:13:00), which matches the annotated person reaching the stairs at 180 s; `perception_time_us = 193891000`, `guard_visible_us = 199801000`, so the delay is **19.8 s** (agent 5.9 s). The wall-clock fields give 16:13:18.91, about 0.9 s less, because the release time 16:13:13.891 is written as 16:13:13.

A replay uses a jumping clock: the chain's answer arrives at its **recorded** latency, and the agent's time is the measured one. Report the two parts separately: `perception_time_us − T0` (chain), and `guard_visible_us − perception_time_us` (agent and routing).
