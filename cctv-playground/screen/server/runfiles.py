"""One recorded run and its site, read once and never written.

The run folder is the live one or the sample (config.RunConfig.folder). Everything here is read with the
existing modules as they are: load_site for the index, SiteContext for the roster and the badge log,
rules_tester.recorded for the candidates as perception delivered them.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from agentlab.rules_tester import recorded
from cctv_playground.clock import ReplayClock
from cctv_playground.context import SiteContext
from cctv_playground.site import Site, load_site

from .config import RunConfig, Settings

RECORD_FILES = {"roster": "roster.csv", "access_log": "access_log.csv", "procedures": "procedures.md"}


def read_lines(path: Path) -> list[dict]:
    """The rows of a JSON-lines file; [] when the file is not there."""
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@dataclass
class RunFiles:
    config: RunConfig
    site: Site                    # without labels; its context is the run's site records, or nothing
    records: SiteContext | None   # the roster and the badge log, readable to the end; None without site records
    start: datetime
    duration_s: int
    cards: list[dict]             # run_log.jsonl, one row per card, cameras of an unused source left out
    alerts: dict[str, dict]       # alerts.jsonl by alert id
    updates: list[dict]           # updates.jsonl, in file order
    recorded: dict[str, dict]     # rules_tester.recorded() by alert id

    def at(self, iso: str) -> float:
        """Seconds since the run start, with their fraction."""
        return (datetime.fromisoformat(iso) - self.start).total_seconds()

    def s(self, iso: str) -> int:
        """Whole seconds since the run start, cut down."""
        return math.floor(self.at(iso))

    def iso(self, seconds: float) -> str:
        from datetime import timedelta
        return (self.start + timedelta(seconds=int(seconds))).isoformat(timespec="seconds")

    def clock_s(self, clock: str) -> int | None:
        """Seconds since the run start of a site clock time such as 13:51:10, on the run's own day."""
        try:
            return self.s(self.site.parse_time(clock).isoformat())
        except ValueError:
            return None


_CACHE: dict[tuple, RunFiles] = {}


def load_run(config: RunConfig, settings: Settings) -> RunFiles:
    """The run of a settings entry. Read once per folder and file dates; a changed file is read again."""
    names = ("run_log.jsonl", "alerts.jsonl", "updates.jsonl")
    stamp = tuple((config.folder / n).stat().st_mtime_ns if (config.folder / n).is_file() else 0 for n in names)
    used = tuple(sorted(name for name, source in settings.sources.items() if source.used))
    # the whole entry is in the key: two runs of one folder (another perception folder, another id) are two runs
    key = (config, str(config.folder), str(config.index), str(config.live_folder), str(config.live_index),
           str(config.site_records), config.from_sample, stamp, used)
    if key not in _CACHE:
        while len(_CACHE) >= 8:  # a few runs are kept, so switching between two runs does not read them again
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = _read(config, settings)
    return _CACHE[key]


def camera_used(settings: Settings, camera_id: str) -> bool:
    """A camera whose footage source is switched off is left out, with its alerts."""
    source = settings.source_of(camera_id)
    return source is None or source.used


def _read(config: RunConfig, settings: Settings) -> RunFiles:
    site = load_site(config.index)
    context = {}
    if config.site_records is not None:
        context = {name: config.site_records / file for name, file in RECORD_FILES.items()}
    site = replace(site, labels=[], context=context,
                   cameras=[c for c in site.cameras if camera_used(settings, c.id)])
    records = None
    if config.site_records is not None:
        clock = ReplayClock(site.start, site.end)
        clock.jump(site.end)  # the whole badge log can be read; a rule still never looks past an alert's detection
        records = SiteContext(site, clock)
    cameras = {c.id for c in site.cameras}
    alerts = {a["id"]: a for a in read_lines(config.folder / "alerts.jsonl")}
    return RunFiles(
        config=config, site=site, records=records, start=site.start, duration_s=int(site.duration_s),
        cards=[r for r in read_lines(config.folder / "run_log.jsonl") if r["camera"] in cameras],
        alerts=alerts, updates=read_lines(config.folder / "updates.jsonl"),
        recorded={r["alert"]: r for r in recorded(config.folder)})
