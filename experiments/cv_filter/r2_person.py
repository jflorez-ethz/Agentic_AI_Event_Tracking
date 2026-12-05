"""R2 followed by a pretrained person detector and pose model (r2_person_plan.json). Offline, CPU, nothing sent.

    .venv/bin/python experiments/cv_filter/r2_person.py     # -> r2_person.json

Development cameras only; native frames are decoded from the local MEVA videos and stay in memory.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
import meva_ceiling as mc  # noqa: E402
import r2_still as r1  # noqa: E402
import r2_still_2 as r2  # noqa: E402

from security_augmented.incidents import pieces  # noqa: E402
from security_augmented.person_check import PERSON, PERSON_OR_BAG, crop_rect, iou, keep, piece_rect, posture  # noqa: E402
from security_augmented.stillness import US, StillnessScorer, StillParams, reports  # noqa: E402

PLAN = json.loads((HERE / "r2_person_plan.json").read_text())
DEV = mc.DEV
BUSY = r2.BUSY
R2_INPUTS = {"chosen": StillParams(memory_s=60, cell_threshold=0.016, dwell_s=30),
             "permissive": StillParams(memory_s=60, cell_threshold=0.004, dwell_s=15)}
DETECTORS = ["rfdetr_nano_384", "rfdetr_medium_576", "rfdetr_medium_native"]
THRS, FRAMES, CLASSES = [0.3, 0.5], ["single", "two"], {"P": PERSON, "PO": PERSON_OR_BAG}
SIZE_BINS = [(0, 34), (34, 52), (52, 100), (100, 10 ** 6)]
WINDOW = 10 * US


# ---------------------------------------------------------------- frames and models

def frame(entry, size, t_us):
    path, _, s = mc.locate(entry, int(t_us))
    W, H = size
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{max(0.0, s):.3f}", "-i", str(path),
                          "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                         capture_output=True, check=True).stdout
    if len(raw) != W * H * 3:
        raise RuntimeError(f"{entry['camera']} t={t_us}: {len(raw)} bytes, expected {W * H * 3}")
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3)


class Detectors:
    def __init__(self):
        import rfdetr
        self.m = {"nano": rfdetr.RFDETRNano(), "medium": rfdetr.RFDETRMedium()}
        self.ms = defaultdict(list)

    def __call__(self, name, crop, offset):
        from PIL import Image
        img = Image.fromarray(crop)
        model = self.m["nano" if "nano" in name else "medium"]
        shape = None
        if name.endswith("native"):
            h, w = crop.shape[:2]
            shape = (math.ceil(h / 32) * 32, math.ceil(w / 32) * 32)
        t = time.perf_counter()
        d = model.predict(img, threshold=0.1, shape=shape)
        self.ms[name].append((time.perf_counter() - t) * 1000)
        ox, oy = offset
        return [(float(b[0]) + ox, float(b[1]) + oy, float(b[2]) + ox, float(b[3]) + oy, float(c), str(k))
                for b, c, k in zip(d.xyxy, d.confidence, d.data["class_name"])]


class Pose:
    def __init__(self):
        import torch
        from transformers import VitPoseForPoseEstimation, VitPoseImageProcessor
        self.torch = torch
        self.proc = VitPoseImageProcessor.from_pretrained("usyd-community/vitpose-base-simple")
        self.model = VitPoseForPoseEstimation.from_pretrained("usyd-community/vitpose-base-simple").eval()
        self.ms = []

    def __call__(self, image, box):
        """image: RGB array; box: (x0, y0, x1, y1) in image pixels. Returns (keypoints, scores)."""
        coco = [[[box[0], box[1], box[2] - box[0], box[3] - box[1]]]]
        t = time.perf_counter()
        inputs = self.proc(image, boxes=coco, return_tensors="pt")
        with self.torch.no_grad():
            out = self.model(**inputs)
        res = self.proc.post_process_pose_estimation(out, boxes=coco)[0][0]
        self.ms.append((time.perf_counter() - t) * 1000)
        return res["keypoints"].tolist(), res["scores"].tolist()


# ---------------------------------------------------------------- R2 onset pieces

def onset_pieces(shares, times, duration, p):
    first = {}  # (window, cell) -> first onset time
    for t, _, onsets in reports(shares, times, p):
        if t >= duration:
            continue
        for c in onsets:
            first.setdefault((int(t // WINDOW), c), t)
    by_w = defaultdict(set)
    for (k, c) in first:
        by_w[k].add(c)
    out = []
    for k, cells in sorted(by_w.items()):
        for pc in pieces(sorted(cells)):
            out.append({"window": k, "cells": pc, "t_rep": min(first[(k, c)] for c in pc)})
    return out


# ---------------------------------------------------------------- main

def main(out_path: Path = HERE / "r2_person.json"):
    det, pose = Detectors(), Pose()
    eye_key = {k["item"]: k for k in json.loads((mc.meva_run.MEVA / "audit" / "r2b" / "key.json").read_text())}
    eye_lab = json.loads((HERE / "r2_still_2_eye.json").read_text())["labels"]
    cams = {}
    for e in DEV:
        cam = e["camera"]
        frames_c, times, duration, size = r1.cache(cam)
        sc = StillnessScorer(StillParams(memory_s=60))
        shares = [sc(f) for f in frames_c]
        main_truth, _, _, _, _ = r2.truths(e, size, duration)
        tracks, acts = mc.load_annotations(e)
        pcs = {name: onset_pieces(shares, times, duration, p) for name, p in R2_INPUTS.items()}
        # crop requests: (t_us, cells) -> detections per detector
        req = set()
        for name in pcs:
            for x in pcs[name]:
                req.add((x["t_rep"], tuple(x["cells"])))
                req.add((x["t_rep"] - 10 * US, tuple(x["cells"])))
        eyes = [(k, v) for k, v in eye_key.items() if v["camera"] == cam]
        for _, v in eyes:
            req.add((v["report_us"], tuple(v["cells"])))
            req.add((v["report_us"] - 10 * US, tuple(v["cells"])))
        # truth crops for detection by size and posture
        tcrops = []
        for x in main_truth:
            if x["kind"] != "person":
                continue
            tr = tracks[tuple(x["cluster"][1:].split("/"))]
            b = mc.box_at(tr, x["te_us"])
            if b:
                tcrops.append({"kind": "still_person", "t": x["te_us"], "box": b})
        for a in acts:
            if a["type"] not in ("person_sits_down", "person_stands_up"):
                continue
            for actor in a["actors"]:
                tr = tracks.get(tuple(actor))
                if tr is None or tr["cls"] != "person":
                    continue
                fr = [f for f in tr["frames"] if a["f0"] <= f <= a["f1"]]
                if fr and a["end_us"] + 2 * US < duration:
                    tcrops.append({"kind": "sitting" if a["type"] == "person_sits_down" else "standing",
                                   "t": a["end_us"] + 2 * US, "box": tr["frames"][max(fr)]})
        for x in tcrops:
            x["cells"] = tuple(sorted(r1.box_cells(x["box"], size)))
            req.add((x["t"], x["cells"]))
        print(cam, "crops", len(req), "pieces", {k: len(v) for k, v in pcs.items()}, "truth crops", len(tcrops), flush=True)
        dets, frames_cache = {}, {}
        for i, (t, cells) in enumerate(sorted(req)):
            if t not in frames_cache:
                frames_cache.clear()
                frames_cache[t] = frame(e, size, max(0, t))
            img = frames_cache[t]
            x0, y0, x1, y1 = crop_rect(list(cells), size)
            crop = np.ascontiguousarray(img[y0:y1, x0:x1])
            dets[(t, cells)] = {d: det(d, crop, (x0, y0)) for d in DETECTORS}
            # posture on truth sit/stand crops
            if i % 50 == 0:
                print(" ", cam, i, "/", len(req), flush=True)
        for x in tcrops:
            if x["kind"] in ("sitting", "standing"):
                img = frame(e, size, x["t"])
                persons = [b for b in dets[(x["t"], x["cells"])]["rfdetr_medium_native"] if b[5] == "person" and b[4] >= 0.3]
                best = max(persons, key=lambda b: iou(b, x["box"]), default=None)
                matched = best is not None and iou(best, x["box"]) >= 0.3
                use = best[:4] if matched else tuple(x["box"])
                k, s = pose(img, use)
                x["posture"] = posture(k, s, use)
                x["pose_box"] = "detector" if matched else "annotated"
        cams[cam] = {"entry": e, "size": size, "duration": duration, "truth": main_truth, "pieces": pcs,
                     "dets": dets, "tcrops": tcrops, "eyes": eyes}
    res = evaluate(cams, eye_lab)
    res["caviar_fall_illustrative"] = caviar_fall(det, pose)
    res["speed_ms"] = {d: {"median": round(float(np.median(v)), 1), "p95": round(float(np.percentile(v, 95)), 1), "n": len(v)}
                       for d, v in det.ms.items()}
    res["speed_ms"]["vitpose_base"] = {"median": round(float(np.median(pose.ms)), 1),
                                       "p95": round(float(np.percentile(pose.ms, 95)), 1), "n": len(pose.ms)}
    out_path.write_text(json.dumps(res, indent=1) + "\n")
    print("chosen", res["chosen"], res["selection"])


def kept_pieces(c, r2_name, d, thr, frames_rule, classes):
    out = []
    for x in c["pieces"][r2_name]:
        rect = piece_rect(x["cells"], c["size"])
        now = c["dets"][(x["t_rep"], tuple(x["cells"]))][d]
        before = c["dets"][(x["t_rep"] - 10 * US, tuple(x["cells"]))][d] if frames_rule == "two" else None
        if keep(now, rect, classes=CLASSES[classes], thr=thr, boxes_before=before):
            out.append(x)
    return out


def cands_of(ps):
    by_w = defaultdict(set)
    for x in ps:
        by_w[x["window"]].update(x["cells"])
    return [((k + 1) * WINDOW, cells) for k, cells in sorted(by_w.items())]


def evaluate(cams, eye_lab):
    variants = []
    for r2_name in R2_INPUTS:
        for d in DETECTORS:
            for thr in THRS:
                for fr in FRAMES:
                    for cl in CLASSES:
                        rows = []
                        for cam, c in cams.items():
                            ps = kept_pieces(c, r2_name, d, thr, fr, cl)
                            cands, raw = cands_of(ps), cands_of(c["pieces"][r2_name])
                            persons = [x for x in c["truth"] if x["kind"] == "person"]
                            objs = [x for x in c["truth"] if x["kind"] == "object"]
                            dur = c["duration"]
                            raw_hit = [x for x in persons if r2.hit(x, raw, dur)]
                            rows.append({"camera": cam, "stratum": c["entry"]["stratum"], "hours": dur / US / 3600,
                                         "pieces_in": len(c["pieces"][r2_name]), "pieces_kept": len(ps),
                                         "reported_windows": len(cands), "reported_windows_unfiltered": len(raw),
                                         "persons": len(persons), "persons_hit": sum(r2.hit(x, cands, dur) for x in persons),
                                         "persons_hit_unfiltered": len(raw_hit),
                                         "persons_kept": sum(r2.hit(x, cands, dur) for x in raw_hit),
                                         "objects": len(objs), "objects_hit": sum(r2.hit(x, cands, dur) for x in objs),
                                         "chance": r2.chance_test(c["truth"], cands, dur)})
                        v = {"r2": r2_name, "detector": d, "thr": thr, "frames": fr, "classes": cl, "per_camera": rows}
                        for st in ("quiet", "busy"):
                            rr = [x for x in rows if x["stratum"] == st]
                            h = sum(x["hours"] for x in rr) or float("inf")  # no camera in this stratum: 0 per hour
                            v[st] = {"reported_windows_per_h": round(sum(x["reported_windows"] for x in rr) / h, 2),
                                     "unfiltered_windows_per_h": round(sum(x["reported_windows_unfiltered"] for x in rr) / h, 2)}
                        g = lambda k: sum(x[k] for x in rows)  # noqa: E731
                        v["recall_all"] = round((g("persons_hit") + g("objects_hit")) / max(1, g("persons") + g("objects")), 4)
                        v["persons_kept"] = f'{g("persons_kept")}/{g("persons_hit_unfiltered")}'
                        if r2_name == "chosen":
                            v["eye"] = eye_check(cams, eye_lab, d, thr, fr, cl)
                        variants.append(v)
    best, how = select(variants)
    return {"plan": "r2_person_plan.json", "variants": variants, "chosen": {k: best[k] for k in ("r2", "detector", "thr", "frames", "classes")},
            "selection": how, "busy_cameras_passing": [x["camera"] for x in best["per_camera"] if x["camera"] in BUSY and x["chance"]["passes"]],
            "by_size": by_size(cams), "posture": posture_table(cams)}


def eye_check(cams, eye_lab, d, thr, fr, cl):
    false_removed = real_kept = n_false = n_real = 0
    items = {}
    for cam, c in cams.items():
        for k, v in c["eyes"]:
            rect = piece_rect(v["cells"], c["size"])
            now = c["dets"][(v["report_us"], tuple(v["cells"]))][d]
            before = c["dets"][(v["report_us"] - 10 * US, tuple(v["cells"]))][d] if fr == "two" else None
            kept_ = keep(now, rect, classes=CLASSES[cl], thr=thr, boxes_before=before)
            items[k] = kept_
            if eye_lab[k]["false_alert"]:
                n_false += 1
                false_removed += not kept_
            else:
                n_real += 1
                real_kept += kept_
    return {"false_removed": f"{false_removed}/{n_false}", "real_kept": f"{real_kept}/{n_real}", "kept": items}


def select(variants):
    lim = lambda v: v["quiet"]["reported_windows_per_h"] <= 10 and v["busy"]["reported_windows_per_h"] <= 30  # noqa: E731
    bp = lambda v: sum(x["chance"]["passes"] for x in v["per_camera"] if x["camera"] in BUSY)  # noqa: E731
    lo = lambda v: float(np.mean([x["chance"].get("diff_ci95", [-1])[0] for x in v["per_camera"] if x["camera"] in BUSY]))  # noqa: E731
    speed = {d: i for i, d in enumerate(DETECTORS)}
    ok = [v for v in variants if lim(v)]
    full = [v for v in ok if bp(v) == len(BUSY)]
    if full:
        return sorted(full, key=lambda v: (-v["recall_all"], v["busy"]["reported_windows_per_h"], speed[v["detector"]]))[0], \
            "limits met and chance test passed on all busy cameras"
    if ok:
        b = sorted(ok, key=lambda v: (-bp(v), -lo(v), v["busy"]["reported_windows_per_h"]))[0]
        return b, f"no variant passes the chance test on all busy cameras; best has {bp(b)}/{len(BUSY)}"
    return sorted(variants, key=lambda v: v["busy"]["reported_windows_per_h"])[0], "no variant meets the rate limits"


def by_size(cams):
    out = {}
    for d in DETECTORS:
        for thr in THRS:
            bins = {f"{a}-{b if b < 10 ** 6 else ''}": {"n": 0, "detected": 0} for a, b in SIZE_BINS}
            boxes_total = boxes_matched = 0
            for c in cams.values():
                for x in c["tcrops"]:
                    h = x["box"][3] - x["box"][1]
                    key = next(f"{a}-{b if b < 10 ** 6 else ''}" for a, b in SIZE_BINS if a <= h < b)
                    ps = [b for b in c["dets"][(x["t"], x["cells"])][d] if b[5] == "person" and b[4] >= thr]
                    bins[key]["n"] += 1
                    bins[key]["detected"] += any(iou(b, x["box"]) >= 0.3 for b in ps)
                    boxes_total += len(ps)
                    boxes_matched += sum(any(iou(b, y["box"]) >= 0.3 for y in c["tcrops"] if y["t"] == x["t"]) for b in ps)
            for v in bins.values():
                v["rate"] = round(v["detected"] / v["n"], 3) if v["n"] else None
            out[f"{d}@{thr}"] = {"detection_by_height_px": bins,
                                 "precision_lower_bound": round(boxes_matched / boxes_total, 3) if boxes_total else None}
    return out


def posture_table(cams):
    t = defaultdict(lambda: defaultdict(int))
    sizes = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for c in cams.values():
        for x in c["tcrops"]:
            if "posture" in x:
                t[x["kind"]][x["posture"]] += 1
                h = x["box"][3] - x["box"][1]
                key = next(f"{a}-{b if b < 10 ** 6 else ''}" for a, b in SIZE_BINS if a <= h < b)
                sizes[x["kind"]][key][0] += 1
                sizes[x["kind"]][key][1] += x["posture"] == x["kind"]
    return {"counts": {k: dict(v) for k, v in t.items()},
            "accuracy_by_height_px": {k: {b: f"{c[1]}/{c[0]}" for b, c in v.items()} for k, v in sizes.items()}}


def caviar_fall(det, pose):
    """Illustrative (not a criterion): Rest_FallOnFloor, 5 frames 2-10 s after the XML fall time 26.44 s."""
    path = ROOT / "data/raw/Rest_FallOnFloor.mpg"
    out = []
    for dt in (2, 4, 6, 8, 10):
        s = 26.44 + dt
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{s:.3f}", "-i", str(path), "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True).stdout
        img = np.frombuffer(raw, np.uint8).reshape(288, 384, 3)
        boxes = [b for b in det("rfdetr_medium_native", img, (0, 0)) if b[5] == "person" and b[4] >= 0.3]
        out.append({"t_s": round(s, 2), "persons": [{"box": [round(v) for v in b[:4]], "conf": round(b[4], 2),
                                                     "posture": posture(*pose(img, b[:4]), b[:4])} for b in boxes]})
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["--smoke"]:  # one quiet camera, written to the given path: a quick check of the pipeline
        DEV[:] = [e for e in DEV if e["camera"] == "G301"]
        BUSY[:] = []
        main(Path(sys.argv[2]))
    else:
        main()
