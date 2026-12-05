"""Select MEVA footage for the trigger measurement by the rule in meva_selection.json. Annotations only, no video.

    python3 -I experiments/cv_filter/meva_select.py <meva_dir>     # <meva_dir> holds repo/ (meva-data-repo) and bucket_index.json

<meta_dir>/repo is a sparse clone of https://gitlab.kitware.com/meva/meva-data-repo (annotation/DIVA-phase-2/MEVA/kitware,
metadata); bucket_index.json lists s3://mevadata-public-01/drops-123-r13/ (key, bytes), from the public HTTPS listing.
Prints the shortlist and writes it into meva_selection.json ("shortlist"). The rule fields are never changed by this script.
"""
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULE_FILE = HERE / "meva_selection.json"  # default; another spec file can be given as the 2nd argument


def sec(t):
    return int(t[:2]) * 3600 + int(t[3:5]) * 60 + int(t[6:8])


def clips(base):
    ann = base / "repo/annotation/DIVA-phase-2/MEVA/kitware"
    videos = {}
    for key, size in json.load(open(base / "bucket_index.json")):
        m = re.search(r"(\d{4}-\d\d-\d\d\.\d\d-\d\d-\d\d\.\d\d-\d\d-\d\d\.[a-z]+\.G\d+)\.r13\.avi$", key)
        if m:
            videos[m.group(1)] = (key, size)
    table = [line.split() for line in open(base / "repo/metadata/meva-clip-camera-and-time-table.txt") if len(line.split()) > 3]
    ir = {f[0].split(".")[-1] for f in table if f[3] == "IR"}
    camera_set = {f[0]: f[3] for f in table}  # clip -> camera set (cameras sharing a field of view)
    # Many clips are missing from the table: use the camera's most frequent set over its other clips.
    per_camera = defaultdict(Counter)
    for f in table:
        per_camera[f[0].split(".")[-1]][f[3]] += 1
    set_of_camera = {cam: c.most_common(1)[0][0] for cam, c in per_camera.items()}
    out = []
    for f in sorted(ann.rglob("*.activities.yml")):
        clip = f.name.removesuffix(".activities.yml")
        acts = []
        for line in f.read_text().splitlines():
            m = re.search(r"act2'?\s*:\s*\{\s*'?([a-z_0-9]+)", line)
            spans = re.findall(r"tsr0'?\s*:\s*\[\s*(\d+)\s*,\s*(\d+)\s*\]", line)
            if m and spans and not m.group(1).startswith("empty"):
                a, b = map(int, spans[-1])
                acts.append((m.group(1), a, b))
        date, t0, t1, site, cam = clip.split(".")
        dur = sec(t1) - sec(t0)
        cov, cur = 0, None
        for a, b in sorted((a, b) for _, a, b in acts):
            if cur is None or a > cur[1]:
                cov += (cur[1] - cur[0]) if cur else 0
                cur = [a, b]
            else:
                cur[1] = max(cur[1], b)
        cov += (cur[1] - cur[0]) if cur else 0
        key, size = videos.get(clip, (None, None))
        out.append({"clip": clip, "date": date, "start": t0, "end": t1, "site": site, "camera": cam, "dur_s": dur,
                    "coverage": cov / 30 / max(dur, 1), "acts": Counter(x[0] for x in acts), "key": key,
                    "bytes": size, "ir": cam in ir,
                    "camera_set": camera_set.get(clip) or set_of_camera.get(cam) or f"unknown-{cam}"})
    return out


def runs(rows, gap_s):
    by = defaultdict(list)
    for r in rows:
        by[(r["camera"], r["date"])].append(r)
    out = []
    for rs in by.values():
        rs.sort(key=lambda r: sec(r["start"]))
        cur = [rs[0]]
        for r in rs[1:]:
            if abs(sec(r["start"]) - sec(cur[-1]["end"])) <= gap_s:
                cur.append(r)
            else:
                out.append(cur)
                cur = [r]
        out.append(cur)
    return out


def main(argv=None):
    args = argv or sys.argv[1:]
    base = Path(args[0])
    spec_file = Path(args[1]) if len(args) > 1 else RULE_FILE
    spec = json.loads(spec_file.read_text())
    rule = spec["rule"]
    n_clips = rule["clips_per_camera"]
    candidates = []
    for run in runs(clips(base), rule["contiguity_gap_s"]):
        if len(run) < n_clips or run[0]["ir"] or any(r["key"] is None for r in run):
            continue
        if run[0]["camera"] in rule.get("exclude_cameras", []) or run[0]["camera_set"] in rule.get("exclude_camera_sets", []):
            continue
        take = run[:n_clips]  # the first clips of the run, never chosen by content
        dur = sum(r["dur_s"] for r in take)
        cov = sum(r["coverage"] * r["dur_s"] for r in take) / dur
        acts = sum((r["acts"] for r in take), Counter())
        stratum = ("quiet" if cov < rule["quiet_max_coverage"] else
                   "busy" if cov >= rule["busy_min_coverage"] else None)
        if stratum:
            candidates.append({"stratum": stratum, "camera": take[0]["camera"], "camera_set": take[0]["camera_set"],
                               "site": take[0]["site"],
                               "date": take[0]["date"], "start": take[0]["start"], "end": take[-1]["end"],
                               "minutes": round(dur / 60, 1), "annotated_coverage": round(cov, 3),
                               "object_events": acts["person_puts_down_object"] + acts["person_picks_up_object"],
                               "puts_down": acts["person_puts_down_object"], "picks_up": acts["person_picks_up_object"],
                               "top_activities": acts.most_common(3), "annotated_activities": sum(acts.values()),
                               "bytes": sum(r["bytes"] for r in take), "clips": [r["clip"] for r in take],
                               "keys": [r["key"] for r in take]})
    rng = random.Random(rule["seed"])
    chosen = []
    for stratum in ("quiet", "busy"):
        pool = sorted((c for c in candidates if c["stratum"] == stratum), key=lambda c: (c["date"], c["camera"], c["start"]))
        rng.shuffle(pool)
        for c in pool:
            if len([x for x in chosen if x["stratum"] == stratum]) == rule["cameras_per_stratum"]:
                break
            if c["camera"] not in {x["camera"] for x in chosen} and (
                    not rule.get("distinct_camera_sets") or c["camera_set"] not in {x["camera_set"] for x in chosen}):
                chosen.append(c)
    # Object-event constraint: replace the last-drawn busy camera(s) by the next draws that have object events.
    need = rule["min_runs_with_object_events"] - sum(c["object_events"] > 0 for c in chosen)
    if need > 0:
        busy = [c for c in chosen if c["stratum"] == "busy"]
        pool = [c for c in sorted((c for c in candidates if c["stratum"] == "busy"),
                                  key=lambda c: (c["date"], c["camera"], c["start"]))]
        random.Random(rule["seed"] + 1).shuffle(pool)
        extra = [c for c in pool if c["object_events"] > 0 and c["camera"] not in {x["camera"] for x in chosen}
                 and (not rule.get("distinct_camera_sets") or c["camera_set"] not in {x["camera_set"] for x in chosen})][:need]
        for old, new in zip([c for c in reversed(busy) if c["object_events"] == 0], extra):
            chosen[chosen.index(old)] = {**new, "replaced": old["camera"]}
    spec["shortlist"] = chosen
    spec["shortlist_total_gb"] = round(sum(c["bytes"] for c in chosen) / 1e9, 2)
    spec["shortlist_total_minutes"] = sum(c["minutes"] for c in chosen)
    spec["candidates_per_stratum"] = Counter(c["stratum"] for c in candidates)
    spec_file.write_text(json.dumps(spec, indent=1) + "\n")
    for c in chosen:
        print(c["stratum"], c["camera"], c["site"], c["date"], c["start"], c["end"], c["minutes"], "min",
              round(c["bytes"] / 1e9, 2), "GB", "cov", c["annotated_coverage"], "obj", c["puts_down"], c["picks_up"],
              c["top_activities"], c.get("replaced", ""))
    print("total", spec["shortlist_total_minutes"], "min", spec["shortlist_total_gb"], "GB;", dict(spec["candidates_per_stratum"]))


if __name__ == "__main__":
    main()
