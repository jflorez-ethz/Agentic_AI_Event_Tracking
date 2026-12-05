"""Fresh sources of the general evaluation (ARCHITECTURE.md 15.4, 15.4 bis): download, verify, and prepare blind
labelling sheets. Local only; nothing is sent to any model; no video goes into git (data/ is ignored).

    .venv/bin/python -I experiments/cv_filter/fresh_data.py aboda     # git clone, sizes and SHA-256 checked
    .venv/bin/python -I experiments/cv_filter/fresh_data.py meva      # 16 files of the 4 never-used cameras
    .venv/bin/python -I experiments/cv_filter/fresh_data.py ucf       # Fighting, Assault, 12 min of test normals
    .venv/bin/python -I experiments/cv_filter/fresh_data.py sheets    # blind labelling sheets (data/eval/labels/)

Every download checks free space before and after and refuses to leave less than MIN_FREE_GB free. Each source
writes a manifest (experiments/cv_filter/fresh_<source>_manifest.json): files, sizes, checks, SHA-256, durations.
Incident videos are kept whole: the cuts of general_eval_cut_rule.json need the blind times (t0, end), so they are
made after Julian's labelling, never from an annotation shipped with a dataset.
"""
import hashlib
import os
import json
import random
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MIN_FREE_GB = 8.0
SEED = 20261208
UCF_URL = "https://www.crcv.ucf.edu/data1/chenchen/UCF_Crimes.zip"
UCF_SIZE = 102957372377
MEVA_URL = "https://mevadata-public-01.s3.amazonaws.com/"


def free_gb() -> float:
    return shutil.disk_usage(ROOT).free / 1e9


def need(gb: float, what: str) -> float:
    before = free_gb()
    if before - gb < MIN_FREE_GB:
        raise SystemExit(f"{what}: {before:.2f} GB free, {gb:.2f} GB needed: would leave less than {MIN_FREE_GB} GB")
    print(f"{what}: {before:.2f} GB free before, {gb:.2f} GB to download", flush=True)
    return before


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def duration(path: Path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    try:
        return round(float(out), 3)
    except ValueError:
        return None


def write_manifest(name: str, data: dict) -> None:
    (HERE / f"fresh_{name}_manifest.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


# ---------- ABODA ----------

def aboda():
    sources = json.loads((HERE / "general_eval_sources.json").read_text())["sources"]
    row = next(r for r in sources if r["source"] == "ABODA")
    expected = {"video1.avi": 4441866, "video2.avi": 5806594, "video3.avi": 4407330, "video4.avi": 1926114,
                "video5.avi": 31300184, "video6.avi": 50584338, "video7.avi": 45797296, "video8.avi": 45804430,
                "video9.avi": 23373676, "video10.avi": 21338396, "video11.avi": 35550264}
    assert set(expected) == set(row["files"])
    before = need(sum(expected.values()) / 1e9 * 1.2, "ABODA")
    dest = ROOT / "data/aboda/repo"
    if not dest.exists():
        subprocess.run(["git", "clone", "--depth", "1", "--quiet", "https://github.com/kevinlin311tw/ABODA", str(dest)],
                       check=True)
    fsck = subprocess.run(["git", "-C", str(dest), "fsck", "--full"], capture_output=True, text=True)
    commit = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    files = []
    for n, size in sorted(expected.items(), key=lambda kv: int(kv[0][5:-4])):
        p = dest / n
        files.append({"file": f"data/aboda/repo/{n}", "bytes": p.stat().st_size, "expected_bytes": size,
                      "size_ok": p.stat().st_size == size, "sha256": sha256(p), "duration_s": duration(p)})
    ok = fsck.returncode == 0 and all(f["size_ok"] for f in files)
    write_manifest("aboda", {"source": "https://github.com/kevinlin311tw/ABODA", "commit": commit,
                             "git_fsck_ok": fsck.returncode == 0, "all_sizes_match_github_api": ok, "files": files,
                             "free_gb_before": round(before, 2), "free_gb_after": round(free_gb(), 2)})
    print("ABODA", "ok" if ok else "PROBLEM", len(files), "videos;", f"{free_gb():.2f} GB free after")


# ---------- MEVA ----------

def meva():
    sel = json.loads((HERE / "meva_general_selection.json").read_text())["shortlist"]
    index = dict(json.load(open(ROOT / "data/meva/bucket_index.json")))
    keys = [k for c in sel for k in c["keys"]]
    total = sum(index[k] for k in keys)
    before = need(total / 1e9, "MEVA, 4 never-used cameras")
    out_dir = ROOT / "data/meva/videos"
    files = []
    for k in keys:
        p = out_dir / Path(k).name
        if not p.exists() or p.stat().st_size != index[k]:
            tmp = p.with_suffix(".part")
            subprocess.run(["curl", "-s", "-f", "-L", "-m", "1800", "-o", str(tmp), MEVA_URL + k], check=True)
            tmp.replace(p)
        head = subprocess.run(["curl", "-sI", "-m", "60", MEVA_URL + k], capture_output=True, text=True).stdout
        etag = next((l.split(":", 1)[1].strip().strip('"') for l in head.splitlines() if l.lower().startswith("etag")), "")
        md5 = hashlib.md5(p.read_bytes()).hexdigest() if "-" not in etag else None
        files.append({"key": k, "file": f"data/meva/videos/{p.name}", "bytes": p.stat().st_size,
                      "expected_bytes": index[k], "size_ok": p.stat().st_size == index[k], "etag": etag,
                      "md5_matches_etag": (md5 == etag) if md5 else "multipart etag: size check only",
                      "sha256": sha256(p), "duration_s": duration(p)})
        print(" ", p.name, files[-1]["size_ok"], files[-1]["md5_matches_etag"], flush=True)
    ok = all(f["size_ok"] and f["md5_matches_etag"] is not False for f in files)
    write_manifest("meva", {"source": MEVA_URL, "selection": "meva_general_selection.json", "all_checks_ok": ok,
                            "files": files, "free_gb_before": round(before, 2), "free_gb_after": round(free_gb(), 2)})
    print("MEVA", "ok" if ok else "PROBLEM", len(files), "files;", f"{free_gb():.2f} GB free after")


# ---------- UCF-Crime ----------

def _get(a, b) -> bytes:
    return subprocess.run(["curl", "-s", "-f", "-m", "600", "-A", "Mozilla/5.0", "-r", f"{a}-{b}", UCF_URL],
                          capture_output=True, check=True).stdout


def ucf_index():
    """The archive's central directory (name, method, sizes, CRC-32, offset), read with byte-range requests."""
    tail = _get(UCF_SIZE - 65536, UCF_SIZE - 1)
    j = tail.rfind(b"PK\x06\x07")
    _, _, z64_off, _ = struct.unpack("<IIQI", tail[j:j + 20])
    z = _get(z64_off, z64_off + 55)
    cd_size, cd_off = struct.unpack("<QQ", z[40:56])
    cd = _get(cd_off, cd_off + cd_size - 1)
    out, p = {}, 0
    while p < len(cd) and cd[p:p + 4] == b"PK\x01\x02":
        (_, _, _, _, method, _, _, crc, csize, usize, fnl, exl, cml, _, _, _, lho) = struct.unpack(
            "<IHHHHHHIIIHHHHHII", cd[p:p + 46])
        name = cd[p + 46:p + 46 + fnl].decode("utf-8", "replace")
        extra, q = cd[p + 46 + fnl:p + 46 + fnl + exl], 0
        while q + 4 <= len(extra):
            hid, hlen = struct.unpack("<HH", extra[q:q + 4])
            if hid == 1:
                k = q + 4
                if usize == 0xFFFFFFFF:
                    usize = struct.unpack("<Q", extra[k:k + 8])[0]; k += 8
                if csize == 0xFFFFFFFF:
                    csize = struct.unpack("<Q", extra[k:k + 8])[0]; k += 8
                if lho == 0xFFFFFFFF:
                    lho = struct.unpack("<Q", extra[k:k + 8])[0]
            q += 4 + hlen
        out[name] = {"method": method, "crc": crc, "csize": csize, "usize": usize, "offset": lho}
        p += 46 + fnl + exl + cml
    return out


def ucf_extract(name: str, e: dict, dest: Path) -> dict:
    """One member, by byte ranges, inflated straight to dest; CRC-32 and size checked against the directory."""
    h = _get(e["offset"], e["offset"] + 29)
    fnl, exl = struct.unpack("<HH", h[26:30])
    start = e["offset"] + 30 + fnl + exl
    dec = zlib.decompressobj(-15) if e["method"] == 8 else None
    crc, size, pos, step = 0, 0, 0, 16 << 20
    tmp = dest.with_suffix(".part")
    with tmp.open("wb") as f:
        while pos < e["csize"]:
            chunk = _get(start + pos, start + min(e["csize"], pos + step) - 1)
            pos += len(chunk)
            data = dec.decompress(chunk) if dec else chunk
            crc, size = zlib.crc32(data, crc), size + len(data)
            f.write(data)
        if dec:
            data = dec.flush()
            crc, size = zlib.crc32(data, crc), size + len(data)
            f.write(data)
    ok = (crc & 0xFFFFFFFF) == e["crc"] and size == e["usize"]
    if not ok:
        tmp.unlink()
        raise SystemExit(f"{name}: CRC or size mismatch")
    tmp.replace(dest)
    return {"member": name, "file": str(dest.relative_to(ROOT)), "bytes": size, "crc32_ok": True,
            "sha256": sha256(dest), "duration_s": duration(dest)}


def ucf():
    idx = ucf_index()
    draw = json.loads((HERE / "general_eval_normal_draw.json").read_text())
    fight = [n for n in idx if n.startswith(("UCF_Crimes/Videos/Fighting/", "UCF_Crimes/Videos/Assault/"))
             and n.endswith(".mp4")]
    total = sum(idx[n]["usize"] for n in fight) / 1e9 + 0.5
    before = need(total, "UCF-Crime, Fighting and Assault, and 12 min of test normals")
    files = []
    for n in sorted(fight):
        cls = n.split("/")[2]
        d = ROOT / "data/ucf_crime" / cls / n.split("/")[-1]
        d.parent.mkdir(parents=True, exist_ok=True)
        files.append({"class": cls, **ucf_extract(n, idx[n], d)})
        print(" ", d.name, files[-1]["duration_s"], flush=True)
    normal, minutes = [], 0.0
    for n in draw["ucf_normal_order"]:  # drawn order; stop once 12 min are reached (the last video is kept whole)
        if minutes >= draw["ucf_normal_minutes"]:
            break
        d = ROOT / "data/ucf_crime/Normal" / n.split("/")[-1]
        d.parent.mkdir(parents=True, exist_ok=True)
        r = {"class": "Testing_Normal_Videos_Anomaly", **ucf_extract(n, idx[n], d)}
        normal.append(r)
        minutes += (r["duration_s"] or 0) / 60
        print(" ", d.name, r["duration_s"], flush=True)
    write_manifest("ucf", {"source": UCF_URL, "archive_bytes": UCF_SIZE, "extraction": "member by member, byte ranges, CRC-32 and size checked against the central directory",
                           "incident_videos": files, "normal_videos": normal, "normal_minutes": round(minutes, 2),
                           "free_gb_before": round(before, 2), "free_gb_after": round(free_gb(), 2)})
    print("UCF", len(files), "incident videos,", len(normal), f"normal videos ({minutes:.1f} min);", f"{free_gb():.2f} GB free after")


NORMAL_MAX_S = 12 * 60  # Christian, 3 Dec: skip any normal video longer than 12 min, in the frozen order


def ucf_normals():
    """Normal base, Christian's decision of 3 December: walk the frozen order of general_eval_normal_draw.json, skip
    every video longer than 12 minutes, keep the others until about 12 minutes in all (several places rather than one
    long video). Each video is extracted on its own, CRC-checked, measured, then kept or dropped; Normal_Videos_935
    (60 min, drawn first under the old rule) is deleted with its hard link in data/eval/videos/."""
    idx = ucf_index()
    draw = json.loads((HERE / "general_eval_normal_draw.json").read_text())
    ndir, stage = ROOT / "data/ucf_crime/Normal", ROOT / "data/ucf_crime/.staging"
    ndir.mkdir(parents=True, exist_ok=True)
    stage.mkdir(parents=True, exist_ok=True)
    before = need(0.5, "UCF-Crime test normals, about 12 min")
    removed = []
    old = ndir / "Normal_Videos_935_x264.mp4"
    if old.exists():
        for link in (ROOT / "data/eval/videos").rglob("*"):
            if link.is_file() and link != old and link.samefile(old):
                link.unlink()
                removed.append(str(link.relative_to(ROOT)))
        old.unlink()
        removed.append(str(old.relative_to(ROOT)))
    kept, skipped, total = [], [], 0.0
    for n in draw["ucf_normal_order"]:
        if total >= NORMAL_MAX_S:
            break
        tmp = stage / n.split("/")[-1]
        r = {"class": "Testing_Normal_Videos_Anomaly", **ucf_extract(n, idx[n], tmp)}
        if (r["duration_s"] or 0) > NORMAL_MAX_S:
            tmp.unlink()
            skipped.append({"member": n, "duration_s": r["duration_s"], "bytes": r["bytes"], "why": "longer than 12 min"})
            print("  skipped", tmp.name, r["duration_s"], flush=True)
            continue
        dest = ndir / tmp.name
        tmp.replace(dest)
        r["file"] = str(dest.relative_to(ROOT))
        kept.append(r)
        total += r["duration_s"]
        print("  kept", dest.name, r["duration_s"], f"total {total / 60:.1f} min", flush=True)
    stage.rmdir()
    m = json.loads((HERE / "fresh_ucf_manifest.json").read_text())
    m["normal_rule"] = ("Christian, 2026-12-03: frozen order of general_eval_normal_draw.json; videos longer than "
                        "12 min skipped; the others kept until the total reaches 12 min (the last one kept whole)")
    m["normal_removed"] = {"files": removed, "why": "Normal_Videos_935 lasts 60 min; dropped by Christian's decision"}
    m["normal_videos"], m["normal_skipped"], m["normal_minutes"] = kept, skipped, round(total / 60, 2)
    m["normal_free_gb_before"], m["normal_free_gb_after"] = round(before, 2), round(free_gb(), 2)
    (HERE / "fresh_ucf_manifest.json").write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n")
    print(f"UCF normals: {len(kept)} kept ({total / 60:.1f} min), {len(skipped)} skipped; {free_gb():.2f} GB free after")


# ---------- blind labelling sheets (abandoned on 3 December: no manual labelling) ----------

COLUMNS = ["id", "chemin", "duree_s", "classe", "debut_s", "fin_s", "t_dernier_proprietaire_s", "notes", "lecteur"]


def sheets():
    """One sheet per source, rows in a seeded random order, opaque ids; the videos are reached through opaque
    hard links in data/eval/videos/<source>/, so neither a path nor a name shows a dataset class or label. The key
    (id -> original file) is kept in data/eval/hidden/, which the labellers do not open. A second sheet per source
    holds a seeded 20 % of the videos for the second reader (Roy)."""
    import csv
    base = ROOT / "data/eval"
    groups = {
        "chad": sorted((ROOT / "data/chad/videos").glob("*.mp4")),
        "ucf": sorted((ROOT / "data/ucf_crime").glob("*/*.mp4")),
        "aboda": sorted((ROOT / "data/aboda/repo").glob("*.avi")),
        "meva": [ROOT / f["file"] for f in json.loads((HERE / "fresh_meva_manifest.json").read_text())["files"]]
                + sorted(p for p in (ROOT / "data/meva/videos").glob("*.avi") if any(c in p.name for c in (".G424.", ".G326."))),
    }
    summary = {}
    for src, paths in groups.items():
        paths = list(paths)
        rng = random.Random(f"{SEED}|sheet|{src}")
        rng.shuffle(paths)
        vdir, hdir, ldir = base / "videos" / src, base / "hidden", base / "labels"
        for d in (vdir, hdir, ldir):
            d.mkdir(parents=True, exist_ok=True)
        rows, key = [], []
        for k, p in enumerate(paths, 1):
            vid = f"{src[0].upper()}{k:03d}"
            link = vdir / f"{vid}{p.suffix.lower()}"
            if link.is_symlink() or link.exists():
                link.unlink()
            os.link(p.resolve(), link)  # a hard link: unlike a symbolic link, it shows no original name
            rows.append({"id": vid, "chemin": str(link.relative_to(ROOT)), "duree_s": duration(p)})
            key.append({"id": vid, "file": str(p.relative_to(ROOT))})
        for name, subset in (("julian", rows), ("roy_20pc", sorted(random.Random(f"{SEED}|second|{src}").sample(
                rows, max(1, round(0.2 * len(rows)))), key=lambda r: r["id"]))):
            f = ldir / f"{src}_{name}.csv"
            with f.open("w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=COLUMNS)
                w.writeheader()
                for r in subset:
                    w.writerow({c: r.get(c, "") for c in COLUMNS})
            summary[f.name] = {"rows": len(subset), "sha256": sha256(f)}
        (hdir / f"{src}_key.json").write_text(json.dumps(key, indent=1) + "\n")
    filmed = ldir / "filmed_julian.csv"
    with filmed.open("w", newline="") as fh:
        csv.DictWriter(fh, fieldnames=COLUMNS).writeheader()
    summary[filmed.name] = {"rows": 0, "sha256": sha256(filmed)}
    shutil.copyfile(HERE / "labeling/INSTRUCTIONS.txt", ldir / "INSTRUCTIONS.txt")
    write_manifest("sheets", {"columns": COLUMNS, "order": "random.Random('20261208|sheet|<source>').shuffle",
                              "second_reader": "20 % drawn with random.Random('20261208|second|<source>')",
                              "sheets": summary})
    for k, v in summary.items():
        print(f"  {k:24s} {v['rows']:4d} rows  {v['sha256']}")


if __name__ == "__main__":
    {"aboda": aboda, "meva": meva, "ucf": ucf, "ucf_normals": ucf_normals, "sheets": sheets}[sys.argv[1]]()
