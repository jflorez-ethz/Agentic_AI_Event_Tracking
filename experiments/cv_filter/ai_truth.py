"""Ground truth of the general evaluation (ARCHITECTURE.md 15.5, Christian's rule of 3 December 2026).

Original annotations of the datasets first (third parties, independent of the system), cuts included. Where a piece
of information is missing, an AI annotates it, with two rules: the annotator is never Gemini (the evaluated model)
but Claude, looking at contact sheets of frames; the annotator never sees an answer or a decision of the system (the
system has never run on these videos). Annotations are written, frozen and committed before any evaluation.

    .venv/bin/python -I experiments/cv_filter/ai_truth.py sheets     # contact sheets for the AI annotator (data/eval/ai_sheets/)
    .venv/bin/python -I experiments/cv_filter/ai_truth.py build      # general_eval_truth.json from original + AI annotations
    .venv/bin/python -I experiments/cv_filter/ai_truth.py cut        # cuts per general_eval_cut_rule.json (data/eval/cuts/)
    .venv/bin/python -I experiments/cv_filter/ai_truth.py control    # 10 AI-annotated videos drawn for Christian's check

Nothing is sent to any model by this script; no video goes into git (data/ is ignored).
"""
import csv
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SEED = 20261208
SHEETS = ROOT / "data/eval/ai_sheets"
AI_FILE = HERE / "truth/ai_annotations.json"
TRUTH_FILE = HERE / "general_eval_truth.json"
UCF_TEST = ROOT / "data/ucf_crime/annotations/Temporal_Anomaly_Annotation.txt"
CHAD_SHEET = ROOT / "data/chad/labels/chad_label_sheet.csv"  # original CHAD segments (anomalous_segments_s)
FONT = "fontsize=20:fontcolor=yellow:box=1:boxcolor=black@0.7:x=4:y=4"


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    num, den = d["streams"][0]["r_frame_rate"].split("/")
    return {"width": d["streams"][0]["width"], "height": d["streams"][0]["height"],
            "fps": round(int(num) / int(den), 3), "duration_s": round(float(d["format"]["duration"]), 3)}


def contact(video: Path, out: Path, start: float, step: float, cols: int, rows: int, w: int, h: int,
            label: str = "", crop: str = "") -> None:
    """One sheet: cols x rows frames every `step` s from `start`, each stamped with its time in the video."""
    n = cols * rows
    text = f"{label} " if label else ""
    vf = (f"{crop + ',' if crop else ''}fps=1/{step},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:-1:-1,"
          f"drawtext=text='{text}%{{pts\\:hms\\:{start}}}':{FONT},tile={cols}x{rows}:padding=3")
    subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start}", "-i", str(video), "-t", f"{n * step}", "-vf", vf,
                    "-frames:v", "1", "-q:v", "3", "-y", str(out)], check=True)


def ucf_test() -> dict:
    """Official temporal annotation of the UCF-Crime test videos: frame numbers, up to two segments, -1 = none."""
    out = {}
    for line in UCF_TEST.read_text().split("\n"):
        f = line.split()
        if len(f) == 6:
            segs = [(int(f[k]), int(f[k + 1])) for k in (2, 4) if int(f[k]) >= 0]
            out[f[0]] = {"class": f[1], "segments_frames": segs}
    return out


def chad_segments() -> dict:
    """CHAD's original binary annotation: anomalous segments in seconds, per video."""
    out = {}
    for r in csv.DictReader(CHAD_SHEET.open()):
        if r["anomalous_segments_s"]:
            out[r["video"]] = [tuple(float(x) for x in s.split("-")) for s in r["anomalous_segments_s"].split(";")]
    return out


def _stack(parts: list, out: Path) -> None:
    from PIL import Image
    ims = [Image.open(p) for p in parts]
    page = Image.new("RGB", (max(i.width for i in ims), sum(i.height for i in ims) + 6 * (len(ims) - 1)))
    y = 0
    for im in ims:
        page.paste(im, (0, y))
        y += im.height + 6
    page.save(out, quality=85)


def draw_order(source: str) -> list:
    return json.loads((HERE / "general_eval_recall_draw.json").read_text())["order"][source]


def chad_crop(name: str, a: float, b: float, fps: float = 29.97, W: int = 1920, H: int = 1080) -> str:
    """ffmpeg crop around every person box CHAD annotates between a and b (its own skeleton annotation, loaded with the
    restricted unpickler), widened to 16:9 with a margin, at least 640 x 360; empty when no box is annotated."""
    sys.path.insert(0, str(HERE))
    from chad_safe import load
    boxes = []
    for f, persons in load(ROOT / "data/chad/meta/annotations" / f"{name}.pkl").items():
        if a * fps <= int(f) <= b * fps:
            for v in persons.values():
                x, y, w, h = (float(t) for t in list(v[0])[:4])
                boxes.append((x, y, x + w, y + h))
    if not boxes:
        return ""
    x0, y0 = min(t[0] for t in boxes), min(t[1] for t in boxes)
    x1, y1 = max(t[2] for t in boxes), max(t[3] for t in boxes)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w = max(min(640.0, W), (x1 - x0) * 1.3, (y1 - y0) * 1.3 * 16 / 9)
    w = min(w, float(W), H * 16 / 9)
    h = w * 9 / 16
    x = min(max(0.0, cx - w / 2), W - w)
    y = min(max(0.0, cy - h / 2), H - h)
    return f"crop={int(w)}:{int(h)}:{int(x)}:{int(y)}"


def sheets(which: str = "all", first: int = 0, last: int = 10 ** 6) -> None:
    """Contact sheets for the AI annotator, in the frozen draw order (ranks first..last-1).
    ucf: every 4 s, 6 x 5 frames of 320 x 240 (2 min per sheet). chad: one row of 6 frames per original anomalous
    segment (from 1 s before its start to its end), 4 segments per sheet. aboda: every 2 s (1 min per sheet)."""
    made = []
    if which in ("all", "ucf"):
        for src, cls in (("UCF-Crime Fighting", "Fighting"), ("UCF-Crime Assault", "Assault")):
            for name in draw_order(src)[first:last]:
                v = ROOT / "data/ucf_crime" / cls / name
                d, step, per = probe(v)["duration_s"], 4.0, 30
                for k in range(int(d // (step * per)) + 1):
                    o = SHEETS / "ucf" / f"{v.stem}_{k:02d}.jpg"
                    o.parent.mkdir(parents=True, exist_ok=True)
                    if not o.exists():
                        contact(v, o, k * step * per, step, 6, 5, 320, 240)
                    made.append(o)
    if which in ("all", "chad"):
        segs, rows = chad_segments(), []
        for name in draw_order("CHAD")[first:last]:
            v = ROOT / "data/chad/videos" / f"{name}.mp4"
            info = probe(v)
            for j, (a, b) in enumerate(segs[name]):
                o = SHEETS / "chad_rows" / f"{name}_s{j}.jpg"
                o.parent.mkdir(parents=True, exist_ok=True)
                if not o.exists():
                    a0 = max(0.0, a - 1.0)
                    contact(v, o, a0, max(0.2, (b - a0) / 6), 6, 1, 320, 180, f"{name} s{j}",
                            crop=chad_crop(name, a0, b, info["fps"], info["width"], info["height"]))
                rows.append(o)
        (SHEETS / "chad").mkdir(parents=True, exist_ok=True)
        for k in range(0, len(rows), 4):
            o = SHEETS / "chad" / f"page_{first + k // 4:03d}.jpg"
            _stack(rows[k:k + 4], o)
            made.append(o)
    if which in ("all", "aboda"):
        for v in sorted((ROOT / "data/aboda/repo").glob("*.avi"), key=lambda p: int(p.stem[5:])):
            d, step, per = probe(v)["duration_s"], 2.0, 30
            for k in range(int(d // (step * per)) + 1):
                o = SHEETS / "aboda" / f"{v.stem}_{k:02d}.jpg"
                o.parent.mkdir(parents=True, exist_ok=True)
                if not o.exists():
                    contact(v, o, k * step * per, step, 6, 5, 320, 240)
                made.append(o)
    for o in made:
        print(o.relative_to(ROOT))

# ---------- truth, draw, cuts, control ----------

ANNOTATOR = ("Claude Opus 5.5 (claude-opus-5-5), in the Claude Code session of 3 December 2026, looking at contact "
             "sheets of frames stamped with their time (UCF-Crime: every 4 s, then 12 s overviews or 0.5 s detail; "
             "CHAD: 6 frames per original segment, cropped around CHAD's own person boxes; ABODA: every 3 s, then 1-2 s). "
             "Never Gemini. The system has never run on these videos; no board, answer or decision of the system exists "
             "for them.")
LE2I_DIR = ROOT / "data/le2i"
SEG = {"Fighting": "UCF-Crime Fighting", "Assault": "UCF-Crime Assault"}
PRICE = {"expected": 0.002093, "guaranteed": 0.005}
CEILING = 12.0


def _ai() -> dict:
    return {(d["source"], d["video"]): d for d in json.loads(AI_FILE.read_text())}


def _chad_classes() -> dict:
    return {(r["video"], int(r["segment"])): r for r in csv.DictReader((HERE / "truth/chad_ai_classes.csv").open())}


def build_truth() -> dict:
    ai, ucf_off, videos = _ai(), ucf_test(), []
    # UCF-Crime Fighting and Assault: official temporal annotation for test videos, AI for the others
    for cls, src in SEG.items():
        for v in sorted((ROOT / "data/ucf_crime" / cls).glob("*.mp4")):
            a = ai.get((src, v.name))
            info = probe(v)
            row = {"source": src, "video": v.name, "file": str(v.relative_to(ROOT)), "duration_s": info["duration_s"]}
            if v.name in ucf_off:
                row["origin"] = "UCF-Crime official temporal annotation (test video)"
                row["incidents"] = [{"class": "fight", "start_s": round(f0 / info["fps"], 2),
                                     "end_s": round(f1 / info["fps"], 2), "origin": "official"}
                                    for f0, f1 in ucf_off[v.name]["segments_frames"]]
            elif a:
                row["origin"] = "AI annotation (training video: the dataset gives no time)"
                row["incidents"] = [{**{k: x[k] for k in ("class", "start_s", "end_s")}, "origin": "ai"}
                                    for x in a["incidents"]]
            else:
                row.update(origin="not annotated: beyond the draw's stopping point", incidents=None)
            if a:
                row["screen"] = {"fixed_camera": a["fixed_camera"], "single_shot": a["single_shot"], "by": "ai"}
                row["notes"] = a["notes"]
                row["usable"] = a["fixed_camera"] and a["single_shot"] and not a["notes"].startswith("indecidable")
            videos.append(row)
    # CHAD: original binary segments; the class of each segment by AI
    classes, cmap = _chad_classes(), {"bagarre": "fight", "personne_au_sol": "person_down", "autre": "other"}
    for name, segs in chad_segments().items():
        v = ROOT / "data/chad/videos" / f"{name}.mp4"
        inc = []
        for j, (a, b) in enumerate(segs):
            c = classes[(name, j)]
            inc.append({"class": cmap[c["classe"]], "start_s": a, "end_s": b, "segment": j,
                        "origin": "CHAD original segment; class by AI", "notes": c["notes"]})
        videos.append({"source": "CHAD", "video": name, "file": str(v.relative_to(ROOT)),
                       "duration_s": probe(v)["duration_s"], "origin": "CHAD original anomalous segments (binary); "
                       "class by AI", "incidents": inc, "usable": True})
    # Le2i: original fall frames, used as they are (the cuts were made from them)
    m = json.loads((HERE / "le2i_manifest.json").read_text())
    for r in m["rows"]:
        if not r.get("kept"):
            continue
        fps, (c0, c1) = r["video"]["fps"], r["cut_s"]
        f0, f1 = r["fall_frames"]
        videos.append({"source": "Le2i", "video": r["member"], "file": str((LE2I_DIR / r["kept"]).relative_to(ROOT)),
                       "duration_s": round(c1 - c0, 3), "draw_rank": r["draw_rank"],
                       "origin": "Le2i original annotation (fall start and end frames)", "usable": True,
                       "incidents": [{"class": "person_down", "start_s": round(f0 / fps - c0, 2),
                                      "end_s": round(f1 / fps - c0, 2), "origin": "original"}]})
    # ABODA: the repository ships no ground truth (README only): all by AI
    for v in sorted((ROOT / "data/aboda/repo").glob("*.avi"), key=lambda p: int(p.stem[5:])):
        a = ai[("ABODA", v.name)]
        d = probe(v)["duration_s"]
        inc = []
        for x in a["incidents"]:
            away = round(min(x["end_s"], d) - x["last_owner_s"], 1)
            inc.append({**{k: x[k] for k in ("class", "start_s", "last_owner_s", "end_s")}, "origin": "ai",
                        "unattended_s": away, "eligible": away >= 60,
                        "why": None if away >= 60 else f"left unattended {away} s in the video; the rule needs 60 s"})
        videos.append({"source": "ABODA", "video": v.name, "file": str(v.relative_to(ROOT)), "duration_s": d,
                       "origin": "AI annotation (ABODA ships no ground truth)", "incidents": inc, "usable": True,
                       "notes": a["notes"]})
    return {"videos": videos}


def normal_base() -> list:
    """False alerts and cost: continuous video with its original annotation, never cut."""
    import glob
    import re
    rows = []
    meva = json.loads((HERE / "fresh_meva_manifest.json").read_text())["files"]
    files = [ROOT / f["file"] for f in meva] + sorted(p for p in (ROOT / "data/meva/videos").glob("*.avi")
                                                    if ".G424." in p.name or ".G326." in p.name)
    for p in files:
        stem = p.name.replace(".r13.avi", "")
        ann = glob.glob(str(ROOT / f"data/meva/repo/annotation/**/{stem}.activities.yml"), recursive=True)
        acts = re.findall(r"act2: \{([a-z_]+)", Path(ann[0]).read_text()) if ann else []
        rows.append({"source": "MEVA", "camera": stem.split(".")[-1], "file": str(p.relative_to(ROOT)),
                     "duration_s": probe(p)["duration_s"], "annotation": str(Path(ann[0]).relative_to(ROOT)) if ann else None,
                     "activities": len(acts), "relevant": sorted({a for a in acts if a in (
                         "person_abandons_package", "person_puts_down_object", "person_picks_up_object",
                         "person_sits_down")})})
    off = ucf_test()
    for r in json.loads((HERE / "fresh_ucf_manifest.json").read_text())["normal_videos"]:
        name = r["member"].split("/")[-1]
        rows.append({"source": "UCF-Crime normal (test)", "file": r["file"], "duration_s": r["duration_s"],
                     "annotation": f"UCF-Crime official: {off[name]['class']}, no anomalous segment"})
    for v in sorted((ROOT / "data/chad/videos").glob("*_0.mp4")):
        rows.append({"source": "CHAD normal", "file": str(v.relative_to(ROOT)), "duration_s": probe(v)["duration_s"],
                     "annotation": "CHAD original: no anomalous frame"})
    return rows


def draw(truth: dict) -> dict:
    """The frozen draw of general_eval_recall_draw.json applied to this truth (how_to_take, mechanically).
    Fights: 20 per source (UCF Fighting, UCF Assault, CHAD); a source short of its share gives all it has and the
    shortfall goes to the others in the listed order, one at a time. People down: every CHAD person-down incident,
    then Le2i in its frozen order up to 60 (the filmed scene F1 no longer exists). Left objects: all of ABODA."""
    V = truth["videos"]
    by = lambda src: {v["video"]: v for v in V if v["source"] == src}

    def ok(v, cls):
        return v.get("usable", True) and v["incidents"] and any(i["class"] == cls for i in v["incidents"])

    chad_order = [n for n in draw_order("CHAD")]
    chad = by("CHAD")
    chad_fight = [n for n in chad_order if ok(chad[n], "fight")]
    n_chad_fight = sum(1 for n in chad_fight for i in chad[n]["incidents"] if i["class"] == "fight")
    share = {"UCF-Crime Fighting": 20, "UCF-Crime Assault": 20, "CHAD": min(20, n_chad_fight)}
    short, k = 60 - sum(share.values()), 0
    while short > 0:
        src = ("UCF-Crime Fighting", "UCF-Crime Assault")[k % 2]
        share[src] += 1
        short, k = short - 1, k + 1
    taken, log = [], []
    for src in ("UCF-Crime Fighting", "UCF-Crime Assault"):
        vids, n = by(src), 0
        for rank, name in enumerate(draw_order(src)):
            if n >= share[src]:
                break
            v = vids[name]
            if v["incidents"] is None:
                raise SystemExit(f"{src}: rank {rank} ({name}) is not annotated; annotate further before drawing")
            if not ok(v, "fight"):
                log.append({"source": src, "rank": rank, "video": name, "skipped": "no usable fight (excluded, "
                            "undecidable or no fight)"})
                continue
            n += sum(i["class"] == "fight" for i in v["incidents"])
            taken.append({"source": src, "rank": rank, "video": name, "quota_class": "fight"})
    for rank, name in enumerate(chad_order):
        cls = [c for c in ("fight", "person_down") if ok(chad[name], c)]
        if cls:
            taken.append({"source": "CHAD", "rank": rank, "video": name, "quota_class": "+".join(cls)})
    n_down = sum(1 for n in chad_order for i in chad[n]["incidents"] if i["class"] == "person_down")
    le2i = sorted((v for v in V if v["source"] == "Le2i"), key=lambda v: v["draw_rank"])
    for v in le2i[:60 - n_down]:
        taken.append({"source": "Le2i", "rank": v["draw_rank"], "video": v["video"], "quota_class": "person_down"})
    for v in (v for v in V if v["source"] == "ABODA"):
        taken.append({"source": "ABODA", "rank": None, "video": v["video"], "quota_class": "object_left"})
    return {"shares_fight": share, "chad_fight_incidents": n_chad_fight, "chad_person_down_incidents": n_down,
            "le2i_taken": 60 - n_down, "taken": taken, "skipped": log}


def cut_plan(v: dict, rule: dict) -> list:
    """Cut intervals of one taken video (general_eval_cut_rule.json), from its truth: every incident of a covered
    class, merged when they touch, clipped to the video, whole video if less than 10 s would be left out."""
    d, spans = v["duration_s"], []
    for i in v["incidents"]:
        c = rule["classes"].get(i["class"])
        if not c:
            continue
        a = i["start_s"] - c["before_s"]
        b = (i["last_owner_s"] + c["eligibility_s"] + c["deadline_s"] + c["margin_s"]
             if i["class"] == "object_left" else i["end_s"] + c["after_s"])
        spans.append([max(0.0, a), min(d, b)])
    spans.sort()
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    if merged and d - sum(b - a for a, b in merged) < 10:
        merged = [[0.0, d]]
    return [[round(a, 2), round(b, 2)] for a, b in merged]


def windows(seconds: float) -> int:
    return int(-(-round(seconds, 3) // 10))


def build() -> None:
    """general_eval_truth.json: truth per video and its origin, the draw, the cut plan, the normal base, and the
    call count and cost (upper bound: one call per 10 s window of every cut; measured V3 rates for MEVA)."""
    truth = build_truth()
    rule = json.loads((HERE / "general_eval_cut_rule.json").read_text())
    d = draw(truth)
    V = {(v["source"], v["video"]): v for v in truth["videos"]}
    rows = []
    for t in d["taken"]:
        v = V[(t["source"], t["video"])]
        plan = cut_plan(v, rule)
        rows.append({**t, "file": v["file"], "duration_s": v["duration_s"], "cuts_s": plan,
                     "cut_s_total": round(sum(b - a for a, b in plan), 2),
                     "windows": sum(windows(b - a) for a, b in plan)})
    normal = normal_base()
    old = json.loads((HERE / "general_eval_drawn.json").read_text())["normal"]["rows"]
    meva_calls = {r["source"]: r["calls"] for r in old}
    calls = {"recall": {}, "normal": {}}
    for r in rows:
        k = r["source"]
        c = calls["recall"].setdefault(k, {"videos": 0, "minutes": 0.0, "calls": 0})
        c["videos"] += 1
        c["minutes"] += r["cut_s_total"] / 60
        c["calls"] += r["windows"]
    for r in normal:
        k = r["source"] if r["source"] != "MEVA" else ("MEVA G424 (busy)" if r["camera"] == "G424" else
                                                       "MEVA G326 (quiet)" if r["camera"] == "G326" else
                                                       "MEVA, 4 never-used cameras")
        c = calls["normal"].setdefault(k, {"videos": 0, "minutes": 0.0, "calls": 0})
        c["videos"] += 1
        c["minutes"] += r["duration_s"] / 60
        if not k.startswith("MEVA"):
            c["calls"] += windows(r["duration_s"])
    calls["normal"]["MEVA, 4 never-used cameras"]["calls"] = meva_calls["MEVA, 4 never-used cameras"]
    calls["normal"]["MEVA G424 (busy)"]["calls"] = meva_calls["MEVA G424 (test, busy)"]
    calls["normal"]["MEVA G326 (quiet)"]["calls"] = meva_calls["MEVA G326 (test, quiet)"]
    total = 0
    for part in calls.values():
        for c in part.values():
            c["minutes"] = round(c["minutes"], 1)
            c["usd_expected"] = round(c["calls"] * PRICE["expected"], 2)
            c["usd_guaranteed"] = round(c["calls"] * PRICE["guaranteed"], 2)
            total += c["calls"]
    cost = {"calls": total, "usd_expected": round(total * PRICE["expected"], 2),
            "usd_guaranteed": round(total * PRICE["guaranteed"], 3), "ceiling_usd": CEILING,
            "fits": total * PRICE["guaranteed"] <= CEILING,
            "how": "recall: one call per 10 s window of every cut (upper bound: V3 and the rules send fewer); normal "
                   "base: one per window for UCF-Crime and CHAD, the measured V3 counts of general_eval_drawn.json "
                   "for MEVA; guaranteed = calls x 0.005 USD, expected = calls x 0.002093 USD. The exact count after "
                   "the freeze replaces it (ARCHITECTURE.md 15.8)."}
    out = {"written": "2026-12-03, after Christian's correction (no manual labelling, no filmed scenes): original "
                      "annotations first, AI where information is missing; frozen before any evaluation",
           "annotator": ANNOTATOR, "rules": ["the annotator is never Gemini (the evaluated model)",
                                             "the annotator never sees an answer or a decision of the system; the "
                                             "system has never run on these videos",
                                             "annotations written, frozen and committed before any evaluation"],
           "ai_annotations_file": str(AI_FILE.relative_to(ROOT)), "ai_annotations_sha256": sha(AI_FILE),
           "chad_classes_file": "experiments/cv_filter/truth/chad_ai_classes.csv",
           "chad_classes_sha256": sha(HERE / "truth/chad_ai_classes.csv"),
           "draw": {k: v for k, v in d.items() if k != "taken"}, "recall_set": rows, "normal_base": normal,
           "calls": calls, "cost": cost, "videos": truth["videos"]}
    TRUTH_FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"draw": out["draw"]["shares_fight"], "calls": calls, "cost": cost}, indent=1))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cut() -> None:
    """Cuts of the recall set, from general_eval_truth.json. A plan that covers the whole video keeps the file as it
    is (no copy); a partial cut is re-encoded with ffmpeg (exact at any frame), as le2i_prepare.py does. Written
    to data/eval/cuts/<source>/; manifest general_eval_cuts.json (paths, intervals, SHA-256), no video in git."""
    t = json.loads(TRUTH_FILE.read_text())
    out, rows = ROOT / "data/eval/cuts", []
    for r in t["recall_set"]:
        src_file = ROOT / r["file"]
        for k, (a, b) in enumerate(r["cuts_s"]):
            whole = a <= 0.01 and b >= r["duration_s"] - 0.01
            if whole:
                dest = src_file
            else:
                dest = out / r["source"].replace(" ", "_") / f"{Path(r['video']).stem.replace(' ', '_')}__{a:.2f}-{b:.2f}.mp4"
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{a}", "-i", str(src_file),
                                    "-t", f"{b - a}", "-an", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                                    str(dest)], check=True)
            rows.append({"source": r["source"], "video": r["video"], "cut": k, "from_s": a, "to_s": b,
                         "whole_video": whole, "file": str(dest.relative_to(ROOT)), "sha256": sha(dest),
                         "duration_s": probe(dest)["duration_s"]})
            print(rows[-1]["file"], a, b, flush=True)
    (HERE / "general_eval_cuts.json").write_text(json.dumps(
        {"written": "2026-12-03, from general_eval_truth.json and general_eval_cut_rule.json; times in each cut "
                    "are relative to the cut (subtract from_s from the truth)", "cuts": rows},
        indent=1, ensure_ascii=False) + "\n")
    print(len(rows), "cuts;", sum(not r["whole_video"] for r in rows), "re-encoded")


def control() -> None:
    """Christian's check of the AI annotation: 10 AI-annotated videos drawn with a fixed seed, stratified (4 UCF-Crime
    training videos, 4 CHAD videos with a segment classed by AI, 2 ABODA), among the videos used by the evaluation
    and those the AI excluded. If more than 2 of 10 are wrong, say so before the evaluation."""
    t = json.loads(TRUTH_FILE.read_text())
    taken = {(r["source"], r["video"]) for r in t["recall_set"]}
    skipped = {(s["source"], s["video"]) for s in t["draw"]["skipped"]}
    pools = {"ucf": [], "chad": [], "aboda": []}
    for v in t["videos"]:
        key = (v["source"], v["video"])
        if v["source"].startswith("UCF") and "AI" in v["origin"] and (key in taken or key in skipped):
            pools["ucf"].append(v)
        elif v["source"] == "CHAD":
            pools["chad"].append(v)
        elif v["source"] == "ABODA":
            pools["aboda"].append(v)
    rng = random.Random(f"{SEED}|controle-ia")  # seed string kept as frozen: it fixes the draw
    pick = rng.sample(sorted(pools["ucf"], key=lambda v: v["video"]), 4) + \
        rng.sample(sorted(pools["chad"], key=lambda v: v["video"]), 4) + \
        rng.sample(sorted(pools["aboda"], key=lambda v: v["video"]), 2)
    lines = []
    for n, v in enumerate(pick, 1):
        if v["source"].startswith("UCF") and (v["source"], v["video"]) in skipped:
            prop = "excluded: " + v.get("notes", "")
        elif v["incidents"]:
            parts = []
            for i in v["incidents"]:
                cls = {"fight": "fight", "person_down": "person down", "object_left": "abandoned object",
                       "other": "other (neither fight nor person down)"}[i["class"]]
                extra = f", owner last seen at {i['last_owner_s']} s" if "last_owner_s" in i else ""
                parts.append(f"{cls} from {i['start_s']} to {i['end_s']} s{extra}")
            prop = "; ".join(parts)
        else:
            prop = "nothing"
        lines.append({"n": n, "source": v["source"], "video": v["video"], "path": v["file"],
                      "ai_proposal": prop, "ai_notes": v.get("notes", ""), "agree": "", "disagree": "",
                      "comment": ""})
    f = HERE / "truth/controle_ia.csv"
    with f.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(lines[0]))
        w.writeheader()
        w.writerows(lines)
    print(f, sha(f))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "sheets":
        sheets(sys.argv[2] if len(sys.argv) > 2 else "all", *(int(x) for x in sys.argv[3:5]))
    else:
        {"build": build, "cut": cut, "control": control}[cmd]()
