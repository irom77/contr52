"""The Seat Robot API's own checklist (§9), run against any address."""

import json
import random
import re
import urllib.error
import urllib.parse
import urllib.request

from creole import server as wire

from contr52.position import SYSTEM
from contr52.sim.seats import HttpSeat
from contr52.sim.table import deal, pbn, play_board

FLAGS = "players manualAlerts dummyProgress match cc carding samples readings".split()
BID = dict(seat="S", dealer="N", vul="NS", ctx="1S--", hand="T73.762.A54.Q985")
LEAD = dict(seat="E", dealer="N", vul="NS", ctx="1S--2S--4S------", hand="J9.KQ98.876.J432")
PLAY = dict(LEAD, seat="N", hand="AKQ82.AJ4.KT9.76", dummy="T73.762.A54.Q985", played="HK")
TIME = dict(boardTimeLimitMs="120000", boardTimeUsedMs="4200", sessionTimeLimitMs="960000",
            sessionTimeUsedMs="131900", sessionBoardsLeft="6")
MEANINGS = json.dumps(["5+ spades", ""])
# The longest request the site sends is about 8,000 characters (API §5).
LONG = dict(BID, ctx="1C1D1H1S1N2C", meanings=json.dumps(["", "♠" * 285] * 3, ensure_ascii=False))


class _Client:
    def __init__(self, url: str):
        self.url, self.without_cors = url.rstrip("/"), []

    def get(self, path: str, **params) -> tuple[int, dict]:
        full = f"{self.url}/{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
        try:
            reply = urllib.request.urlopen(full, timeout=300)
        except urllib.error.HTTPError as exc:
            reply = exc
        with reply:
            if reply.headers.get("Access-Control-Allow-Origin") is None:
                self.without_cors.append(path)
            try:
                return reply.status, json.loads(reply.read())
            except ValueError:
                return reply.status, {}


def _points(cards) -> int:
    return sum(max(0, 4 - c % 13) for c in cards)


def _announced_points(text: str) -> tuple[int, int] | None:
    found = re.search(r"HCP=(\d+)(?:-(\d+)|(\+))?", text)
    if not found:
        return None
    low = int(found[1])
    return low, 40 if found[3] else int(found[2] or low)


def _openings(client: _Client, hands: int) -> tuple[int, int]:
    """(Passes with 14 or more points, openings inside their announced points), out of `hands`."""
    strong_passes = inside = 0
    rng = random.Random(207)
    for _ in range(hands):
        cards = rng.sample(range(52), 13)
        _, body = client.get("bid", **{**BID, "seat": "N", "ctx": "", "hand": pbn(cards)})
        said = _announced_points(body.get("explanation") or "")
        strong_passes += body.get("bid") == "--" and _points(cards) >= 14 and not body.get("alert")
        inside += said is not None and said[0] <= _points(cards) <= said[1]
    return strong_passes, inside


def check(url: str, hands: int = 200) -> list[tuple[str, bool, str]]:
    """(what, passed, detail) for every row."""
    c, rows = _Client(url), []

    def row(what: str, passed: bool, detail="") -> None:
        rows.append((what, bool(passed), str(detail)))

    def answered(reply, key) -> bool:
        return reply[0] == 200 and key in reply[1]

    status, about = c.get("")
    row("GET / answers 200", status == 200, status)
    row("every flag is stated", all(isinstance(about.get(f), bool) for f in FLAGS))
    row("optional parts offered", True, ", ".join(f for f in FLAGS if about.get(f)) or "none")
    session = c.get("", eventType="daily", event="x", partner="Brill", opponents="Brill")
    row("GET / naming a session", session[0] == 200 and {**session[1], "preferred": 0} == {**about, "preferred": 0})

    bid = c.get("bid", **BID)
    row("/bid answers with explanation and alert",
        answered(bid, "bid") and bid[1].get("explanation") and isinstance(bid[1].get("alert"), bool), bid[1])
    for name, extra in [("meanings", {"meanings": MEANINGS}), ("partnerMeanings", {"meanings": MEANINGS,
                        "partnerMeanings": "true"}), ("matchtype MP", {"matchtype": "MP"}),
                        ("matchtype IMP", {"matchtype": "IMP"}), ("the time parameters", TIME)]:
        replies = [c.get(e, **p, **extra) for e, p in (("bid", BID), ("lead", LEAD), ("play", PLAY))]
        row(f"{name} accepted everywhere", all(s == 200 for s, _ in replies), [s for s, _ in replies])
    long = c.get("bid", **LONG)
    row("a request of 8,000 characters is answered", answered(long, "bid"), long[0])
    names = [(k, n) for k, l in (("ourSystem", "playsSystems"), ("theirSystem", "readsSystems"),
                                 ("ourCarding", "cardings"), ("theirCarding", "cardings")) for n in about.get(l, [])]
    refused = [f"{k}={n}" for k, n in names if any(c.get(e, **p, **{k: n})[0] != 200
                                                  for e, p in (("bid", BID), ("lead", LEAD), ("play", PLAY)))]
    row("every listed system and carding accepted", not refused, refused)
    unknown = c.get("bid", **BID, ourSystem="NO-SUCH-CARD")
    row("an unlisted system is 400 with an error", unknown[0] == 400 and unknown[1].get("error"), unknown)

    lead, play = c.get("lead", **LEAD), c.get("play", **PLAY)
    row("/lead answers a card from the hand",
        answered(lead, "card") and wire.parse_card(lead[1]["card"]) in wire.parse_hand(LEAD["hand"]), lead[1])
    row("dummy's card is answered for declarer", play[1].get("card") in ("H7", "H6", "H2"), play[1])
    row("the same request gets the same answer", (bid, lead, play) == (
        c.get("bid", **BID), c.get("lead", **LEAD), c.get("play", **PLAY)))
    seat = HttpSeat("robot", url)
    try:
        for number in (1, 2, 3):
            play_board(deal(9, number), seat, seat, "IMP", board_over_must_answer=True)
        row("three whole boards, all four seats, legal, board over answered", True)
    except Exception as exc:
        row("three whole boards, all four seats, legal, board over answered", False, exc)
    out = c.get("play", **{**BID, "ctx": "--------", "played": ""})
    row("a passed-out board over is 2xx without a card", out[0] == 200 and "card" not in out[1], out)
    bad = [c.get("bid"), c.get("bid", **{**BID, "hand": "AK"}), c.get("play", **{**PLAY, "seat": "W"})]
    row("malformed requests are errors with a text", all(s >= 400 and b.get("error") for s, b in bad), bad)
    strong_passes, inside = _openings(c, hands)
    row("no unexplained Pass with 14 or more points", strong_passes == 0, strong_passes)
    row("openings fit their announced points (97% or more)", inside >= 0.97 * hands, f"{inside} of {hands}")
    row("CORS header on every answer", not c.without_cors, c.without_cors[:5])
    row(f"plays {SYSTEM}", SYSTEM in about.get("playsSystems", []))
    return rows
