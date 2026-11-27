# Security, Augmented: master analysis

27 November 2026. Offline only: no paid call and no footage sent. This document builds on the framing note ([Security_Augmented_Cadrage.md](Security_Augmented_Cadrage.md)), the [architecture audit](architecture-audit.md), P1, P1b, the [cost brief](cost_reduction_brief.md) and the C1/C2 results ([C2_RESULTS.md](../experiments/cv_filter/C2_RESULTS.md)). It does not redo them. It replaces my earlier French draft `strategy-review-2026-11-27.md`, which was written without the slides and the framing note.

**Sources read.**
- The 20 November concept (17 pages) and the 26 November slides (27 pages), both in `docs/`.
- `alignment_note_v2.tex`, the architecture audit, `p1_suspicions.md` and the P1/P1b rules, `PROJECT_STATE.md`.
- The 16 frozen KPI runs, and the code.

**Not read.**
- The `cctv-playground` branch. It is not in this clone. Playground facts come from the audit (§10, read-only at `87c376d`) and from the slides.
- The pitch deck of Ziyi and Roy. Its numbers come from slide 8.

**Labels.**
- **[M]** measured.
- **[D]** derived from measurements, for example dollars = tokens × price.
- **[S]** simulated on archived traces.
- **[A]** assumption.
- **[R]** recommendation.

**Trigger arms.**
- **T0:** every 10 s window goes to the eye.
- **T1:** motion only.
- **T2:** motion plus persistent-change checkpoints, meaning a local "the still scene differs from the background" test, and optionally a sparse VLM checkpoint.

---

## 0. Decision summary (one page)

**Decision.** Build the chain the 26 November deck proposes:

trigger → eye → triage with site knowledge → second look on new frames → rules in code → guard.

Make **four changes** to it, then measure it against two simple baselines on continuous footage.

1. **The trigger is T2 (motion + local persistent-change check), and it already exists.**
   - It is `src/security_augmented/activity_filter.py`, built and tested offline today.
   - It loses no incident on CAVIAR: 13/13 incidents keep their evidence windows, none is delayed [S].
   - The persistent-change part already matters. On the held-out set it alone kept a window in which the person was still on the floor after a fall, and the system had raised an alert there [S]. That window has no reference event, so the frozen rules don't count it, but T1 (motion only) would have thrown it away.
2. **A level-1 alert leaves the system as soon as the eye has seen it, emitted by code.** Agents then corroborate it, add context or flag doubt; they never hold it back. Today every alert waits for the end of the whole analysis [M]. That is the main reason for the 63–135 s median alert time. With this fast path, the alert time is the window wait plus one eye call: median 17.9 s and p90 28.8 s per call [M], so about 18–39 s.
3. **Agents are called only for level-1/2 items, suspicions and operator questions.** The audit showed that 77 % of Verification's effort went to people walking. Investigation's watch-list choices matched a fixed rule in 16/16 runs [M].
4. **"Perception + fixed rules" becomes an official baseline, scored with the same script.**
   - On the frozen runs, the rule "every watch-list first-look observation is an alert" gets 6/8 dev events with 12 alerts and 3/5 held-out events with 10 alerts.
   - The full agent system gets 7/8 with 12 and 3/5 with 8 [S].
   - The agents cost about 52 % of the spend [D].
   - On the Playground site, the agent beat its rules by 2 dismissed bags (12/17 → 14/17). Those are level-1 objects, which our rules forbid dismissing (audit §10).
   - **The agentic value is real but unproven, and the jury will ask.** We must measure it, not assert it.

**Why the trigger decides the economics.**
- At our measured rate, T0 costs about **$9–10 per camera-hour** at the launch price, and twice that from January [D].
- The pitch's own figures ($25 per staff hour, 16 screens per operator) put the human at about **$1.6 per camera-hour** [A].
- So continuous description must cut the eye's input by roughly 95 % before it is cheaper than the person watching. That requires a trigger that passes only a few percent of windows, plus fewer and lighter images per look.
- **CAVIAR cannot show this.** Its clips are short and busy: only 1 of 77 windows is calm, and the trigger saves about 3 % of the cost [S].
- MEVA, which the Playground already uses (CC BY 4.0), can show it, and the trigger replay on it costs **$0**.

**What we commit to for 11 December.** One chain with no access to labels, on replayed continuous footage, scored by one script against two baselines (T0 for the trigger, the rules for the agents). We report what we measure, including failures.

**What would change this decision.**
- If T2 on MEVA removes less than 50 % of windows, or removes a window with an annotated level-1 event: the product story becomes "verify the alerts an existing video system already produces", the 20 November framing. That is still agentic and still has a business case, but it is not continuous monitoring.
- If the rules baseline matches the agents on the context cases: the agents' value is investigation on demand and the evidence file, and we say so.

**Money.** We have no course key and almost no credit. Everything that is required can be done offline for $0. The smallest set of live runs that makes the 11 December claims defensible costs about **$10–13** in Gemini, plus about $1 in Anthropic credit (§6). **The group must decide today who pays.** Without it, the video shows offline replays, labelled as such.

---

## 1. The evolution from 20 to 26 November

**Progress.**
- **Evidence discipline:** frozen rules, exact PTS, verifiable citations, and dev and never-seen sets reported separately.
- **Separated roles:** "the model sees, code measures, the guard decides".
- **Honest failures:** the false fall, objects 0/2 on held-out clips.
- **A first integration point:** the trigger, named as the piece both prototypes miss (slide 10).
- **A scoreboard with guardrails:** a reduction in alerts never counts if a level-1 event is lost.

**What the framing note rightly warns about.** The deck's product sentence ("first look at every camera alert") and its value model (1,000 alerts a day) assume that alerts already exist. That quietly brings back the 20 November product, *verifying the alerts of an existing video system*. Yet the target system detects upstream. Both readings are legitimate, but they have different economics (§8), and the pitch must choose one.

**Fragile assumptions in the deck.**
- **"$2.50–7 per camera per month assuming 2 % of footage is checked."** The 2 % was never measured. On CAVIAR, 91–94 % of windows trigger [S]. On a real site the figure depends on the calm share, which is unknown until we measure continuous footage.
- **"One control room gets back 1 to 2 staff."** The value model is 1,000 alerts a day × 1 minute = 16.7 staff-hours a day of review [D from slide 8]. At a 26 % cut that is $50,948 a year. It needs an alert cut that neither prototype has shown on real detections: 0–20 % for CAVIAR, 24–29 % for a Playground site where 10 of 17 alerts are real.
- **Reconcile the two guardrails.** The deck asks that "at least 9 in 10" level-1 events reach the guard, while the alignment note says "a reduction never counts if a level-1 event is lost". With 5–13 incidents per set, "9 in 10" cannot be checked statistically. **[R]** Keep "0 level-1 lost on dev; any loss on test is reported with its stage and cause" as the rule, and report per-family recall with its confidence interval.
- **The standing-orders demo** ("night 1 against night 2") learns from the same nights it is scored on, unless the learning nights and the scoring nights are separated. **[R]** Learn on nights 1–2, score on night 3, and include at least one level-1 case that a learned rule would have hidden, to show the guard rail holds.

**Value at risk.**
- **The human time baseline** (B5, timed reports and searches) has disappeared from the plan. It is the only measured link between KPIs and money.
- **The 20 November look-alikes** (B2) survive only as Roy's "mostly look-alikes" clip list, and CAVIAR has none. Without look-alikes, alert reduction cannot be measured at all.

---

## 2. Where the evidence stands

| Item | Status | Label |
|---|---|---|
| Eye: describes 10 s windows, cites frames, 1,077 tokens per image, images 98 % of input | Works; `media_resolution` never set | [M] |
| Eye latency per window | median 17.9 s, p90 28.8 s, max 39 s, over 77 calls. One camera that is always active needs 2 calls in flight at once to keep up | [M] |
| Eye misses | All 3 CAVIAR misses happened in Perception (small dark bag, occlusion). No agent can recover them | [M] (audit W8) |
| Trigger T2 | 13/13 incidents keep their evidence; 6–9 % of windows removed; about 0.12 core per 384×288 camera | [S], [M] |
| Trigger weak points | a distant walker gives zero motion (Meet_WalkSplit); a person lying almost still is caught only by the persistent-change test | [S] |
| Floor check: posture probe and doubt signals | Offline only; never run live | [S] |
| Verification "supported" | Same-model agreement. 0/9 suspicions resolved in P1. P1b (fix ready, about $2) not run | [M] |
| Investigation | Rule-identical on watch-list items in 16/16 runs; its search was never used | [M] |
| Reporting | `report.html` ignores it. Its "lead" was a walking person in 9/16 runs | [M] |
| Playground triage with site records | 14/17 vs rules 12/17. The gain comes from dismissing 2 bags. Its detector reads the labels | [M on their site] |
| Per-call instrumentation | Tokens per call [M]; wall clock, request bytes, host and alert time added today; no provider invoice | [M] |
| Continuous footage, look-alikes, human timings, second site | **Missing** | — |

---

## 3. Minimal integrated architecture and resource policy

```
REST    (code, every camera, always)    activity filter on 200 ms samples + persistent-change test + stream health
           | quiet: log the score and PTS only                       | frozen / black / moved camera -> health alert
           v activity, or a still scene that differs (T2)
LOOK    (eye, 1 call)                   the triggered window, +-1 buffered window when activity touches its edge
           |-- level-1 fact or suspicion --> FAST PATH (code): "possible <family>" alert with cited frames, about 20-40 s
           v level-2 or uncertain                     ^ updated in place
INVESTIGATE (agents, bounded per alert)
   Triage / Investigation : site knowledge (zones, hours, roster, badge log, procedures); chooses the next evidence
   Verification           : second look on NEW frames (250 ms, the neighbouring window, another camera); facts + doubt
   Reporting              : the guard-facing case file after approval (code writes facts, model writes prose, checker)
GUARD   approves / dismisses with a reason / reopens; asks follow-up questions; every step in the audit log
```

**When agents are called.**
- Only for a level-1/2 fact, a suspicion (`insufficient_evidence` with a watch-list `possible_category`) or an operator question.
- Level 3 (walking, appearing) is described by code and never routed to an agent.
- This is the audit's R1, applied at the alert level as in the Playground. Every alert gets its own budget (audit §10, change 1).

**Which tools agents choose, and why.** The choice follows the missing evidence, not a fixed sequence:
- **Object left:** the next window (has the person left, and is the object still there?).
- **Object taken:** a 250 ms look around the grasp.
- **Person on the floor:** the neutral posture probe (code measures the facts).
- **Presence out of place:** the site profile and records.

The Playground's "usual route" (a median of 4 tool calls) suggests that most alerts need one or two tools. Their per-alert cap (12 requests, 2 second looks) is the right shape.

**Disagreements and uncertainty.**
- **Eye vs second look:** disagreement becomes a doubt signal shown to the guard, never a silent override.
- **Contradictory context** (roster says cleaner, badge log is silent): "context unclear", with both facts quoted.
- **Missing context:** "unknown", never "authorised".
- **No identity inference:** a badge swipe is an *explanation that may apply*, labelled as such; it never establishes who is in the image.

**Stopping rule** (enforced by code). The agents stop when any of these holds:
- a verdict cites new evidence;
- two inspections add nothing;
- the per-alert budget is spent.

The case file always lists what was not checked.

**Escalation.**
- Level 1 always reaches the guard through the fast path. Agents may rank it lower or add "look closely", but they never dismiss it (alignment rule R3).
- **This conflicts with the Playground's dismissable `unattended_object`.** [R] Keep it visible, ranked low, with the agent's view (the audit's preference). This needs a group decision.

**What stays with the guard:** every action, the closing of a level-1 alert, the approval and revocation of standing orders, and the decision to keep footage.

**What is deliberately not here:** a learned normal model, tracking, Marengo search, sparse VLM checkpoints by default, and new agents.

---

## 4. The specific value of agentic AI against perception + fixed rules

**What is measured today** (small n, two sites, not comparable with each other):

| Comparison | Rules | Agents | Cost and time of agents |
|---|---|---|---|
| CAVIAR dev, 8 events | 6/8, 12 alerts | 7/8, 12 alerts | +about 52 % of spend [D]; alerts at end of run |
| CAVIAR held-out, 5 events | 3/5, 10 alerts | 3/5, 8 alerts | same |
| Playground, 17 alerts | 12/17 verdicts right | 14/17 (+2 bags dismissed) | about $0.01 per alert, about 25 s |
| Investigation, CAVIAR | identical in 16/16 | — | about 9 % of cost |

**Where dynamic investigation can change the outcome, and should be tested:**
1. **Object set down and picked up again vs abandoned** (LeftBag at 1.5–6 s is real handling [M]). Only a look at the following window separates them. A rule alerts on every set-down.
2. **Presence out of place with a plausible explanation**: a scheduled delivery or a rostered cleaner. The decision depends on records the eye cannot see. This is the Playground's demonstrated gain, and the deck's "same footage, two sites" demo.
3. **Suspicions:** the eye suspects a removal but cannot see it. A targeted 250 ms look can settle it. In P1, Perception saw the PickedUp removal 3/3 and Verification still answered "unsupported" because of the question it was asked (P1b fix, not run) [M].
4. **Follow-up questions** ("when was the bag left, and is the person who left it still in view?"): impossible for a fixed rule.

**Where agents should add nothing, and must not be called:**
- routine movement;
- calm scenes;
- a fall seen clearly twice (code measures the facts);
- stream failures;
- anything a threshold on a measured quantity settles (time on the floor, object present at the end).

**The test that settles it.** Same eye output, two downstream arms (rules vs agents), scored per alert as paired differences.

**Keep criterion [R]:** the agents improve at least one of the following without making the other two worse:
- level-1/2 recall;
- false alerts per camera-hour (−30 %);
- guard minutes per correct decision.

Cost is computed offline on archived first looks (§6, E4). If the agents improve none of these, present them honestly as investigation and case-file tools.

---

## 5. Keep / modify / defer

| Keep | Modify | Defer (after a pilot) |
|---|---|---|
| Exact PTS, hashes, replayable citations; rules frozen before results | Fast-path emission of level 1 before the agents | Learned normal, "unusual for this site" |
| Watch-list levels; level 1 never dismissed (in code) | Per-alert flow and budget (Playground skeleton) instead of per-video 4-slot triage | Tracking, re-identification, multi-camera linking of people |
| Floor check: facts + doubt signals | Agents called only for level 1/2, suspicions and questions; P1b only if funded | Marengo search, investigator agent |
| Playground: site records, review, audit log, `report_writer` pattern | Eye input: fewer images per look (5–10) and `media_resolution` low, as one tested bundle | Sparse VLM checkpoints, unless T2 + VLM beats T2 on dev |
| Trigger T2 (`activity_filter.py`) | Trigger: post-buffer on for level-1 zones (labelled a post-test change); stream-health check | Fire/smoke, violence (no suitable data in time) |
| Instrumentation and `calls.json` | Reporting = post-approval writer; the lead is chosen by severity in code | New datasets beyond MEVA, CAVIAR, CAUCAFall |

---

## 6. Experiments (each with its cost)

**Shared rules.**
- One label file (Roy), one scoring script (Julian), ±2 s tolerance, the version frozen before test, and the never-seen set run once.
- T0 output is **never** the truth. The truth is MEVA or CAVIAR annotations plus a blind sample labelled by someone who did not tune prompts.
- Every downstream component is identical across trigger arms.

| ID | Question | Design | Measures | Decision rule (written before) | Cost |
|---|---|---|---|---|---|
| **E1** | Does the trigger save money on continuous footage without losing events? | T1 and T2 replayed on about 4 h of MEVA (2 h dev, 2 h test, different cameras or days), against the annotations | share of windows sent; annotated activities whose windows are all removed, by family; compute per camera-hour | Keep T2 if ≥ 50 % of windows are removed on dev with 0 level-1 lost; freeze; run test once | **$0** (download about 6 GB) |
| **E1b** | What is the marginal value of T2's persistent-change test over T1? | Same replay; windows sent only by `still_change` | level-1 items or annotated static events kept only by T2; its extra windows | T2 if it keeps ≥ 1 level-1 case for ≤ 10 % more windows | **$0** |
| **E1c** | Does the eye find something in windows the trigger removes? (T0 is not truth, but a miss here costs evidence) | Eye on a **random 10 % sample** of removed windows, about 100 windows | share with a watch-list observation, with its 95 % CI | If the CI upper bound is > 2 %, inspect these cases before freezing | about **$2.5** ($1.3 at low res) |
| **E2** | Is the fast path fast enough? | Offline: alert time = window end + measured eye latency, on the 16 runs and E1 | median and p90 time to alert, level 1 | ≤ 30 s median | **$0** |
| **E3** | Cheaper eye input: fewer images and low resolution, one bundle | 6 incident windows + 6 control windows, default vs bundle, 2 repeats | incident still described; no new false security observation; variance between the 2 default repeats | Adopt if no incident is lost and no difference exceeds the variance | about **$0.90** |
| **E4** | Do agents beat rules? | Same first looks; arm "rules" computed offline, arm "agents" from the same run | paired differences per event and per alert; cost; time | §4 criterion | **$0** on archived runs; **$0 extra** on E5 |
| **E5** | Whole chain on continuous test footage, without labels | T2 → eye → agents → rules on the 2 h MEVA test, once | the KPIs of §7 | report as is | about **$7–9** (trigger share unknown: at 30 %, 216 windows × $0.025 + about $2 agents) |
| **E6** | Does site context help without hiding level 1? | Playground triage, with vs without the profile, on cases written beforehand by someone who is not the rules author, including 1 level-1 case a learned rule would hide | false level-2 alerts; any level-1 suppressed | Keep if level-2 false alerts drop, with 0 level-1 suppressed | about **$1** (Anthropic, 3 runs × 2 arms × about 17 alerts) |
| **E7** | Human time saved | Timed and counterbalanced: 3 people × 6 alerts (with / without the case file), no one sees an incident twice; plus 2 reports by hand vs draft | minutes per correct decision; accuracy | Report; no claim without it | **$0** (about 1.5 h of team time; bias noted: participants know the clips) |
| **E8** | P1b suspicion meaning | ready to run (18 runs) | PickedUp resolved ≥ 2/3, no false resolution | as frozen | about **$2** (only if money is left) |

**Minimum funded set:** E1c + E3 + E5 = **about $10–13**, plus E6 about $1 in Anthropic credit. Everything else is free.

**Order:** E1 and E2 (free) by 2 December decide whether E5 is worth paying for. Use the Batch API for E1c if its discount applies (not verified). Retry with backoff on HTTP 429: today media calls do not retry at all.

**Variance.** Before comparing arms, E3's two default repeats bound the run-to-run noise of the eye. The P1 repeats already bound the agents' noise (S4: tokens moved ±6 %). A difference smaller than these bounds is not interpreted.

---

## 7. KPIs

Report everything **separately for preselected clips (CAVIAR, Playground) and for continuous footage (MEVA E1/E5)**, and per family.

| KPI | Numerator / denominator | Method | Target (status) |
|---|---|---|---|
| End-to-end recall per family | incidents with an alert to the guard / all annotated incidents, **including those the trigger removed** | frozen matching, ±2 s | level 1: 0 lost on dev; CI reported (proposal) |
| Critical misses by stage | count, with the first responsible stage: trigger, eye, agents, rules, report | per-call trace | reported |
| False alerts per camera-hour | deduplicated alerts without an incident / hours of continuous footage | MEVA only; meaningless on clips | site budget [A] |
| Time to actionable alert | alert emission (wall clock) − incident start; median, p90 | instrumentation added today | ≤ 30 s median for level 1 |
| Cost per camera-hour | (tokens × dated price + retries + local compute) / hours of footage | `calls.json`; reconcile with the provider's statement | reported with a sensitivity to trigger share |
| Selection efficiency | windows sent / windows; eye calls per hour | trigger log | reported |
| Human effort saved | (minutes without − minutes with assistance) × volume, per task (review, search, report), no double counting | E7 | reported; no claim without it |
| Evidence quality | valid citations / cited; claims visually supported / blind sample rated by 2 people, agreement reported | E5 sample | 100 % valid; ≥ 90 % supported (proposal) |
| Agentic value | paired differences, agents vs rules | E4 | §4 criterion |

The deck's targets (50 % fewer alerts, 30 s, 70 % less report time) stay proposals. **An alert reduction can only be shown on footage with many look-alikes.** On a site where 10 of 17 alerts are real, the maximum possible cut is 41 % [D].

---

## 8. Business case, tied to the measurements

There are two products with different economics. The pitch must say which one it sells. **[R]** Lead with the first, and present the second as the extension the trigger makes possible.

**A. Alert verification (the pitch's model).**
- **Value:** alerts removed × minutes per alert × loaded hourly cost, plus reports × minutes saved × cost.
- **Break-even per incoming alert:** cut rate × 1 min × $25/60 ≥ cost per alert processed. At a 26 % cut, the system may spend up to **$0.11 per alert** [D].
- **What we cost today:**
  - our eye: $0.025 per 10 s look [M];
  - the Playground eye: about $0.006 per clip [M, their site];
  - our agents: about $0.10 per investigated alert [M, P1].
- **So cost is not the problem in mode A; the cut is.** Agents must be selective (only level 1/2 and uncertain cases), or they consume the saving. The deck's 10-cent example makes the same point (slide 12).

**B. Continuous monitoring (the cost-gated extension).**
- **Cost per camera-hour** = trigger share × 360 windows × cost per window + incidents per hour × cost per investigation + local compute (about 0.12 core [M]).

| Trigger share | Cost per camera-hour, 20 images default [D] | Cost per camera-hour, low-res bundle [D, estimate] |
|---|---:|---:|
| 100 % (T0) | $9.0 | about $3 |
| 30 % | $2.7 | about $1 |
| 5 % | $0.45 | about $0.15 |
| 2 % | $0.18 | about $0.06 |

- **Comparison point:** the human at about $1.6 per camera-hour [A: $25/h, 16 screens]. Mode B pays only on quiet cameras and with a lighter eye.
- **Where the value comes from:** more cameras per operator, and fewer missed events through fatigue. That is capacity, not headcount, and the PoC cannot measure it. It can only measure the trigger share (E1) and the minutes per alert (E7).

**What swings the case:**
1. the share of look-alikes in incoming alerts (A);
2. the calm share of camera hours (B);
3. the loaded hourly cost. The pitch uses $25. The Swiss security collective agreement (GAV) minimum is about CHF 25/h gross for category B (2024 decree, to be re-checked for 2026), so the loaded cost is higher [A];
4. the January price change, which doubles the token cost [M, rules.json].

**Capacity freed is not savings realised.** Freed minutes become patrols or more cameras per seat. Headcount falls only if the operator reorganises shifts.

**What a PoC cannot prove without a pilot:**
- the real alert mix of a site;
- operator acceptance and trust;
- night and weather conditions;
- site-specific legal compliance (PFPDT/FDPIC, employee information, 24–72 h retention).

---

## 9. Plan to 11 December (the five workstreams of the deck)

| By | Roy (data) | Chris (eye, trigger) | Julian (validation) | Joshua (agent, guard) | Ziyi + Roy (case, pitch) |
|---|---|---|---|---|---|
| **Fri 27 Nov** (meeting) | Decide: who pays (§6), mode A vs B in the pitch, level-1 objects never dismissed, guardrail wording | | | | |
| **Mon 30 Nov** | MEVA 4 h dev/test split, label file with look-alikes | E1, E1b, E2 offline; eye as one function; stream-health check | Scoring script reads the label file, the trigger log and `calls.json`; rules baseline (E4) built in | Triage reads the site profile; video tool calls our eye; fast path in the review flow | Pitch v2 claims only measured numbers; break-even formula |
| **Wed 2 Dec** (check-in) | **Decision:** is E5 worth paying for? Evidence: E1/E2. Fallback: mode A only, with the existing Playground site |
| **3–6 Dec** | Site records for MEVA test nights | E3 (if funded); freeze trigger and eye settings | E7 timed trial; blind citation sample | Standing orders: learn nights 1–2, score night 3 | Value model on E1/E7 numbers |
| **7–8 Dec** | — | E5 once on test (if funded) | Scoreboard on test; paired E4 | Demo run, no labels | Sensitivity table (§8) |
| **Wed 9 Dec** (check-in) | **Decision:** what can be defended on test. Fallback: offline replays, labelled [S] |
| **9–10 Dec** | **Film with all five** (half a day blocked); check the delivered code; one command replays the evaluation | | | | |
| **Fri 11 Dec** | Hand-in | | | | |

**Must deliver:**
- the label-free chain on continuous footage;
- the T0/T2 comparison;
- the rules baseline;
- the fast path;
- KPIs split by clips and continuous footage.

**Can wait:** standing orders beyond one test, E8, the investigator agent.

**Transparent fallbacks:**
- the stand-in detector only in the demo, said aloud;
- offline replays, labelled;
- "agents did not beat rules on X", reported as a result.

---

## 10. Open questions for the group

1. Who pays for about $10–13 of Gemini and $1 of Anthropic, and is there any course credit route left?
2. Mode A or mode B as the pitch's main case?
3. Can a level-1 object alert ever be dismissed by the agent? (The Playground: yes. Our rules: no.)
4. Do MEVA's annotations cover object set-down and pick-up at the level our families need? This is not verified.
5. Who labels blind, and who is the independent author of the context cases (E6)?
6. Can one practitioner give us three numbers: alerts per operator per shift, minutes per report, cameras per operator?

---

## 11. Pitch sentence

> *Security, Augmented watches every camera continuously with cheap local vision, calls a vision-language model only when something moves or a still scene has changed, and puts critical alerts in front of the operator within seconds. Agents then gather fresh evidence and site context, and state what they could not verify, so the operator decides faster, on proof, with less routine review.*
