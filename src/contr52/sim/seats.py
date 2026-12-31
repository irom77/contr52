"""Robots at the simulator's table: ours in this process, others over HTTP."""

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol

from contr52.engine import Engine
from contr52.position import SYSTEM

BUSY = (429, 503)
PATIENCE_S = 300


class Unreachable(RuntimeError):
    """A robot's server does not answer at all: no fault of its play, and the board can be played later."""


class Seat(Protocol):
    name: str
    systems: dict[str, str]

    def ask(self, endpoint: str, params: dict[str, str]) -> dict: ...


class LocalSeat:
    systems = {"ourSystem": SYSTEM, "theirSystem": SYSTEM}

    def __init__(self, engine: Engine):
        self.engine, self.name = engine, engine.robot.name

    def ask(self, endpoint: str, params: dict[str, str]) -> dict:
        return self.engine.answer(endpoint, params)


class HttpSeat:
    """A robot behind the Seat Robot API, told to play the daily's system."""

    def __init__(self, name: str, url: str, timeout_s: float = 300):
        self.name, self.url, self.timeout_s = name, url.rstrip("/"), timeout_s
        self.about = about = self._answer("/")
        lists = {"ourSystem": about.get("playsSystems", []), "theirSystem": about.get("readsSystems", [])}
        if SYSTEM not in lists["ourSystem"]:
            raise RuntimeError(f"{name} at {url} does not list {SYSTEM} under playsSystems")
        self.systems = {key: SYSTEM for key, names in lists.items() if SYSTEM in names}

    def _get(self, path: str) -> tuple[int, dict]:
        try:
            with urllib.request.urlopen(self.url + path, timeout=self.timeout_s) as reply:
                return reply.status, json.load(reply)
        except urllib.error.HTTPError as exc:
            try:
                return exc.code, json.load(exc)
            except ValueError:
                return exc.code, {}

    def ask(self, endpoint: str, params: dict[str, str]) -> dict:
        return self._answer(f"/{endpoint}?{urllib.parse.urlencode(params)}")

    def _answer(self, path: str) -> dict:
        """Waits out a busy server as the site does; retries any other error once (API §6)."""
        waited, busy, failed = 0, 0, False
        while True:
            try:
                status, body = self._get(path)
            except (OSError, http.client.HTTPException) as exc:
                if failed:
                    raise Unreachable(f"{self.name} at {self.url} does not answer: {exc}") from exc
                status, body = 0, {}
            if 200 <= status < 300:
                return body
            if status in BUSY and waited < PATIENCE_S:
                nap = min(2 ** busy, 5)
                busy += 1
            elif status not in BUSY and not failed:
                nap, failed = 1, True
            else:
                raise RuntimeError(f"{self.name} answered {status}: {body.get('error', 'no error text')}")
            waited += nap
            time.sleep(nap)
