"""Tune a scale-aware T2 threshold on development cameras only (meva_threshold_rules.json). Offline, no model call.

    .venv/bin/python experiments/cv_filter/meva_tune.py        # -> meva_tune.json

Signals per sample are computed once per (camera, analysis width): whole-image motion share (the frozen score),
the largest per-cell share on a GxG grid, and the largest moving blob; the same for the persistent-change mask.
Variants only choose which signal and threshold feed the unchanged window and decision code (activity_filter.windows).
Development = the 6 MEVA cameras of meva_selection.json (cached by meva_cache.py) and the 9 CAVIAR dev KPI videos;
the 7 CAVIAR held-out videos are not scored here: they are checked once, with the frozen choice (S4).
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
import replay  # noqa: E402

from security_augmented.activity_filter import US, FilterParams, Sample, windows  # noqa: E402
from security_augmented.video import ingest  # noqa: E402

FROZEN = replace(FilterParams(), **json.loads((HERE / "frozen_params.json").read_text())["params"])
RULES = json.loads((HERE / "meva_threshold_rules.json").read_text())
OBJECT = set(RULES["events"]["object_events"])
ENTRY = set(RULES["events"]["entries_exits"])
GRIDS = (1, 2, 3, 4)


def kept(mask, min_px):
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    ok = np.zeros(n, bool)
    ok[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_px
    largest = int(stats[1:, cv2.CC_STAT_AREA][ok[1:]].max()) if ok[1:].any() else 0
    return ok[labels], largest


def signals(frames, params, source_size):
    """Per sample: motion share, per-grid max cell share, largest blob (pixels); same for change."""
    p = params
    w = p.scale_width
    k = np.ones((3, 3), np.uint8)
    mog = cv2.createBackgroundSubtractorMOG2(history=max(1, round(p.mog2_history_s * 1000 / p.sample_step_ms)),
                                             varThreshold=p.mog2_var_threshold, detectShadows=False)
    out, prev = [], None
    for f in frames:
        if f.shape[1] != w:
            h = max(2, round(source_size[1] * w / source_size[0] / 2) * 2)
            f = cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA)
        g = cv2.GaussianBlur(f, (p.blur_px, p.blur_px), 0)
        row = {}
        if prev is None:
            mm = np.zeros(g.shape, bool)
        else:
            mask = cv2.morphologyEx(((cv2.absdiff(g, prev) > p.diff_threshold) * 255).astype(np.uint8), cv2.MORPH_OPEN, k)
            mm, row["blob"] = kept(mask, p.min_blob_px)
        fg = cv2.morphologyEx(mog.apply(g), cv2.MORPH_OPEN, k)
        cm, row["cblob"] = kept(((fg == 255) * 255).astype(np.uint8), p.min_blob_px)
        for G in GRIDS:
            row[f"m{G}"] = float(cv2.resize(mm.astype(np.float32), (G, G), interpolation=cv2.INTER_AREA).max())
            row[f"c{G}"] = float(cv2.resize(cm.astype(np.float32), (G, G), interpolation=cv2.INTER_AREA).max())
        row["pixels"] = g.shape[0] * g.shape[1]
        out.append(row)
        prev = g
    return out


def samples_for(sig, times_us, variant):
    """Build Sample objects whose motion/changed are the variant's signal, scaled so the window threshold applies."""
    G = variant.get("grid", 1)
    out = []
    for s, t in zip(sig, times_us):
        out.append(Sample(0, 0, int(t), s[f"m{G}"], s[f"c{G}"], None))
    return out


def caviar(variant, width):
    """C2 measures on the 16 frozen KPI runs for one variant."""
    res = {}
    for split in ("dev",):
        videos = replay.load(split)
        per_video = []
        for v in videos:
            an = v["result"]["analysis"]
            key = (v["name"], width)
            if key not in CAVIAR_SIG:
                video = ingest(Path(an["video"]["source_path"]))
                from security_augmented.activity_filter import sample_video
                base = replace(FROZEN, scale_width=width)
                # decode once at this width with the frozen sampler, keep frames for all grids
                frames, times = decode_caviar(video, base)
                CAVIAR_SIG[key] = (signals(frames, base, (video.width, video.height)), times, video.duration_us)
                v["_fl"] = replay.first_look(an)
            sig, times, dur = CAVIAR_SIG[key]
            params = replace(FROZEN, scale_width=width, motion_threshold=variant["threshold"],
                             change_threshold=variant.get("change_threshold", FROZEN.change_threshold))
            ws = [asdict(w) for w in windows(samples_for(sig, times, variant), dur, params)]
            fl = replay.first_look(an)
            labels = [("n/a", None)] * len(fl)
            _, incidents = replay.evaluate(v, fl, ws, labels)
            per_video.append({"name": v["name"], "sent": sum(w["send"] for w in ws), "windows": len(ws),
                              "lost": [i for i in incidents if i["lost_entirely"]],
                              "fl_lost": [i for i in incidents if i["first_look_status"] == "lost"],
                              "delayed": [i for i in incidents if i["first_look_status"] == "delayed"]})
        res[split] = {"sent": sum(p["sent"] for p in per_video), "windows": sum(p["windows"] for p in per_video),
                      "lost": sum(len(p["lost"]) for p in per_video), "fl_lost": sum(len(p["fl_lost"]) for p in per_video),
                      "delayed": sum(len(p["delayed"]) for p in per_video)}
    return res


CAVIAR_SIG = {}


def decode_caviar(video, p):
    import subprocess
    from bisect import bisect_left
    from fractions import Fraction

    tb = Fraction(video.time_base_num, video.time_base_den)
    times = [int((pts - video.first_display_pts) * tb * US) for pts in video.frame_pts]
    wanted, t = set(), 0
    while t < video.duration_us:
        i = bisect_left(times, t)
        if i < len(times):
            wanted.add(i)
        t += p.sample_step_ms * 1000
    w = p.scale_width
    h = max(2, round(video.height * w / video.width / 2) * 2)
    proc = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", video.source_path, "-map", f"0:{video.stream_index}",
                             "-fps_mode", "passthrough", "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo",
                             "pipe:1"], stdout=subprocess.PIPE)
    frames, ts, n = [], [], 0
    while len(chunk := proc.stdout.read(w * h)) == w * h:
        if n in wanted:
            frames.append(np.frombuffer(chunk, np.uint8).reshape(h, w))
            ts.append(times[n])
        n += 1
    proc.wait()
    return frames, ts


def meva(variant, width, cams):
    rows = []
    for cam in cams:
        sig, times, dur, events, stratum = cam["sig"][width], cam["times"], cam["dur"], cam["events"], cam["stratum"]
        params = replace(FROZEN, scale_width=width, motion_threshold=variant["threshold"],
                         change_threshold=variant.get("change_threshold", FROZEN.change_threshold))
        ws, s = meva_run.score(samples_for(sig, times, variant), events, dur, params)
        lost = s["lost_events"]
        rows.append({"camera": cam["camera"], "stratum": stratum, "sent": s["sent"], "windows": s["windows"],
                     "lost": s["lost"], "events": s["events"],
                     "obj_lost": sum(e["type"] in OBJECT for e in lost), "obj": sum(e["type"] in OBJECT for e in events),
                     "ent_lost": sum(e["type"] in ENTRY for e in lost), "ent": sum(e["type"] in ENTRY for e in events)})
    agg = lambda k, st=None: sum(r[k] for r in rows if st is None or r["stratum"] == st)  # noqa: E731
    return {"per_camera": rows,
            "quiet_sent_share": agg("sent", "quiet") / agg("windows", "quiet"),
            "busy_sent_share": agg("sent", "busy") / agg("windows", "busy"),
            "obj_lost_share": agg("obj_lost") / max(1, agg("obj")), "obj_lost": agg("obj_lost"), "obj": agg("obj"),
            "ent_lost_share": agg("ent_lost") / max(1, agg("ent")), "ent_lost": agg("ent_lost"), "ent": agg("ent"),
            "lost": agg("lost"), "events": agg("events")}


def main():
    cams = []
    for entry in json.loads((HERE / "meva_selection.json").read_text())["shortlist"]:
        z = np.load(meva_run.MEVA / "cache" / f"{entry['camera']}.npz")
        cams.append({"camera": entry["camera"], "stratum": entry["stratum"], "frames": z["frames"],
                     "times": z["times_us"].tolist(), "dur": int(z["duration_us"]), "events": json.loads(str(z["events"])),
                     "size": tuple(z["source_size"].tolist()), "sig": {}})
    variants = []
    # V0: frozen score (whole-image share) at 192 px, for reference. V1: whole-image share at a higher analysis width.
    # V2: largest cell share on a GxG grid (per-region scores). V3: V2 at 384 px.
    grid = [("V0 frozen", 192, {"grid": 1}, [0.004]),
            ("V1 whole image, 384 px", 384, {"grid": 1}, [0.0005, 0.001, 0.002, 0.004]),
            ("V2 per-cell 3x3, 192 px", 192, {"grid": 3}, [0.004, 0.008, 0.016, 0.032]),
            ("V2 per-cell 4x4, 192 px", 192, {"grid": 4}, [0.004, 0.008, 0.016, 0.032]),
            ("V3 per-cell 4x4, 384 px", 384, {"grid": 4}, [0.004, 0.008, 0.016, 0.032])]
    for name, width, opts, thresholds in grid:
        for cam in cams:
            if width not in cam["sig"]:
                cam["sig"][width] = signals(cam["frames"], replace(FROZEN, scale_width=width), cam["size"])
        for thr in thresholds:
            v = {**opts, "threshold": thr, "change_threshold": FROZEN.change_threshold * opts["grid"] ** 2
                 if opts["grid"] > 1 else FROZEN.change_threshold}
            m = meva(v, width, cams)
            c = caviar(v, width)
            ok = (m["obj_lost_share"] <= 0.02 and m["ent_lost_share"] <= 0.05 and m["quiet_sent_share"] <= 0.15
                  and c["dev"]["lost"] == 0 and c["dev"]["fl_lost"] == 0)
            variants.append({"name": name, "width": width, **v, "meva": m, "caviar": c, "meets_criteria_on_dev": ok})
            print(f"{name:26} thr {thr:<7} quiet {m['quiet_sent_share']:.1%} busy {m['busy_sent_share']:.1%} "
                  f"obj {m['obj_lost']}/{m['obj']} ent {m['ent_lost']}/{m['ent']} all {m['lost']}/{m['events']} | "
                  f"CAVIAR dev sent {c['dev']['sent']}/{c['dev']['windows']} lost {c['dev']['lost']}+{c['dev']['fl_lost']} "
                  f"| {'OK' if ok else '-'}", flush=True)
    (HERE / "meva_tune.json").write_text(json.dumps({"rules": "meva_threshold_rules.json + correction_1",
                                                     "frozen_base": asdict(FROZEN), "variants": variants}, indent=1) + "\n")


if __name__ == "__main__":
    main()
