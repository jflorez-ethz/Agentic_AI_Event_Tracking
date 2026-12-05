"""Independent check: score the T2 gates with NIST's ActEV_Scorer (meva_ceiling_plan.json, independent_check).

    .venv/bin/python experiments/cv_filter/meva_actev.py SCORER_DIR SCORER_PYTHON    # -> meva_actev.json

SCORER_DIR is a local, unmodified clone of github.com/usnistgov/ActEV_Scorer; SCORER_PYTHON a Python with its
requirements. Each camera's 20 min stream is one 'file' on the camera clock at 30 fps (frame = t x 30).
Reference: the KPF activities (meva_ceiling.load_annotations). System output for one gate: for every activity type
in the index, one detection per run of consecutive sent windows, presenceConf = the run's maximum window score.
Protocol ActEV_SDL_V2 (correct = >= 1 s of temporal overlap, or >= 50 % of a reference shorter than 1 s;
one-to-one alignment; time-based false alarm).
"""
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import meva_ceiling as mc  # noqa: E402

FPS = 30


def frame(t_us):
    return max(1, int(round(t_us * FPS / 1_000_000)) + 1)


def build(res, gate, thr, per_window=False):
    entries = {e["camera"]: e for e in mc.DEV + mc.TEST}
    ref, sys_acts, files, types = [], [], {}, set()
    aid = 0
    for c in res["cameras"]:
        fname = f"{c['camera']}.avi"
        files[fname] = {"framerate": float(FPS), "selected": {"1": 1, str(frame(c["duration_us"])): 0}}
        _, acts = mc.load_annotations(entries[c["camera"]])
        for a in acts:
            aid += 1
            types.add(a["type"])
            ref.append({"activity": a["type"], "activityID": aid,
                        "localization": {fname: {str(frame(a["start_us"])): 1, str(frame(a["end_us"])): 0}}})
        c["_acts"] = acts
    sid = 0
    for c in res["cameras"]:
        fname = f"{c['camera']}.avi"
        rec = c["gates"][gate][thr]
        if "windows_detail" not in rec:
            raise SystemExit(f"{gate} {thr}: only frozen points keep per-window detail")
        runs, cur = [], None
        for w in rec["windows_detail"]:
            if w["send"]:
                if cur is None or per_window:
                    cur = {"start": w["start_us"], "end": w["start_us"] + mc.WIN_US, "conf": w["score"]}
                    runs.append(cur)
                else:
                    cur["end"] = w["start_us"] + mc.WIN_US
                    cur["conf"] = max(cur["conf"], w["score"])
            else:
                cur = None
        for t in sorted(types):
            for r in runs:
                sid += 1
                sys_acts.append({"activity": t, "activityID": sid, "presenceConf": round(min(1.0, r["conf"]), 6),
                                 "alertFrame": frame(r["end"]),
                                 "localization": {fname: {str(frame(r["start"])): 1,
                                                          str(min(frame(r["end"]), frame(c["duration_us"]))): 0}}})
    return ({"filesProcessed": list(files), "activities": ref},
            {"filesProcessed": list(files), "activities": sys_acts,
             "processingReport": {"fileStatuses": {f: {"status": "success", "message": ""} for f in files},
                                  "siteSpecific": {}}},
            files, {t: {} for t in sorted(types)})


def run(scorer_dir, py, res, gate, thr, per_window):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        ref, sysout, files, acts = build(res, gate, thr, per_window)
        for name, obj in (("ref", ref), ("sys", sysout), ("file", files), ("act", acts)):
            (d / f"{name}.json").write_text(json.dumps(obj))
        cmd = [py, "ActEV_Scorer.py", "ActEV_SDL_V2", "-s", str(d / "sys.json"), "-r", str(d / "ref.json"),
               "-a", str(d / "act.json"), "-f", str(d / "file.json"), "-o", str(d / "out"), "-d", "-n", "8", "-F"]
        p = subprocess.run(cmd, cwd=scorer_dir, capture_output=True, text=True)
        if p.returncode:
            return {"error": (p.stdout + p.stderr)[-3000:]}
        out = d / "out"
        scores = {}
        for line in (out / "scores_by_activity.csv").read_text().splitlines()[1:]:
            parts = line.split("|")
            if len(parts) >= 3:
                scores.setdefault(parts[0], {})[parts[1]] = parts[2]
        aggregated = (out / "scores_aggregated.csv").read_text()
        # count missed reference instances from the alignment (CD = correct detection, MD = missed)
        md = defaultdict(int)
        cd = defaultdict(int)
        for line in (out / "alignment.csv").read_text().splitlines()[1:]:
            parts = line.split("|")
            if parts[1] == "MD":
                md[parts[0]] += 1
            elif parts[1] == "CD":
                cd[parts[0]] += 1
        return {"missed": sum(md.values()), "correct": sum(cd.values()), "missed_by_type": dict(md),
                "aggregated_csv": aggregated, "per_activity_p_miss_full_output": {
                    a: v.get("p_miss@1rfa") or v.get("p_miss@1tfa") for a, v in scores.items()},
                "scores_by_activity_keys": sorted({k for v in scores.values() for k in v})[:60]}


def main():
    scorer_dir, py = sys.argv[1], sys.argv[2]
    res = json.loads((HERE / "meva_ceiling.json").read_text())
    out = {"scorer": "usnistgov/ActEV_Scorer (local clone, unmodified)", "protocol": "ActEV_SDL_V2", "runs": {}}
    ours = {}
    for gate in mc.GATES:
        thr = str(mc.GATES[gate]["frozen"])
        ours[gate] = sum(c["gates"][gate][thr]["lost"] for c in res["cameras"])
        for per_window in (False, True):
            key = f"{gate}@{thr}" + (" per-window" if per_window else " per-run")
            out["runs"][key] = run(scorer_dir, py, res, gate, thr, per_window)
            r = out["runs"][key]
            print(key, "ours lost", ours[gate], "| scorer", {k: r.get(k) for k in ("missed", "correct", "error")}, flush=True)
    out["ours_lost"] = ours
    # Agreement check where the one-to-one alignment should not bite: the 6 quiet cameras (sparse activity)
    quiet = {**res, "cameras": [c for c in res["cameras"] if c["stratum"] == "quiet"]}
    out["quiet_only"] = {}
    for gate in mc.GATES:
        thr = str(mc.GATES[gate]["frozen"])
        r = run(scorer_dir, py, quiet, gate, thr, True)
        mine = [(c["camera"], e["type"], e["start_us"]) for c in quiet["cameras"] for e in c["gates"][gate][thr]["lost_events"]]
        out["quiet_only"][f"{gate}@{thr} per-window"] = {"ours_lost": len(mine), "ours_events": sum(
            c["gates"][gate][thr]["events"] for c in quiet["cameras"]), "scorer_missed": r.get("missed"),
            "scorer_correct": r.get("correct"), "scorer_missed_by_type": r.get("missed_by_type"),
            "ours_lost_by_type": dict(__import__("collections").Counter(t for _, t, _ in mine)), "error": r.get("error")}
        print("quiet only", gate, out["quiet_only"][f"{gate}@{thr} per-window"], flush=True)
    out["references"] = sum(len(c["_acts"]) for c in res["cameras"])
    for c in res["cameras"]:
        c.pop("_acts", None)
    out["note"] = ("SDL_V2 aligns system and reference instances one-to-one per activity type. A gate emits one "
                   "detection per sent window (or run), so several same-type references inside one sent window can "
                   "match only one detection: the scorer then counts the rest as missed although the gate sent them. "
                   "nAUDC is not reported by this protocol version (its computation is commented out in the scorer).")
    (HERE / "meva_actev.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
