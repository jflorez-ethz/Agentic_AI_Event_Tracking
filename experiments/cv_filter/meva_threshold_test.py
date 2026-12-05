"""Run the frozen scale-aware threshold once on the MEVA test cameras and on all 16 CAVIAR KPI runs. No model call.

    .venv/bin/python experiments/cv_filter/meva_threshold_test.py     # -> meva_threshold_test.json

Rules: meva_threshold_rules.json + meva_threshold_correction_1.json; choice: meva_threshold_frozen.json.
Full decode path (activity_filter.SampleScorer from the source video, not the tuning cache). For comparison, the
C2 frozen trigger (T2) is run on the same test cameras.
"""
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import meva_run  # noqa: E402
import replay  # noqa: E402

from security_augmented.activity_filter import FilterParams, sample_video, windows  # noqa: E402
from security_augmented.video import ingest  # noqa: E402

RULES = json.loads((HERE / "meva_threshold_rules.json").read_text())
CORR = json.loads((HERE / "meva_threshold_correction_1.json").read_text())
FROZEN = json.loads((HERE / "meva_threshold_frozen.json").read_text())
C2 = replace(FilterParams(), **json.loads((HERE / "frozen_params.json").read_text())["params"])
NEW = replace(C2, **FROZEN["params"])
OBJECT, ENTRY = set(RULES["events"]["object_events"]), set(RULES["events"]["entries_exits"])
CONTAMINATED = {"G339"}


def meva_cameras(params):
    rows = []
    for entry in RULES["shortlist"]:
        samples, events, duration, info, compute = meva_run.camera(entry, params)
        ws, s = meva_run.score(samples, events, duration, params)
        hours = duration / meva_run.US / 3600
        lost = s.pop("lost_events")
        rows.append({"camera": entry["camera"], "stratum": entry["stratum"],
                     "counted": entry["camera"] not in CONTAMINATED, **s,
                     "obj_lost": sum(e["type"] in OBJECT for e in lost), "obj": sum(e["type"] in OBJECT for e in events),
                     "ent_lost": sum(e["type"] in ENTRY for e in lost), "ent": sum(e["type"] in ENTRY for e in events),
                     "compute": {**compute, "wall_s_per_camera_hour": round(compute["wall_s"] / hours, 1),
                                 "cpu_s_per_camera_hour": round((compute["cpu_s_python"] + compute["cpu_s_ffmpeg"]) / hours, 1)}})
        print(params.scale_width, params.grid, entry["camera"], entry["stratum"], f'{s["sent"]}/{s["windows"]}',
              "obj", rows[-1]["obj_lost"], "/", rows[-1]["obj"], "ent", rows[-1]["ent_lost"], "/", rows[-1]["ent"],
              "all", s["lost"], "/", s["events"], flush=True)
    return rows


def caviar(params):
    out = {}
    for split in ("dev", "test"):
        per_video = []
        for v in replay.load(split):
            an = v["result"]["analysis"]
            video = ingest(Path(an["video"]["source_path"]))
            samples, compute = sample_video(video, params)
            ws = [asdict(w) for w in windows(samples, video.duration_us, params)]
            fl = replay.first_look(an)
            labels = replay.scene_labels(v["xml"], an["video"], [{"start_us": r["start_us"], "end_us": r["end_us"]} for r in fl])
            win_rows, incidents = replay.evaluate(v, fl, ws, labels)
            per_video.append({"name": v["name"], "windows": win_rows, "incidents": incidents, "compute": compute})
        out[split] = {"summary": replay.summarise(per_video), "per_video": per_video}
        s = out[split]["summary"]
        print("CAVIAR", split, "removed", s["removed"], "/", s["windows"], "lost", s["lost_entirely"],
              "first-look lost", s["first_look_lost"], "delayed", s["delayed"], flush=True)
    return out


def main():
    new = meva_cameras(NEW)
    old = meva_cameras(C2)
    cav = caviar(NEW)
    counted = [r for r in new if r["counted"]]
    agg = lambda rows, k, st=None: sum(r[k] for r in rows if st is None or r["stratum"] == st)  # noqa: E731
    s1 = agg(counted, "obj_lost") / max(1, agg(counted, "obj"))
    s2 = agg(counted, "ent_lost") / max(1, agg(counted, "ent"))
    s3 = agg(counted, "sent", "quiet") / agg(counted, "windows", "quiet")
    s4 = all(not cav[k]["summary"]["lost_entirely"] and not cav[k]["summary"]["first_look_lost"] for k in cav)
    verdict = {"S1_objects": {"lost": agg(counted, "obj_lost"), "of": agg(counted, "obj"), "share": s1, "met": s1 <= 0.02},
               "S2_entries_exits": {"lost": agg(counted, "ent_lost"), "of": agg(counted, "ent"), "share": s2, "met": s2 <= 0.05},
               "S3_quiet_sent": {"share": s3, "met": s3 <= 0.15},
               "S4_caviar": {"met": s4}}
    verdict["kept"] = all(v["met"] for v in verdict.values())
    out = {"frozen": FROZEN, "params": asdict(NEW), "verdict": verdict, "meva_new": new, "meva_c2": old,
           "caviar": {k: {"summary": v["summary"], "per_video": [{"name": p["name"], "incidents": p["incidents"],
                                                                 "sent": sum(w["send"] for w in p["windows"]),
                                                                 "windows": len(p["windows"]), "compute": p["compute"]}
                                                                for p in v["per_video"]]} for k, v in cav.items()},
           "eye_usd_per_window": meva_run.EYE_USD_PER_WINDOW}
    (HERE / "meva_threshold_test.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps(verdict, indent=1))


if __name__ == "__main__":
    main()
