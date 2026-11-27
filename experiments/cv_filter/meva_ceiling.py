"""Ceiling, trade-off curves and error analysis of the T2 trigger on MEVA (meva_ceiling_plan.json). Offline, no model call.

    .venv/bin/python experiments/cv_filter/meva_ceiling.py           # -> meva_ceiling.json, meva_ceiling_curves.png
    .venv/bin/python experiments/cv_filter/meva_ceiling.py audit     # -> frames in data/meva/audit, audit sheet + key

Reads the local 384 px caches (meva_cache.py dev / test) and the KPF annotations (activities, geom, types).
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import meva_run  # noqa: E402
import meva_tune as mt  # noqa: E402

from security_augmented.activity_filter import US  # noqa: E402

PLAN = json.loads((HERE / "meva_ceiling_plan.json").read_text())
RULES = json.loads((HERE / "meva_threshold_rules.json").read_text())
DEV = json.loads((HERE / "meva_selection.json").read_text())["shortlist"]
TEST = RULES["shortlist"]
OBJECT, ENTRY = set(RULES["events"]["object_events"]), set(RULES["events"]["entries_exits"])
CONTAMINATED = {"G339"}
FPS = 30.0  # all 44 files probe at 30.000 (meva_results.json)
STEP_US = 200_000
WIN_US = 10 * US
SEED = 20261127
EYE = meva_run.EYE_USD_PER_WINDOW
GATES = {"C2": {"width": 192, "grid": 1, "change": 0.002, "frozen": 0.004,
                "thresholds": [0.0005, 0.001, 0.002, 0.004, 0.008, 0.016]},
         "V3": {"width": 384, "grid": 4, "change": 0.032, "frozen": 0.004,
                "thresholds": [0.001, 0.002, 0.004, 0.008, 0.016, 0.032]}}
AUDIT = meva_run.MEVA / "audit"


# ---------------------------------------------------------------- annotations

Q = r"'?"
GEOM_ID = re.compile(rf"{Q}id1{Q}: (\d+)")
GEOM_TS = re.compile(rf"{Q}ts0{Q}: (\d+)")
GEOM_G = re.compile(rf"{Q}g0{Q}: '?(-?\d+) (-?\d+) (-?\d+) (-?\d+)")


def kpf(clip, suffix):
    return next(meva_run.ANN.rglob(f"{clip}.{suffix}.yml"))


def _yaml_lines(path):
    import yaml
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    for line in path.read_text().splitlines():
        if line.startswith("- "):
            yield yaml.load(line[2:], Loader=loader)


def load_annotations(entry):
    """Tracks keyed by (clip, id1): class, frames -> box (1080p px, camera clock); activities with actor ids.
    Both KPF spellings occur (bare and quoted keys); activities and types are parsed as YAML, geometry by regex."""
    t_start = meva_run.sec(entry["start"])
    tracks, acts = {}, []
    for k, clip in enumerate(entry["clips"]):
        off = (meva_run.sec(clip.split(".")[1]) - t_start) * US
        types = {}
        for d in _yaml_lines(kpf(clip, "types")):
            if "types" in d:
                types[str(d["types"]["id1"])] = next(iter(d["types"]["cset3"]))
        for line in kpf(clip, "geom").read_text().splitlines():
            mi, mt_, mg = GEOM_ID.search(line), GEOM_TS.search(line), GEOM_G.search(line)
            if mi and mt_ and mg:
                tid, f = (clip, mi.group(1)), int(mt_.group(1))
                tr = tracks.setdefault(tid, {"clip": clip, "file": k, "id1": mi.group(1), "cls": types.get(mi.group(1), "?"),
                                             "off": off, "frames": {}})
                tr["frames"][f] = tuple(int(v) for v in mg.groups())
        for d in _yaml_lines(kpf(clip, "activities")):
            act = d.get("act")
            if not act:
                continue
            name = next(iter(act["act2"]))
            if name.startswith("empty"):
                continue
            a, b = act["timespan"][0]["tsr0"]
            acts.append({"type": name, "clip": clip, "start_us": off + int(a / FPS * US),
                         "end_us": off + int((b + 1) / FPS * US), "f0": a, "f1": b,
                         "actors": [(clip, str(x["id1"])) for x in act.get("actors", [])]})
    for tr in tracks.values():
        fr = sorted(tr["frames"])
        tr["f_first"], tr["f_last"] = fr[0], fr[-1]
    return tracks, acts


def t_of(tr, f):
    return tr["off"] + int(f / FPS * US)


def box_at(tr, t_us):
    f = round((t_us - tr["off"]) * FPS / US)
    return tr["frames"].get(f)


def centre_h(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, max(1, b[3] - b[1]))


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


# ---------------------------------------------------------------- oracles

def sample_times(tr):
    t0, t1 = t_of(tr, tr["f_first"]), t_of(tr, tr["f_last"])
    return list(range((t0 + STEP_US - 1) // STEP_US * STEP_US, t1 + 1, STEP_US))


def oracles(tracks, acts, n_windows):
    win = lambda t: int(t // WIN_US)  # noqa: E731
    o = {k: np.zeros(n_windows, bool) for k in ("O1_activity", "O2_present", "O3_moving", "O4_new_actor", "O5_new_or_dwell")}
    for a in acts:
        o["O1_activity"][win(a["start_us"]):min(n_windows, win(a["end_us"] - 1) + 1)] = True
    by_file_last = defaultdict(list)
    for tr in tracks.values():
        by_file_last[tr["file"]].append(tr)
    boundary_artefacts = 0
    for tr in tracks.values():
        ts = sample_times(tr)
        for t in ts:
            if win(t) < n_windows:
                o["O2_present"][win(t)] = True
        # O3: moved >= 0.1 h since t - 1 s, or height changed >= 10 %
        for t in ts:
            b, p = box_at(tr, t), box_at(tr, t - US)
            if b and p:
                (cx, cy, h), (px, py, ph) = centre_h(b), centre_h(p)
                if np.hypot(cx - px, cy - py) >= 0.1 * h or abs(h - ph) >= 0.1 * ph:
                    if win(t) < n_windows:
                        o["O3_moving"][win(t)] = True
        # O4: first box, unless it continues a same-class track from the previous file
        first = tr["frames"][tr["f_first"]]
        artefact = False
        if tr["file"] > 0 and tr["f_first"] < FPS:
            for q in by_file_last[tr["file"] - 1]:
                if q["cls"] == tr["cls"]:
                    last_frames = [f for f in q["frames"] if f > q["f_last"] - FPS]
                    if any(iou(q["frames"][f], first) >= 0.3 for f in last_frames) and \
                            q["off"] + int(q["f_last"] / FPS * US) >= tr["off"] - 2 * US:
                        artefact = True
                        break
        boundary_artefacts += artefact
        if not artefact:
            w0 = win(t_of(tr, tr["f_first"]))
            if w0 < n_windows:
                o["O4_new_actor"][w0] = True
                o["O5_new_or_dwell"][w0] = True
        # O5 dwell: stayed within 0.5 h of the current spot for >= 30 s; send at start, then every 6 windows
        dwell_wins = set()
        for t in ts:
            if t - 30 * US < t_of(tr, tr["f_first"]):
                continue
            b = box_at(tr, t)
            if not b:
                continue
            cx, cy, h = centre_h(b)
            ok = True
            for u in range(t - 30 * US, t, STEP_US):
                q = box_at(tr, u)
                if q is None or np.hypot(centre_h(q)[0] - cx, centre_h(q)[1] - cy) > 0.5 * h:
                    ok = False
                    break
            if ok:
                dwell_wins.add(win(t))
        run_start = None
        for w in sorted(dwell_wins):
            if run_start is None or w - 1 not in dwell_wins:
                run_start = w
            if (w - run_start) % 6 == 0 and w < n_windows:
                o["O5_new_or_dwell"][w] = True
    return o, boundary_artefacts


def lost_under(sent, acts):
    out = []
    for a in acts:
        w0, w1 = int(a["start_us"] // WIN_US), int((a["end_us"] - 1) // WIN_US)
        if not sent[w0:w1 + 1].any():
            out.append(a)
    return out


def summary(sent, acts):
    lost = lost_under(sent, acts)
    return {"windows": int(len(sent)), "sent": int(sent.sum()), "share": round(float(sent.mean()), 4),
            "events": len(acts), "lost": len(lost),
            "obj": sum(a["type"] in OBJECT for a in acts), "obj_lost": sum(a["type"] in OBJECT for a in lost),
            "ent": sum(a["type"] in ENTRY for a in acts), "ent_lost": sum(a["type"] in ENTRY for a in lost),
            "usd_per_camera_hour": round(float(sent.mean()) * 360 * EYE, 3)}


# ---------------------------------------------------------------- sizes

def sizes(tracks, source_size):
    W, H = source_size
    hs, areas = [], []
    for tr in tracks.values():
        for b in tr["frames"].values():
            hs.append(b[3] - b[1])
            areas.append(max(0, b[2] - b[0]) * max(0, b[3] - b[1]))
    hs, areas = np.array(hs, float), np.array(areas, float)
    q = lambda x: {k: round(float(np.percentile(x, p)), 1) for k, p in (("p10", 10), ("median", 50), ("p90", 90))}  # noqa: E731
    out = {"box_frames": int(len(hs)), "height_1080p": q(hs), "area_1080p": q(areas),
           "height_384": q(hs * 384 / W), "area_384": q(areas * (384 / W) ** 2),
           "height_192": q(hs * 192 / W), "area_192": q(areas * (192 / W) ** 2),
           "area_share_image": q(areas / (W * H)), "area_share_cell_4x4": q(areas / (W * H / 16))}
    return out


# ---------------------------------------------------------------- gates

def gate_windows(sig, times, dur, gate, thr):
    p = replace(mt.FROZEN, scale_width=gate["width"], grid=gate["grid"], motion_threshold=thr,
                change_threshold=gate["change"])
    ws, _ = meva_run.score(mt.samples_for(sig, times, {"grid": gate["grid"]}), [], dur, p)
    return ws


def camera_job(args):
    entry, split = args
    cam = entry["camera"]
    z = np.load(meva_run.MEVA / "cache" / f"{cam}.npz")
    frames, times, dur = z["frames"], z["times_us"].tolist(), int(z["duration_us"])
    size = tuple(z["source_size"].tolist())
    tracks, acts = load_annotations(entry)
    n = int(np.ceil(dur / WIN_US))
    o, artefacts = oracles(tracks, acts, n)
    # box time outside the actor's own activity spans
    in_act = out_act = 0
    spans = defaultdict(list)
    for a in acts:
        for actor in a["actors"]:
            spans[actor].append((a["f0"], a["f1"]))
    for tid, tr in tracks.items():
        for f in tr["frames"]:
            if any(f0 <= f <= f1 for f0, f1 in spans.get(tid, [])):
                in_act += 1
            else:
                out_act += 1
    sig = {w: mt.signals(frames, replace(mt.FROZEN, scale_width=w), size) for w in (192, 384)}
    gates = {}
    for name, g in GATES.items():
        gates[name] = {}
        for thr in g["thresholds"]:
            ws = gate_windows(sig[g["width"]], times, dur, g, thr)
            sent = np.array([w["send"] for w in ws], bool)[:n]
            rec = summary(sent, acts)
            if thr == g["frozen"]:
                rec["windows_detail"] = [{"i": w["index"], "start_us": w["start_us"], "score": w["score"],
                                          "send": w["send"], "reasons": w["reasons"]} for w in ws[:n]]
                rec["lost_events"] = [{k: a[k] for k in ("type", "clip", "start_us", "end_us", "f0", "f1", "actors")}
                                      for a in lost_under(sent, acts)]
            gates[name][str(thr)] = rec
    # peak motion sample per window for V3 frozen (for the eye checks)
    peak = {}
    for i in range(n):
        lo, hi = i * WIN_US, (i + 1) * WIN_US
        idx = [k for k, t in enumerate(times) if lo <= t < hi]
        if idx:
            peak[i] = {"first": times[idx[0]], "last": times[idx[-1]],
                       "peak": times[max(idx, key=lambda k: sig[384][k]["m4"])]}
    return {"camera": cam, "split": split, "stratum": entry["stratum"], "counted": cam not in CONTAMINATED,
            "source_size": list(size), "duration_us": dur, "n_windows": n,
            "tracks": len(tracks), "track_classes": dict(Counter(t["cls"] for t in tracks.values())),
            "boundary_artefacts": artefacts,
            "box_frames_in_own_activity": in_act, "box_frames_outside_own_activity": out_act,
            "sizes": sizes(tracks, size),
            "oracles": {k: {**summary(v, acts), "sent_windows": np.flatnonzero(v).tolist()} for k, v in o.items()},
            "gates": gates, "window_times": peak,
            "events_by_type": dict(Counter(a["type"] for a in acts))}


# ---------------------------------------------------------------- error analysis

def classify_lost(cam_row, tracks, gate_name):
    g = GATES[gate_name]
    W, H = cam_row["source_size"]
    w = g["width"]
    h = max(2, round(H * w / W / 2) * 2)
    ref_area = w * h / (g["grid"] ** 2)
    need = g["frozen"] * ref_area
    s = w / W
    out = []
    for e in cam_row["gates"][gate_name][str(g["frozen"])]["lost_events"]:
        trs = [tracks[tuple(a)] for a in e["actors"] if tuple(a) in tracks]
        boxes = [(tr, f, b) for tr in trs for f, b in tr["frames"].items() if e["f0"] <= f <= e["f1"]]
        if not boxes:
            cat, detail = "no_box", {}
        else:
            amax = max((b[2] - b[0]) * (b[3] - b[1]) for _, _, b in boxes) * s * s
            moving = False
            for tr, f, b in boxes:
                if f % 6:
                    continue
                p = tr["frames"].get(f - 30)
                if p:
                    (cx, cy, hh), (px, py, ph) = centre_h(b), centre_h(p)
                    if np.hypot(cx - px, cy - py) >= 0.1 * hh or abs(hh - ph) >= 0.1 * ph:
                        moving = True
                        break
            detail = {"max_box_area_px": round(amax, 1), "needed_px": round(need, 1), "moving": moving}
            cat = "too_small" if amax < need else ("still" if not moving else "other")
        out.append({**{k: e[k] for k in ("type", "clip", "start_us", "end_us", "f0", "f1")}, "category": cat, **detail})
    return out


# ---------------------------------------------------------------- curves and bootstrap

def pooled(rows, key_sent="sent", key_win="windows"):
    s, w = sum(r[key_sent] for r in rows), sum(r[key_win] for r in rows)
    e, lost = sum(r["events"] for r in rows), sum(r["lost"] for r in rows)
    return s / w if w else float("nan"), (e - lost) / e if e else float("nan")


def bootstrap(rows, B=10000, seed=SEED):
    rng = np.random.default_rng(seed)
    n = len(rows)
    shares, recalls = [], []
    for _ in range(B):
        pick = [rows[i] for i in rng.integers(0, n, n)]
        a, b = pooled(pick)
        shares.append(a)
        recalls.append(b)
    ci = lambda x: [round(float(np.nanpercentile(x, 2.5)), 4), round(float(np.nanpercentile(x, 97.5)), 4)]  # noqa: E731
    s, r = pooled(rows)
    return {"cameras": n, "share": round(s, 4), "share_ci": ci(shares), "recall": round(r, 4), "recall_ci": ci(recalls)}


def cells(cams):
    out = {}
    for split in ("dev", "test"):
        for stratum in ("quiet", "busy"):
            rows = [c for c in cams if c["split"] == split and c["stratum"] == stratum and c["counted"]]
            if rows:
                out[f"{split}/{stratum}"] = rows
    return out


def plot(cams, path):
    """Four panels (dev/test x quiet/busy): pooled curves (thick), per-camera curves (thin), oracles, frozen points."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    fig, axes = plt.subplots(2, 2, figsize=(11, 9), sharey=True)
    colours = {"C2": "#4C78A8", "V3": "#E45756"}
    marks = {"O1_activity": "s", "O3_moving": "v", "O4_new_actor": "D", "O5_new_or_dwell": "P"}
    for (r, split), (k, stratum) in [((r, sp), (k, st)) for r, sp in enumerate(("dev", "test"))
                                       for k, st in enumerate(("quiet", "busy"))]:
        ax = axes[r][k]
        rows = [c for c in cams if c["split"] == split and c["stratum"] == stratum and c["counted"]]
        for g, spec in GATES.items():
            for c in rows:
                pts = [c["gates"][g][str(t)] for t in spec["thresholds"]]
                ax.plot([p["share"] for p in pts], [1 - p["lost"] / p["events"] for p in pts], "-", color=colours[g],
                        lw=0.7, alpha=0.35)
            pp = [pooled([c["gates"][g][str(t)] for c in rows]) for t in spec["thresholds"]]
            ax.plot([a for a, _ in pp], [b for _, b in pp], "-", color=colours[g], lw=2.4)
            f = pooled([c["gates"][g][str(spec["frozen"])] for c in rows])
            ax.plot(*f, "o", color=colours[g], ms=9, mfc="white", mew=2)
        for o, m in marks.items():
            ax.plot(*pooled([c["oracles"][o] for c in rows]), m, color="#222", ms=8, mfc="none", mew=1.5)
        ax.axvline(0.15 if stratum == "quiet" else 0.5, color="#888", lw=1, ls=":")
        ax.set_title(f"{split}, {stratum}: " + ", ".join(c["camera"] for c in rows), fontsize=10)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1.03)
        ax.grid(alpha=0.25)
        if r == 1:
            ax.set_xlabel("share of 10 s windows sent")
        if k == 0:
            ax.set_ylabel("share of annotated events recalled")
    handles = [Line2D([], [], color=colours["C2"], lw=2.4, label="C2 gate (whole image, 192 px), pooled"),
               Line2D([], [], color=colours["V3"], lw=2.4, label="V3 gate (4x4 cells, 384 px), pooled"),
               Line2D([], [], color="#777", lw=0.7, label="per camera"),
               Line2D([], [], marker="o", color="#555", mfc="white", mew=2, ls="", label="frozen point (0.004)"),
               Line2D([], [], color="#888", ls=":", label="target: 15 % quiet / 50 % busy")]
    handles += [Line2D([], [], marker=m, color="#222", mfc="none", ls="", label=o) for o, m in marks.items()]
    fig.legend(handles=handles, loc="lower center", ncol=3, fontsize=8.5, frameon=False)
    fig.suptitle("MEVA: windows sent vs annotated events recalled (G339 excluded: possibly contaminated)", fontsize=11)
    fig.tight_layout(rect=(0, 0.09, 1, 0.97))
    fig.savefig(path, dpi=120)


# ---------------------------------------------------------------- main

def main():
    jobs = [(e, "dev") for e in DEV] + [(e, "test") for e in TEST]
    with ProcessPoolExecutor(max_workers=4) as ex:
        cams = list(ex.map(camera_job, jobs))
    entries = {e["camera"]: e for e, _ in jobs}
    lost_cls = {}
    for c in cams:
        tracks, _ = load_annotations(entries[c["camera"]])
        lost_cls[c["camera"]] = {g: classify_lost(c, tracks, g) for g in GATES}
        print(c["camera"], c["split"], c["stratum"], {k: f'{v["sent"]}/{v["windows"]} lost {v["lost"]}'
                                                      for k, v in c["oracles"].items()}, flush=True)
    boot = {}
    for cell, rows in cells(cams).items():
        boot[cell] = {"oracles": {k: bootstrap([r["oracles"][k] for r in rows]) for k in rows[0]["oracles"]},
                      "gates": {g: {str(t): bootstrap([r["gates"][g][str(t)] for r in rows]) for t in spec["thresholds"]}
                                for g, spec in GATES.items()}}
    out = {"plan": "meva_ceiling_plan.json", "cameras": cams, "lost_classified": lost_cls, "bootstrap": boot,
           "eye_usd_per_window": EYE}
    (HERE / "meva_ceiling.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    plot(cams, HERE / "meva_ceiling_curves.png")


# ---------------------------------------------------------------- audit frames

def locate(entry, t_us):
    """Camera time -> (video path, clip, seconds into the file)."""
    t_start = meva_run.sec(entry["start"])
    for clip, key in zip(entry["clips"], entry["keys"]):
        off = (meva_run.sec(clip.split(".")[1]) - t_start) * US
        end = (meva_run.sec(clip.split(".")[2]) - t_start) * US
        if off <= t_us < end:
            return meva_run.MEVA / "videos" / Path(key).name, clip, (t_us - off) / US
    clip, key = entry["clips"][-1], entry["keys"][-1]
    off = (meva_run.sec(clip.split(".")[1]) - t_start) * US
    return meva_run.MEVA / "videos" / Path(key).name, clip, (t_us - off) / US


def grab(entry, t_us, out, box=None, width=640):
    path, clip, s = locate(entry, t_us)
    vf = f"scale={width}:-2"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{s:.3f}", "-i", str(path), "-frames:v", "1",
                    "-vf", vf, "-q:v", "3", str(out)], check=True)
    if box is not None:
        import cv2
        img = cv2.imread(str(out))
        k = width / 1920
        for b in box:
            cv2.rectangle(img, (int(b[0] * k), int(b[1] * k)), (int(b[2] * k), int(b[3] * k)), (0, 0, 255), 2)
        cv2.imwrite(str(out), img)
    return clip, round(s * FPS)


def motion_boxes(entry, t_us, prev_us):
    """Moving-blob boxes (1080p px) at one sample, recomputed from the 384 px cache as the V3 scorer sees them."""
    import cv2
    z = np.load(meva_run.MEVA / "cache" / f"{entry['camera']}.npz", mmap_mode="r")
    times = z["times_us"]
    i, j = int(np.searchsorted(times, t_us)), int(np.searchsorted(times, prev_us))
    a, b = (cv2.GaussianBlur(np.asarray(z["frames"][k]), (5, 5), 0) for k in (j, i))
    mask = cv2.morphologyEx(((cv2.absdiff(b, a) > 12) * 255).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    k = int(z["source_size"][0]) / 384
    return [(x * k, y * k, (x + w) * k, (y + h) * k) for x, y, w, h, area in stats[1:] if area >= 12]


def audit():
    import cv2
    res = json.loads((HERE / "meva_ceiling.json").read_text())
    entries = {e["camera"]: e for e in DEV + TEST}
    sent_empty, dropped = [], []
    for c in res["cameras"]:
        o1 = set(c["oracles"]["O1_activity"]["sent_windows"])
        for w in c["gates"]["V3"]["0.004"]["windows_detail"]:
            item = (c["camera"], w["i"])
            if w["send"] and w["i"] not in o1 and "calibration" not in w["reasons"]:
                sent_empty.append(item)
            elif not w["send"]:
                dropped.append(item)
    rng = random.Random(SEED)
    a = rng.sample(sorted(sent_empty), 40)
    b = rng.sample(sorted(dropped), 40)
    items = [("sent_no_activity", x) for x in a] + [("dropped", x) for x in b]
    rng.shuffle(items)
    AUDIT.mkdir(parents=True, exist_ok=True)
    cams = {c["camera"]: c for c in res["cameras"]}
    sheet, key = [], {}
    for n, (kind, (cam, i)) in enumerate(items, 1):
        wt = cams[cam]["window_times"][str(i)]
        e = entries[cam]
        item_id = f"A{n:02d}"
        paths = []
        for tag in ("first", "peak", "last"):
            p = AUDIT / f"{item_id}_{tag}.jpg"
            clip, frame = grab(e, wt[tag], p)
            paths.append(str(p.relative_to(meva_run.ROOT)))
        sheet.append({"item": item_id, "camera": cam, "clip": locate(e, wt["first"])[1],
                      "start_s": round(i * 10.0, 1), "end_s": round(i * 10.0 + 10, 1),
                      "frames": " ".join(paths), "label": "", "notes": ""})
        key[item_id] = {"kind": kind, "camera": cam, "window": i}
        if kind == "sent_no_activity":  # annotated copy with the moving-blob box, for my own classification
            boxes = motion_boxes(e, wt["peak"], wt["peak"] - STEP_US)
            frames = []
            for tag in ("first", "peak", "last"):
                q = AUDIT / f"{item_id}_{tag}_box.jpg"
                grab(e, wt[tag], q, box=boxes if tag == "peak" else None)
                frames.append(cv2.imread(str(q)))
            cv2.imwrite(str(AUDIT / f"{item_id}_eye.jpg"), np.hstack(frames))
    import csv
    with open(HERE / "meva_audit_sheet.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(sheet[0]))
        w.writeheader()
        w.writerows(sheet)
    (HERE / "meva_audit_key.json").write_text(json.dumps({
        "sheet": "meva_audit_sheet.csv", "drawn": "random.Random(20261127): 40 of the V3 @ 0.004 sent windows with no "
        "annotated activity, then 40 of the V3-dropped windows, then shuffled", "pool_sizes":
        {"sent_no_activity": len(sent_empty), "dropped": len(dropped)},
        "labels": ["person", "vehicle", "other real movement (door, object, animal)", "lighting, shadow or reflection",
                   "vegetation or weather", "compression or sensor noise", "nothing visible"],
        "key": key}, indent=1) + "\n")
    print(len(sheet), "items; pools", len(sent_empty), len(dropped))


if __name__ == "__main__":
    audit() if sys.argv[1:] == ["audit"] else main()
