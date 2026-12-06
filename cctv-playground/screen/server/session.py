"""One guard's shift on one recorded run (brief, section 5.1).

A session is a working copy of the run folder, an append-only log (session.jsonl), the name on shift and the front:
the furthest replay time reached. Everything is written under settings.data_dir; the recorded run is only read.
The log is only ever opened for append, one `write` per line, so a line is never half written and an earlier byte
never changes. The name and the front are kept in state.json, written through a temp file and os.replace.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
from datetime import datetime
from pathlib import Path

from .config import Settings
from .errors import Refused
from .model import build_model
from . import working
from .rules import listed, starter_events, write_explained
from .runfiles import RunFiles

NAME_SENTENCE = "Give a name of 1 to 80 characters to start the shift."
NO_TIME = "That is not a time the screen can read."
ONE_LINE = "A name is one line of plain text, 1 to 80 characters."
_NOT_PLAIN = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")  # line breaks and control characters


def clean_name(name: object) -> str:
    text = name.strip() if isinstance(name, str) else ""
    if not 1 <= len(text) <= 80:
        raise Refused(NAME_SENTENCE)
    if _NOT_PLAIN.search(text):  # the name goes into every line, the decisions and the report
        raise Refused(ONE_LINE)
    return text


class Session:
    def __init__(self, settings: Settings, run: RunFiles):
        self.settings, self.run = settings, run
        self.folder: Path = settings.data_dir / "sessions" / run.config.id
        self.copy: Path = self.folder / "run"
        self.log: Path = self.folder / "session.jsonl"
        self._state = self.folder / "state.json"
        self._lock = threading.RLock()

    # ---- what the session holds -------------------------------------------------------------------

    @property
    def started(self) -> bool:
        return self.log.is_file()

    def _kept(self) -> dict:
        try:
            data = json.loads(self._state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    @property
    def on_shift(self) -> str | None:
        return (self._kept().get("on_shift") or None) if self.started else None

    @property
    def front(self) -> str | None:
        return (self._kept().get("front") or None) if self.started else None

    def events(self) -> list[dict]:
        if not self.log.is_file():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines() if line.strip()]

    def model(self) -> dict:
        return build_model(self.run, self.events() or starter_events(self.run), self.settings)

    def payload(self) -> dict:
        return {"run": self.run.config.id, "started": self.started, "on_shift": self.on_shift, "front": self.front,
                "events": self.events(), "model": self.model()}

    # ---- writing ----------------------------------------------------------------------------------

    def _keep(self, **changes) -> None:
        data = {**self._kept(), **changes}
        temp = self._state.with_name("state.json.tmp")
        temp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(temp, self._state)

    def _write(self, line: dict) -> dict:
        with self.log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line) + "\n")
        return line

    def _line(self, type: str, replay_time: str, by: str | None, **fields) -> dict:
        return {"type": type, "replay_time": replay_time,
                "wall_time": datetime.now().astimezone().isoformat(timespec="seconds"), "by": by, **fields}

    def time_of(self, replay_time: object) -> str:
        """A replay time as ISO site time to the second, inside the run."""
        try:
            moment = datetime.fromisoformat(str(replay_time))
        except ValueError:
            raise Refused(NO_TIME) from None
        if not isinstance(replay_time, str) or moment.tzinfo is not None:
            raise Refused(NO_TIME)
        seconds = min(max(self.run.s(moment.isoformat()), 0), self.run.duration_s)
        return self.run.iso(seconds)

    def _need_started(self) -> None:
        if not self.started:
            raise Refused("Start the shift first.", 409)

    def start(self, name: str) -> None:
        name = clean_name(name)
        with self._lock:
            if self.started:
                raise Refused("This session has already started.", 409)
            if self.copy.exists():      # a copy left by a shift that never wrote its first line
                shutil.rmtree(self.copy)
            self.folder.mkdir(parents=True, exist_ok=True)
            shutil.copytree(self.run.config.folder, self.copy)
            first = self.run.iso(0)
            # the rules in force are those of the working copy (a fresh data folder: the starter file)
            on = self.run.records is not None and self.run.config.rules is not None
            rules = listed(working.active(self.settings, self.run)) if on else []
            self._keep(on_shift=name, front=first)
            self._write(self._line("session_start", first, name, run=self.run.config.id, rules=rules))

    def reset(self, name: str | None = None, *, forget: bool = False) -> None:
        """Delete the session and start a new one with `name`, else with the name it had. With `forget` no name is
        kept, and the session is simply not started."""
        with self._lock:
            kept = None if forget else clean_name(name) if name is not None else self.on_shift
            here, data = self.folder.resolve(), self.settings.data_dir.resolve()
            if not here.is_relative_to(data) or here == data:
                raise Refused("The session folder is not inside the data folder, so it was not deleted.", 500)
            if self.folder.exists():
                shutil.rmtree(self.folder)
            if kept:
                self.start(kept)

    def advance(self, replay_time: str) -> list[dict]:
        with self._lock:
            self._need_started()
            until = self.time_of(replay_time)
            if until <= (self.front or ""):
                return []
            seen = {e["card"] for e in self.events() if e["type"] == "displayed"}
            due = sorted((c["appears_at"], c["id"]) for c in self.model()["cards"]
                         if c["id"] not in seen and self.run.iso(c["appears_at"]) <= until)
            new = [self._write(self._line("displayed", self.run.iso(at), None, card=card)) for at, card in due]
            # an alert that a rule explains must look explained in the copy before a person answers it
            write_explained(self.run, self.events(), self.copy, self.run.s(until))
            self._keep(front=until)
            return new

    def append(self, type: str, replay_time: str, **fields) -> list[dict]:
        with self._lock:
            self._need_started()
            at = self.time_of(replay_time)
            if at < (self.front or ""):
                raise Refused(f"This is before the front ({self.front[11:19]}). Nothing was logged.", 409)
            by = fields.pop("by", self.on_shift)
            new = self.advance(at)
            new.append(self._write(self._line(type, at, by, **fields)))
            return new

    def set_name(self, name: str, replay_time: str) -> list[dict]:
        name = clean_name(name)
        with self._lock:
            was = self.on_shift
            new = self.append("on_shift_changed", replay_time, by=name, name=name, was=was)
            self._keep(on_shift=name)
            return new
