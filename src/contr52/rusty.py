"""Client for contr52-bidder, the Rust process around rusty-bidding-bot."""

import json
import subprocess
import threading
from functools import lru_cache

from creole import server as wire
from creole.bridge.calls import DOUBLE, PASS, REDOUBLE

from contr52 import ROOT
from contr52.position import Position
from contr52.robots import MAX_EXPLANATION, Bid, EngineUnavailable

PROGRAM = str(ROOT / "bidder/target/release/contr52-bidder")
VUL = {(False, False): "None", (True, False): "NS", (False, True): "EW", (True, True): "All"}
WORDS = {PASS: "Pass", DOUBLE: "X", REDOUBLE: "XX"}


def _word(call: int) -> str:
    return WORDS.get(call) or wire.bid_token(call).replace("N", "NT")


def _pbn(cards) -> str:
    return ".".join("".join(wire.RANKS[c % 13] for c in sorted(cards) if c // 13 == s) for s in range(4))


class RustyBidder:
    """Bids one convention card for both sides. A call depends only on its position, so calls are cached."""

    def __init__(self, card: str = "Brill-GIB-BBO", tuning: str = "brill"):
        self.cards = {"ns": card, "tuning": tuning}
        self.lock = threading.Lock()
        self.process = None
        self.bid = lru_cache(4096)(self._bid)

    def close(self) -> None:
        if self.process:
            self.process.stdin.close()
            self.process.wait(5)
            self.process.stdout.close()
            self.process = None

    def _send(self, fn: str, req: dict) -> dict:
        self.process.stdin.write(json.dumps({"fn": fn, "req": req}) + "\n")
        self.process.stdin.flush()
        reply = self.process.stdout.readline()
        if not reply:
            raise BrokenPipeError("the bidder stopped")
        return json.loads(reply)

    def _start(self) -> None:
        self.process = subprocess.Popen([PROGRAM], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.engine = self._checked(self._send("createEngine", {"cards": self.cards}))["engine"]

    @staticmethod
    def _checked(reply: dict) -> dict:
        if not reply["ok"]:
            raise EngineUnavailable("; ".join(d["message"] for d in reply["diagnostics"] if d["severity"] == "error"))
        return reply

    def _ask(self, fn: str, req: dict) -> dict:
        with self.lock:
            for last_try in (False, True):
                try:
                    if self.process is None:
                        self._start()
                    return self._checked(self._send(fn, {"engine": self.engine, **req}))
                except OSError as exc:
                    self.process = None
                    if last_try:
                        raise EngineUnavailable(f"contr52-bidder does not run: {exc}") from exc

    @staticmethod
    def _table(p: Position) -> tuple[dict, list[str]]:
        table = {"dealer": wire.SEATS[p.dealer], "vul": VUL[p.vul], "scoring": p.matchtype, "audience": "brill"}
        return table, [_word(c) for c in p.calls]

    def call(self, p: Position) -> int:
        """The call without its explanation, in about half the time."""
        table, auction = self._table(p)
        return wire.parse_call(self._ask("bid", {**table, "hand": _pbn(p.hand), "auction": auction})["call"])

    def _bid(self, p: Position) -> Bid:
        table, auction = self._table(p)
        call = self._ask("bid", {**table, "hand": _pbn(p.hand), "auction": auction})["call"]
        # `explanation` in the reply above can describe the hand held; the announcement only describes the call.
        step = self._ask("interpret", {**table, "auction": [*auction, call]})["steps"][-1]
        text = " ".join((step["announcement"] or "No agreed meaning in our system").split())
        alert = bool(step["artificial"]) or (step["alert"] or {}).get("kind") == "alert"
        return Bid(wire.parse_call(call), text[:MAX_EXPLANATION], alert)
