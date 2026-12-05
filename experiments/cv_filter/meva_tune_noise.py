"""Variant V4 of the scale-aware T2 threshold: per-cell noise baseline, tuned on development cameras only.

    .venv/bin/python experiments/cv_filter/meva_tune_noise.py      # -> meva_tune_noise.json

At 384 px on a 4x4 grid, cell c is active when its motion share m_c >= max(thr, k * median_c), where median_c is the
median of m_c over the first calib_s seconds of the camera's own stream (calibration; never annotations). The same
rule applies to the persistent-change share with change_threshold scaled by the grid. Windows that start inside the
calibration period are sent and counted (meva_threshold_rules.json, trigger.calibration). CAVIAR: dev videos only.
"""
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import meva_run  # noqa: E402
import meva_tune as mt  # noqa: E402
import replay  # noqa: E402

from security_augmented.activity_filter import US, Sample, windows  # noqa: E402
from security_augmented.video import ingest  # noqa: E402

G = 4
WIDTH = 384


def cell_signals(frames, source_size, p):
    k = np.ones((3, 3), np.uint8)
    mog = cv2.createBackgroundSubtractorMOG2(history=max(1, round(p.mog2_history_s * 1000 / p.sample_step_ms)),
                                             varThreshold=p.mog2_var_threshold, detectShadows=False)
    m_out, c_out, prev = [], [], None
    for f in frames:
        if f.shape[1] != WIDTH:
            h = max(2, round(source_size[1] * WIDTH / source_size[0] / 2) * 2)
            f = cv2.resize(f, (WIDTH, h), interpolation=cv2.INTER_AREA)
        g = cv2.GaussianBlur(f, (p.blur_px, p.blur_px), 0)
        if prev is None:
            mm = np.zeros(g.shape, bool)
        else:
            mask = cv2.morphologyEx(((cv2.absdiff(g, prev) > p.diff_threshold) * 255).astype(np.uint8), cv2.MORPH_OPEN, k)
            mm, _ = mt.kept(mask, p.min_blob_px)
        fg = cv2.morphologyEx(mog.apply(g), cv2.MORPH_OPEN, k)
        cm, _ = mt.kept(((fg == 255) * 255).astype(np.uint8), p.min_blob_px)
        m_out.append(cv2.resize(mm.astype(np.float32), (G, G), interpolation=cv2.INTER_AREA).ravel())
        c_out.append(cv2.resize(cm.astype(np.float32), (G, G), interpolation=cv2.INTER_AREA).ravel())
        prev = g
    return np.array(m_out), np.array(c_out)


def decide_windows(m, c, times, duration, v, p):
    """Normalise each cell by its own threshold so that the unchanged window code compares against thr."""
    times = np.asarray(times)
    calib = times < v["calib_s"] * US
    thr, cthr = v["thr"], p.change_threshold * G * G
    m_thr = np.maximum(thr, v["k"] * np.median(m[calib], axis=0)) if calib.any() else np.full(G * G, thr)
    c_thr = np.maximum(cthr, v["k"] * np.median(c[calib], axis=0)) if calib.any() else np.full(G * G, cthr)
    m_eff = (m / m_thr).max(axis=1) * thr
    c_eff = (c / c_thr).max(axis=1) * p.change_threshold
    samples = [Sample(0, 0, int(t), float(a), float(b), None) for t, a, b in zip(times, m_eff, c_eff)]
    ws = [asdict(w) for w in windows(samples, duration, replace(p, motion_threshold=thr))]
    for w in ws:
        if w["start_us"] < v["calib_s"] * US and not w["send"]:
            w["send"], w["reasons"] = True, ["calibration"]
    return ws


def main():
    p = replace(mt.FROZEN, scale_width=WIDTH)
    cams = []
    for entry in json.loads((HERE / "meva_selection.json").read_text())["shortlist"]:
        z = np.load(meva_run.MEVA / "cache" / f"{entry['camera']}.npz")
        m, c = cell_signals(z["frames"], tuple(z["source_size"].tolist()), p)
        cams.append({"camera": entry["camera"], "stratum": entry["stratum"], "m": m, "c": c, "times": z["times_us"],
                     "dur": int(z["duration_us"]), "events": json.loads(str(z["events"]))})
        print("signals", entry["camera"], flush=True)
    cav = []
    for v in replay.load("dev"):
        an = v["result"]["analysis"]
        video = ingest(Path(an["video"]["source_path"]))
        frames, times = mt.decode_caviar(video, p)
        m, c = cell_signals(frames, (video.width, video.height), p)
        cav.append({"v": v, "m": m, "c": c, "times": times, "dur": video.duration_us, "fl": replay.first_look(an)})
    out = []
    for thr in (0.004, 0.008):
        for k in (2, 4, 8):
            for calib in (30, 60):
                var = {"thr": thr, "k": k, "calib_s": calib}
                rows = []
                for cam in cams:
                    ws = decide_windows(cam["m"], cam["c"], cam["times"], cam["dur"], var, p)
                    lost = [e for e in cam["events"] if not any(
                        w["send"] for w in ws if w["start_us"] < e["end_us"] and w["end_us"] > e["start_us"])]
                    rows.append({"camera": cam["camera"], "stratum": cam["stratum"],
                                 "sent": sum(w["send"] for w in ws), "windows": len(ws),
                                 "obj_lost": sum(e["type"] in mt.OBJECT for e in lost),
                                 "obj": sum(e["type"] in mt.OBJECT for e in cam["events"]),
                                 "ent_lost": sum(e["type"] in mt.ENTRY for e in lost),
                                 "ent": sum(e["type"] in mt.ENTRY for e in cam["events"]),
                                 "lost": len(lost), "events": len(cam["events"])})
                agg = lambda key, st=None: sum(r[key] for r in rows if st is None or r["stratum"] == st)  # noqa: E731
                cl = cfl = csent = cwin = 0
                for x in cav:
                    ws = decide_windows(x["m"], x["c"], x["times"], x["dur"], var, p)
                    _, inc = replay.evaluate(x["v"], x["fl"], ws, [("n/a", None)] * len(x["fl"]))
                    cl += sum(i["lost_entirely"] for i in inc)
                    cfl += sum(i["first_look_status"] == "lost" for i in inc)
                    csent += sum(w["send"] for w in ws)
                    cwin += len(ws)
                q = agg("sent", "quiet") / agg("windows", "quiet")
                ok = (agg("obj_lost") / agg("obj") <= 0.02 and agg("ent_lost") / agg("ent") <= 0.05 and q <= 0.15
                      and cl == 0 and cfl == 0)
                rec = {**var, "per_camera": rows, "quiet_sent_share": q,
                       "busy_sent_share": agg("sent", "busy") / agg("windows", "busy"),
                       "obj_lost": agg("obj_lost"), "obj": agg("obj"), "ent_lost": agg("ent_lost"), "ent": agg("ent"),
                       "lost": agg("lost"), "events": agg("events"),
                       "caviar_dev": {"sent": csent, "windows": cwin, "lost": cl, "fl_lost": cfl},
                       "meets_criteria_on_dev": ok}
                out.append(rec)
                print(f"V4 thr {thr} k {k} calib {calib}s: quiet {q:.1%} busy {rec['busy_sent_share']:.1%} "
                      f"obj {rec['obj_lost']}/{rec['obj']} ent {rec['ent_lost']}/{rec['ent']} all {rec['lost']}/{rec['events']} "
                      f"| CAVIAR dev {csent}/{cwin} lost {cl}+{cfl} | {'OK' if ok else '-'}", flush=True)
    (HERE / "meva_tune_noise.json").write_text(json.dumps({"variant": "V4 per-cell noise baseline, 4x4, 384 px",
                                                           "variants": out}, indent=1) + "\n")


if __name__ == "__main__":
    main()
