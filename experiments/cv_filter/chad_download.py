"""Extract chosen videos from CHAD_Videos.zip on Google Drive without downloading the 82 GB archive (CHAD_CHECK.md).

    .venv/bin/python -I experiments/cv_filter/chad_download.py data/chad

For each video, two HTTP range requests: its 30-byte local header (to find where the data starts), then exactly its
compressed bytes, inflated straight into data/chad/videos/<name>.mp4 (no compressed copy is kept). The CRC-32 and the
size are checked against the archive's central directory (videos_zip_index.json); a file that fails is deleted.
Before each video, the free space must stay >= 8 GB after all the videos still to come. Finished videos are skipped
on a rerun.

Subset (option B, chosen by the project owner on 30 November 2026): the 134 videos with anomalous frames
(meta/anomaly_labels) and 8 normal clips, 2 per camera, drawn with random.Random(20261130).
"""
import json
import shutil
import struct
import sys
import time
import urllib.request
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from chad_zipindex import drive_url  # noqa: E402

KEEP_FREE = 8_000_000_000
NORMAL = ["1_008_0", "1_018_0", "2_043_0", "2_045_0", "3_012_0", "3_039_0", "4_022_0", "4_040_0"]
CHUNK = 8 << 20


def get(url, start, end):
    req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}", "User-Agent": "curl/8"})
    return urllib.request.urlopen(req, timeout=120)


def chosen(root):
    anomalous = sorted(p.stem for p in (root / "meta" / "anomaly_labels").glob("*.npy")
                       if np.load(p, allow_pickle=False).any())
    return anomalous + NORMAL


def verify(path, entry):
    if not path.exists() or path.stat().st_size != entry["size"]:
        return False
    crc = 0
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            crc = zlib.crc32(chunk, crc)
    return crc == entry["crc"]


def extract(url, entry, out):
    head = get(url, entry["offset"], entry["offset"] + 29).read()
    if head[:4] != b"PK\x03\x04":
        raise RuntimeError(f"{entry['name']}: no local header at {entry['offset']}")
    n, m = struct.unpack("<HH", head[26:30])
    start = entry["offset"] + 30 + n + m
    resp = get(url, start, start + entry["compressed"] - 1)
    tmp = out.with_suffix(".part")
    inflater, crc, written = zlib.decompressobj(-15), 0, 0
    with open(tmp, "wb") as f:
        while chunk := resp.read(CHUNK):
            data = inflater.decompress(chunk)
            f.write(data)
            crc, written = zlib.crc32(data, crc), written + len(data)
        data = inflater.flush()
        f.write(data)
        crc, written = zlib.crc32(data, crc), written + len(data)
    if crc != entry["crc"] or written != entry["size"]:
        tmp.unlink()
        raise RuntimeError(f"{entry['name']}: CRC or size mismatch ({written} B, crc {crc} vs {entry['crc']})")
    tmp.rename(out)


def main(root):
    index = {r["name"][:-4]: r for r in json.loads((root / "videos_zip_index.json").read_text())}
    names = chosen(root)
    out_dir = root / "videos"
    out_dir.mkdir(exist_ok=True)
    todo = [v for v in names if not verify(out_dir / f"{v}.mp4", index[v])]
    print(f"{len(names)} videos chosen ({len(names) - len(todo)} already done), "
          f"{sum(index[v]['size'] for v in todo):,} B to write; free {shutil.disk_usage(root).free:,} B", flush=True)
    url, t0, done_bytes = drive_url(), time.time(), 0
    for i, v in enumerate(todo, 1):
        remaining = sum(index[w]["size"] for w in todo[i - 1:])
        free = shutil.disk_usage(root).free
        if free - remaining < KEEP_FREE:
            raise SystemExit(f"stop before {v}: free {free:,} B - remaining {remaining:,} B < 8 GB")
        for attempt in range(3):
            try:
                extract(url, index[v], out_dir / f"{v}.mp4")
                break
            except Exception as e:  # expired session, network error: fresh URL, retry
                print(f"  {v} attempt {attempt + 1} failed: {e}", flush=True)
                url = drive_url()
        else:
            raise SystemExit(f"{v}: three failures, stopping")
        done_bytes += index[v]["size"]
        print(f"{i}/{len(todo)} {v} {index[v]['size']:,} B ok, {done_bytes / (time.time() - t0) / 1e6:.1f} MB/s", flush=True)
    print(f"done; free {shutil.disk_usage(root).free:,} B", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
