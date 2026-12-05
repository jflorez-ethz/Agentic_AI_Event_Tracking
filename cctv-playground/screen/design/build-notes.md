# Guard screen: Member 4's answers and corrections to the build brief (5 December 2026)

Read this after `guard-screen-build-brief.md`. Where the two differ, this file wins. Every answer was checked against the code at `fcad25a`.

## Where things go

- Every path in the brief is relative to `cctv-playground/`. The new folder is `cctv-playground/screen/`.
- Branch `guard-screen` from `agent-integration` at `fcad25a`. Member 2 has already merged `agent-integration` into his `integration` branch, so `agent-integration` itself stays as it is until Member 4 moves it.
- This hand-off folder is `../../guard-screen-handoff/` seen from `cctv-playground/`. The perception worktree is `../../perception-prototype/` and is read-only.
- First commit: copy this folder into `cctv-playground/screen/design/` (it holds no frame and no key), and write the plan to `cctv-playground/docs/plans/2026-12-05-guard-screen-plan.md`.
- Add to `.gitignore`: `screen/web/node_modules/`, `screen/web/dist/`, and the output folders of Playwright and Vitest. `runs/`, `site_real/` and `never_seen/` are ignored already.

## Section 13 of the brief, settled

1. **Dependencies:** approved as proposed. Python packages go into the existing `.venv` from a new `requirements-screen.txt`. Run `node -v` first. If Node is missing or older than 20, stop and say so; this is the only question allowed at the start.
2. **Footage sources and credit lines** (three sources, all `used: true` and `show_images: true`):
   - `meva`: CAM-01, CAM-02, CAM-03, CAM-05, CAM-06 and CAM-07 of the demo site, and NS-140 to NS-143 of the never-seen run. Credit: "Footage: MEVA dataset, Kitware Inc. and IARPA, mevadata.org, CC BY 4.0."
   - `caucafall`: CAM-04 of the demo site. Credit: "Footage: CAUCAFall dataset, Universidad del Cauca, Mendeley Data, doi:10.17632/7w7fccy7ky, CC BY 4.0."
   - `aboda`: NS-121 to NS-131 of the never-seen run. Credit: "Footage: ABODA dataset, github.com/kevinlin311tw/ABODA, shown for research use." ABODA has no licence file. The group may switch it off, and that must stay a one-word change in the settings file.
   - The mapping lives in `screen/settings.yaml`. Nothing is derived from file paths at run time.
3. **`AlertStore.update` on the copy: yes.** `AlertStore._merged()` applies every field of an update row of kind `agent` to its alert. One row with `verdict: dismiss`, `explained_by: rule`, the `rule_id` and the reason makes `confirm` and `reopen` valid for that alert. No existing module changes.
4. **Follow-ups: yes.** One close decides every alert of the card, in order. In the base run each follow-up has its card's verdict (A-004 and A-006 with A-001: `dismiss`; A-005 with A-002: `escalate`). If a follow-up's verdict differs from its card's, use the decision of the same meaning that its verdict allows (a real incident: `approve` or `reopen`; a false alarm or a confirmed explanation: `dismiss` or `confirm`), write what happened to `session.jsonl`, and go on. Do not stop for this.
5. **Port and commands:** port 8787, or the next free one. After a build, one command starts everything. The README section gives the exact commands for a first start, a normal start, the tests and the full no-overlap run.

## Corrections and additions

- **A fresh clone must show the replay.** `runs/`, `site_real/` and `never_seen/` are git-ignored, so a clone has no recorded run and no site index. Commit a sample under `screen/sample/`: for each of the two runs its text files (no `evidence/`, about 0.5 MB each) and its index. In the never-seen index, cut each `file` to its file name, because the original holds absolute paths of one Mac. Before committing, check that the sample holds no image data, no absolute path and no key. `settings.yaml` names the live folder and falls back to the sample when the live folder is missing. The tests use the sample only.
- **No paid call in this session.** Build and test both model paths (the assistant's turn, the report draft) with fakes, as the existing tests do. Do not ask for a live call. The final report says how Member 4 tries each one once, with its cost.
- **No stop for "ask Member 4".** The brief says "stop and ask" in a few places. Items 3 and 4 above answer them. For anything else, take the choice that changes least, write it under "Decisions as built" in the plan, and go on.
- **Existing modules stay untouched.** The existing tests (723) pass at every commit. If a change to an existing module looks unavoidable, do not make it: leave that item out, and say so in the final report.
- **Keep the normal test run fast.** The full no-overlap matrix (18 widths, two heights, two themes, every state) is its own command. After each step run a short set: widths 360, 768, 1280 and 1920 at height 1080, light theme. Run the full matrix at the end of steps 3, 10 and 13. Both must fail on a fault.
- **The server never sends an absolute path or the key to the browser,** and binds to `127.0.0.1` only.
- **Brief, section 2, "one step at a time":** that rule was for the design chat. This session works through all thirteen steps without waiting.
