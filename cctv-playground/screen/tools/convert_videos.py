"""Make a run's camera videos playable in a browser: one mp4 (h264, yuv420p, no sound) per camera, and an index.

Run it from the root:  .venv/bin/python screen/tools/convert_videos.py

The never-seen run's videos are .avi files outside the project folder, so the screen cannot show them. For each run
whose entry in screen/settings.yaml names `videos` (an index file), this reads the run's site index, converts every
camera's file with ffmpeg into the folder of that index, and writes the index beside the videos: the site index's
cameras with `file` set to the new file name, and no labels. The screen uses that index for the camera videos when it
is there. The folder must be inside the project; never_seen/ is git-ignored, so nothing here is committed.

It needs ffmpeg. It asks before it overwrites anything (--yes answers for you), and it prints what it wrote.
Options: --run ID (only that run), --width N (narrower than this is kept; wider is scaled down; default 960).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from screen.server.config import load_settings  # noqa: E402

FFMPEG_NEEDED = ("ffmpeg is needed to convert the videos, and it was not found. Install it (on a Mac: brew install ffmpeg) "
                 "and run this again. Nothing was written.")


def _shown(path: Path, root: Path) -> str:
    """A path as the person reads it: relative to the project when it is inside it."""
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return str(path)


def _command(ffmpeg: str, source: Path, target: Path, width: int, fps: float | None) -> list[str]:
    key_every = max(1, round(fps or 30))   # a key picture every second, so the screen can move in a clip quickly
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
            "-map", "0:v:0", "-an",
            "-vf", f"scale='min({width},iw)':-2",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-g", str(key_every),
            "-movflags", "+faststart", "-f", "mp4", str(target)]


def main(argv: list[str] | None = None, *, root: Path = ROOT, settings_path: Path | None = None,
         ask: Callable[[str], str] = input, run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
         say: Callable[[str], None] = print, which: Callable[[str], str | None] = shutil.which) -> int:
    """0: done. 1: stopped by the person, or a video could not be converted. 2: nothing could be done."""
    parser = argparse.ArgumentParser(description="Convert a run's camera videos to mp4 for the guard screen.")
    parser.add_argument("--run", help="only this run id")
    parser.add_argument("--width", type=int, default=960, help="wider videos are scaled down to this width (default 960)")
    parser.add_argument("--yes", action="store_true", help="overwrite files that are there without asking")
    args = parser.parse_args(argv)

    settings = load_settings(settings_path or root / "screen" / "settings.yaml", root=root)
    runs = [r for r in settings.runs if r.videos is not None and (args.run is None or r.id == args.run)]
    if not runs:
        say(f"No run {'with id ' + args.run + ' ' if args.run else ''}names `videos` in the settings file, "
            "so there is nothing to convert. Nothing was written.")
        return 2
    for r in runs:
        if not r.videos.resolve().is_relative_to(root.resolve()):
            say(f"The videos of run {r.id} must go inside the project folder; the settings file names "
                f"{r.videos}. Nothing was written.")
            return 2
        if not r.live_index.is_file():
            say(f"The site index of run {r.id} is not on this machine ({_shown(r.live_index, root)}). Nothing was written.")
            return 2
    ffmpeg = which("ffmpeg")
    if ffmpeg is None:
        say(FFMPEG_NEEDED)
        return 2

    # what each run would write, and which of it is there already
    plans = []
    for r in runs:
        index = json.loads(r.live_index.read_text(encoding="utf-8"))
        out = r.videos.parent
        jobs = []
        for camera in index.get("cameras") or []:
            stored = Path(str(camera.get("file") or ""))
            source = stored if stored.is_absolute() else r.live_index.parent / stored
            jobs.append((camera, source, out / f"{camera['id']}.mp4"))
        plans.append((r, index, jobs))
    there = [t for _, _, jobs in plans for _, source, t in jobs if source.is_file() and t.exists()]
    there += [r.videos for r, _, _ in plans if r.videos.exists()]
    if there and not args.yes:
        answer = ask(f"{len(there)} files are there already, in {', '.join(sorted({_shown(t.parent, root) for t in there}))}. "
                     "Overwrite them? Type yes to go on: ")
        if answer.strip().lower() not in ("y", "yes"):
            say("Nothing was written.")
            return 1

    failed = False
    for r, index, jobs in plans:
        out = r.videos.parent
        out.mkdir(parents=True, exist_ok=True)
        cameras = []
        for camera, source, target in jobs:
            if not source.is_file():
                say(f"{camera['id']}: its video is not on this machine ({source.name}). Skipped.")
                continue
            part = target.with_name(target.stem + ".part.mp4")
            done = run(_command(ffmpeg, source, part, args.width, camera.get("fps")), capture_output=True, text=True)
            if done.returncode != 0 or not part.is_file():
                part.unlink(missing_ok=True)
                reason = (done.stderr or "").strip().splitlines()[-1:] or ["no reason given"]
                say(f"{camera['id']}: {source.name} could not be converted: {reason[0]}")
                failed = True
                continue
            os.replace(part, target)
            entry = {k: v for k, v in camera.items() if k not in ("file", "source")}
            cameras.append({**entry, "file": target.name, "converted_from": source.name})
            say(f"{camera['id']}: wrote {_shown(target, root)} (from {source.name})")
        written = {"name": index.get("name"), "start": index.get("start"), "duration_s": index.get("duration_s"),
                   "cameras": cameras}
        part = r.videos.with_name(r.videos.name + ".part")
        part.write_text(json.dumps(written, indent=1) + "\n", encoding="utf-8")
        os.replace(part, r.videos)
        say(f"Wrote {_shown(r.videos, root)}: {len(cameras)} of {len(jobs)} cameras of run {r.id}. "
            "The screen plays them from its next start.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
