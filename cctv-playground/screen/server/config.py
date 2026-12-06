"""The guard screen's settings file: which runs and footage sources to show.

Every relative path in the file is resolved against the root (cctv-playground/). A run is read
from its live folder when that holds the run, and from the sample under screen/sample/ when it
does not, or when the settings ask for the sample only.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Source:
    name: str
    used: bool
    show_images: bool
    credit: str
    cameras: tuple[str, ...]


@dataclass(frozen=True)
class RunConfig:
    id: str
    name: str
    folder: Path              # the run folder in use: the live one, or <sample>/run
    index: Path               # the index in use: the live one, or <sample>/index.json
    live_folder: Path         # as written in the settings file, whether it exists or not
    live_index: Path
    from_sample: bool
    site_records: Path | None  # folder with roster.csv, access_log.csv, procedures.md
    rules: Path | None         # the starter rule file
    site_profile: Path | None
    perception: Path | None
    default: bool
    videos: Path | None = None  # an index of the camera videos made playable (screen/tools/convert_videos.py), used when there


@dataclass(frozen=True)
class Settings:
    root: Path
    port: int
    data_dir: Path
    runs: tuple[RunConfig, ...]
    sources: dict[str, Source]
    targets_s: dict[str, int]
    nearby_window_s: int
    assistant_example: Path

    def run(self, run_id: str | None = None) -> RunConfig:
        """The run with this id; with None, the default run. An unknown id is a KeyError."""
        if run_id is None:
            return next(r for r in self.runs if r.default)
        for r in self.runs:
            if r.id == run_id:
                return r
        raise KeyError(run_id)

    def source_of(self, camera_id: str) -> Source | None:
        for source in self.sources.values():
            if camera_id in source.cameras:
                return source
        return None


ROOT = Path(__file__).resolve().parents[2]            # cctv-playground/
DEFAULT_SETTINGS = ROOT / "screen" / "settings.yaml"

_SOURCE_KEYS = {"used", "show_images", "credit", "cameras"}
_RUN_KEYS = {"id", "name", "folder", "index", "sample", "site_records", "rules", "site_profile",
             "perception", "default", "videos"}


def _stop(sentence: str) -> SystemExit:
    return SystemExit(f"The settings file is not right: {sentence}")


def load_settings(path: Path | None = None, *, root: Path | None = None,
                  data_dir: Path | None = None) -> Settings:
    path = Path(path) if path else DEFAULT_SETTINGS
    root = Path(root) if root else ROOT
    try:
        data = yaml.safe_load(path.read_text())
    except OSError:
        raise _stop(f"{path.name} cannot be read.") from None
    except yaml.YAMLError:
        raise _stop(f"{path.name} is not valid YAML.") from None
    if not isinstance(data, dict):
        raise _stop("it is empty or not a list of settings.")

    def under_root(value) -> Path | None:
        return root / value if value else None

    sample_only = bool(data.get("sample_only", False))

    runs_data = data.get("runs")
    if not isinstance(runs_data, list) or not runs_data:
        raise _stop("it has no runs. Add a 'runs' list with at least one run.")
    runs: list[RunConfig] = []
    for entry in runs_data:
        if not isinstance(entry, dict) or not entry.get("id"):
            raise _stop("a run has no id.")
        run_id = str(entry["id"])
        unknown = sorted(set(entry) - _RUN_KEYS)
        if unknown:
            raise _stop(f"run {run_id} has an unknown key '{unknown[0]}'.")
        for key in ("name", "folder", "index"):
            if not entry.get(key):
                raise _stop(f"run {run_id} has no {key}.")
        if any(r.id == run_id for r in runs):
            raise _stop(f"run {run_id} is listed twice.")
        live_folder = root / entry["folder"]
        live_index = root / entry["index"]
        sample = root / (entry.get("sample") or f"screen/sample/{run_id}")
        use_sample = sample_only or not (live_folder / "alerts.jsonl").is_file() or not live_index.is_file()
        runs.append(RunConfig(
            id=run_id, name=str(entry["name"]),
            folder=sample / "run" if use_sample else live_folder,
            index=sample / "index.json" if use_sample else live_index,
            live_folder=live_folder, live_index=live_index, from_sample=use_sample,
            site_records=under_root(entry.get("site_records")),
            rules=under_root(entry.get("rules")),
            site_profile=under_root(entry.get("site_profile")),
            perception=under_root(entry.get("perception")),
            default=bool(entry.get("default", False)),
            videos=under_root(entry.get("videos")),
        ))
    defaults = [r.id for r in runs if r.default]
    if not defaults:
        raise _stop("no run is marked as the default. Mark exactly one run with 'default: true'.")
    if len(defaults) > 1:
        raise _stop(f"more than one run is marked as the default ({', '.join(defaults)}). Mark exactly one.")

    sources: dict[str, Source] = {}
    for name, entry in (data.get("sources") or {}).items():
        if not isinstance(entry, dict):
            raise _stop(f"source {name} is not a list of settings.")
        unknown = sorted(set(entry) - _SOURCE_KEYS)
        if unknown:
            raise _stop(f"source {name} has an unknown key '{unknown[0]}'.")
        sources[str(name)] = Source(
            name=str(name), used=bool(entry.get("used", True)),
            show_images=bool(entry.get("show_images", True)),
            credit=str(entry.get("credit", "")),
            cameras=tuple(str(c) for c in entry.get("cameras") or ()),
        )

    example = root / (data.get("assistant_example") or "screen/sample/assistant-example.json")
    if sample_only or not example.is_file():
        example = root / "screen" / "sample" / "assistant-example.json"

    return Settings(
        root=root,
        port=int(data.get("port", 8787)),
        data_dir=Path(data_dir) if data_dir else root / (data.get("data_dir") or "runs/screen"),
        runs=tuple(runs), sources=sources,
        targets_s={str(k): int(v) for k, v in (data.get("targets_s") or {}).items()},
        nearby_window_s=int(data.get("nearby_window_s", 600)),
        assistant_example=example,
    )
