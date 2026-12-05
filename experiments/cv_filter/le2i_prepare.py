"""Le2i fall dataset (dat@UBFC, CC BY-NC-SA): verify the downloaded archive and keep only the cuts around the falls
(ARCHITECTURE.md 15.4 and the cut rule of general_eval_cut_rule.json). Local; nothing is sent; Christian downloads the
archive by hand (the site checks for robots).

    .venv/bin/python -I experiments/cv_filter/le2i_prepare.py --list      # what the archive holds, nothing written
    .venv/bin/python -I experiments/cv_filter/le2i_prepare.py             # verify, cut, write the manifest
    .venv/bin/python -I experiments/cv_filter/le2i_prepare.py --delete-zip   # same, then delete the archive

Input:  data/le2i/FallDataset.zip (8.95 GB), put there by hand.
Output: data/le2i/cuts/<scene>__<video>.mp4, one per fall (H.264, CRF 18, the archive's own resolution and frame
        rate), and data/le2i/manifest.json: for every video of the archive, its member name, size, CRC check, fall
        frames from Le2i's annotation, and the cut kept (or why none). Nothing from Le2i goes into git.

The archive (seen on 2 December 2026) holds one stored zip per scene (Coffee_room_01, Coffee_room_02, Home_01,
Home_02, Lecture_room, Office) and a README; the scene zips are read in place, never written to disk. A video's
name is its path inside its scene zip, e.g. "Coffee_room_01/Videos/video (1).avi".

Steps:
  1. Integrity: the outer archive and every scene zip are checked with testzip (CRC-32 of every member); each video
     is CRC-checked again while it is read; the archive's SHA-256 is recorded in the manifest. Member names are never used as paths: each video is copied to a temporary
     file with a fixed name, so a crafted name cannot write outside data/le2i.
  2. Pairing: a video (.avi, .mp4, .mpg, .mov, .mkv) is paired with the annotation text file of the same scene and
     number (Le2i ships, per scene, "Videos/video (N).avi" and "Annotation_files/video (N).txt"; the script matches
     on the scene folder and the number in the stem, and lists every unpaired file instead of guessing).
  3. Fall frames: the first two integers of the annotation file are the fall's first and last frame (Le2i's
     format); 0 and 0, or no annotation, means no fall: the video is listed, not kept.
  4. Cut (general_eval_cut_rule.json, "person_down"): from 60 s before the fall's first frame to 60 s after its
     last, clipped to the video; re-encoded with ffmpeg so that the cut is exact at any frame.
  5. Order: videos are handled in the draw order frozen in general_eval_recall_draw.json: the SHA-256 of
     "20261208|le2i|<video name>", smallest first; each row keeps its rank, and the first ones fill Le2i's share.
These fall frames only place the cut. The truth of the evaluation is written blind by Julian on the cuts
(ARCHITECTURE.md 15.5).
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/le2i"
ZIP = DATA / "FallDataset.zip"
RULE = Path(__file__).resolve().parent / "general_eval_cut_rule.json"
DRAW_SEED = 20261208
VIDEO_EXT = {".avi", ".mp4", ".mpg", ".mpeg", ".mov", ".mkv"}


def number(stem: str):
    m = re.findall(r"\d+", stem)
    return int(m[-1]) if m else None


def scene_of(name: str) -> str:
    """The scene folder: the parent of 'Videos' or 'Annotation_files' when present, else the parent folder."""
    parts = PurePosixPath(name).parts[:-1]
    for i, p in enumerate(parts):
        if p.lower().startswith(("video", "annotation")) and i > 0:
            return "/".join(parts[:i])
    return "/".join(parts)


def pair(names):
    """(pairs, unpaired): pairs = [(video member, annotation member or None)], keyed by (scene, number)."""
    videos, notes = {}, {}
    for n in names:
        if n.endswith("/"):
            continue
        p = PurePosixPath(n)
        key = (scene_of(n), number(p.stem))
        if p.suffix.lower() in VIDEO_EXT:
            videos.setdefault(key, []).append(n)
        elif p.suffix.lower() == ".txt" and "annotation" in n.lower():
            notes.setdefault(key, []).append(n)
    pairs, unpaired = [], []
    for key, vs in sorted(videos.items(), key=lambda kv: (kv[0][0], kv[0][1] if kv[0][1] is not None else -1)):
        ns = notes.get(key, [])
        for v in vs:
            pairs.append((v, ns[0] if len(ns) == 1 and len(vs) == 1 else None))
        if len(ns) != 1 or len(vs) != 1:
            unpaired.append({"key": list(key), "videos": vs, "annotations": ns})
    for key, ns in notes.items():
        if key not in videos:
            unpaired.append({"key": list(key), "videos": [], "annotations": ns})
    return pairs, unpaired


def fall_frames(text: str):
    """(first, last) fall frame from Le2i's annotation text, or None when there is no fall."""
    ints = [int(x) for x in re.findall(r"-?\d+", "\n".join(text.splitlines()[:2]))]
    if len(ints) < 2 or (ints[0] <= 0 and ints[1] <= 0) or ints[1] < ints[0]:
        return None
    return ints[0], ints[1]


def cut_window(first: int, last: int, fps: float, duration_s: float, before_s: float, after_s: float):
    start = max(0.0, first / fps - before_s)
    end = min(duration_s, last / fps + after_s)
    return round(start, 3), round(end, 3)


def probe(path: Path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    s, f = d["streams"][0], d["format"]
    num, den = (int(x) for x in s["r_frame_rate"].split("/"))
    return {"width": s["width"], "height": s["height"], "fps": num / den if den else 25.0,
            "duration_s": float(f.get("duration") or 0)}


def draw_rank_key(video_name: str) -> str:
    return hashlib.sha256(f"{DRAW_SEED}|le2i|{video_name}".encode()).hexdigest()


class Archive:
    """The outer zip and the scene zips stored in it, read in place: names() lists every file with its path inside
    its scene zip; read() and open() return its bytes and a stream (CRC-checked by zipfile)."""

    def __init__(self, path: Path):
        self.outer = zipfile.ZipFile(path)
        self.where = {}  # inner name -> (scene zip or None, member)
        self.inner = {}
        for n in self.outer.namelist():
            if n.lower().endswith(".zip"):
                z = zipfile.ZipFile(self.outer.open(n))
                self.inner[n] = z
                for m in z.namelist():
                    if not m.endswith("/"):
                        self.where[m] = (n, m)
            elif not n.endswith("/"):
                self.where[n] = (None, n)

    def names(self):
        return list(self.where)

    def _zip(self, name):
        outer, member = self.where[name]
        return (self.inner[outer] if outer else self.outer), member

    def read(self, name) -> bytes:
        z, m = self._zip(name)
        return z.read(m)

    def open(self, name):
        z, m = self._zip(name)
        return z.open(m)

    def size(self, name) -> int:
        z, m = self._zip(name)
        return z.getinfo(m).file_size

    def container(self, name):
        return self.where[name][0]

    def testzip(self):
        """First bad member (outer or inner), or None."""
        bad = self.outer.testzip()
        if bad:
            return bad
        for n, z in self.inner.items():
            bad = z.testzip()
            if bad:
                return f"{n}/{bad}"
        return None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def safe_name(member: str) -> str:
    p = PurePosixPath(member)
    scene = re.sub(r"[^A-Za-z0-9_-]+", "_", scene_of(member)).strip("_") or "scene"
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", p.stem).strip("_") or "video"
    return f"{scene}__{stem}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", type=Path, default=ZIP)
    ap.add_argument("--out", type=Path, default=DATA)
    ap.add_argument("--list", action="store_true", help="list the archive's videos and annotations, write nothing")
    ap.add_argument("--delete-zip", action="store_true", help="delete the archive once every cut is written")
    args = ap.parse_args(argv)
    if not args.zip.exists():
        raise SystemExit(f"{args.zip} not found: download FallDataset.zip by hand first (see the docstring).")
    rule = json.loads(RULE.read_text())["classes"]["person_down"]
    z = Archive(args.zip)
    names = z.names()
    pairs, unpaired = pair(names)
    pairs.sort(key=lambda p: draw_rank_key(p[0]))
    if args.list:
        scenes = {}
        for v, a in pairs:
            sc = scene_of(v)
            scenes.setdefault(sc, [0, 0])
            scenes[sc][0] += 1
            scenes[sc][1] += a is not None
        print(len(names), "files in", len(z.inner), "scene zips;", len(pairs), "videos;", len(unpaired), "unpaired groups")
        for sc, (n, a) in sorted(scenes.items()):
            print(f"  {sc:20s} {n:3d} videos, {a:3d} with an annotation file")
        for u in unpaired[:5]:
            print("  unpaired", u)
        return
    bad = z.testzip()
    if bad:
        raise SystemExit(f"CRC error in {bad}: the archive is damaged, nothing written")
    print("integrity: every member of the archive and of the scene zips passes its CRC check", flush=True)
    cuts = args.out / "cuts"
    cuts.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(dir=args.out) as tmp:
        tmp = Path(tmp)
        for rank, (video, note) in enumerate(pairs, 1):
            row = {"draw_rank": rank, "member": video, "scene_zip": z.container(video), "annotation": note,
                   "bytes": z.size(video)}
            text = z.read(note).decode("utf-8", "replace") if note else ""  # CRC checked by zipfile
            frames = fall_frames(text) if note else None
            row["fall_frames"] = list(frames) if frames else None
            if frames is None:
                row["kept"] = None
                row["why_not"] = "no annotation file in the archive" if note is None else "no fall in the annotation"
                rows.append(row)
                continue
            local = tmp / ("video" + PurePosixPath(video).suffix.lower())
            with z.open(video) as src, local.open("wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 22)
            row["crc_ok"] = True
            info = probe(local)
            start, end = cut_window(*frames, info["fps"], info["duration_s"], rule["before_s"], rule["after_s"])
            name = safe_name(video) + ".mp4"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{start}", "-i", str(local),
                            "-t", f"{end - start}", "-an", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                            str(cuts / name)], check=True)
            row.update({"video": info, "cut_s": [start, end], "kept": f"cuts/{name}",
                        "kept_sha256": sha256(cuts / name)})
            local.unlink()
            rows.append(row)
            print(rank, name, row["cut_s"], flush=True)
    readme = z.read("README.txt").decode("utf-8", "replace") if "README.txt" in names else None
    manifest = {"archive": str(args.zip.name), "archive_bytes": args.zip.stat().st_size,
                "archive_sha256": sha256(args.zip), "integrity": "testzip passed on the archive and every scene zip",
                "video_name": "path inside its scene zip; draw order = SHA-256 of '20261208|le2i|<video name>'",
                "readme": readme, "rule": rule, "scene_zips": sorted(z.inner),
                "videos": len(rows), "with_annotation": sum(r["annotation"] is not None for r in rows),
                "falls_kept": sum(r["kept"] is not None for r in rows),
                "unpaired": unpaired, "rows": rows}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(manifest["falls_kept"], "cuts kept of", len(rows), "videos;", len(unpaired), "unpaired groups (see manifest)")
    if args.delete_zip:
        args.zip.unlink()
        print("archive deleted")


if __name__ == "__main__":
    sys.exit(main())
