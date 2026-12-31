import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from creole import server as wire
from helpers import CTX, HANDS

from contr52.sim.score import ns_score
from contr52.sim.seats import HttpSeat, Unreachable
from contr52.sim.table import Deal, SeatFault, deal, play_board

BOARD7 = Deal(0, (True, False), tuple(tuple(wire.parse_hand(HANDS[s])) for s in "NESW"))


class Script:
    """Bids from a list by seat and plays its lowest legal card; remembers what it was sent."""

    systems = {}

    def __init__(self, name, bids, alert=False, wrong=None):
        self.name, self.bids, self.alert, self.wrong, self.seen = name, dict(bids), alert, wrong or {}, []

    def ask(self, endpoint, params):
        self.seen.append((endpoint, dict(params)))
        if endpoint in self.wrong and len(params.get("played", "")) == self.wrong.get("at", 0):
            return self.wrong[endpoint]
        if endpoint == "bid":
            n = len(params["ctx"]) // 8
            bid = self.bids.get(params["seat"], [])
            call = bid[n] if n < len(bid) else "--"
            return {"bid": call, "explanation": f"{params['seat']} shows {call}", "alert": self.alert}
        played = [params["played"][i:i + 2] for i in range(0, len(params.get("played", "")), 2)]
        if len(played) == 52 or params["ctx"] == "-" * 8:
            return {"boardOver": True}
        contract = wire.contract_from_calls(wire.parse_calls(params["ctx"]), 0)
        _, turn = wire.trick_seats([wire.parse_card(c) for c in played], (contract["declarer"] + 1) % 4, contract["trump"])
        hand = params["hand"] if "NESW"[turn] == params["seat"] else params["dummy"]
        left = [c for c in map(wire.card_name, wire.parse_hand(hand)) if c not in played]
        trick = played[len(played) // 4 * 4:]
        return {"card": ([c for c in left if trick and c[0] == trick[0][0]] or left)[-1]}


def table(bids, **south):
    a, b = Script("South", bids, **south), Script("Others", bids)
    return a, b, play_board(BOARD7, a, b, "IMP")


NORTH_4S = {"N": ["1S", "4S"], "S": ["2S"]}
SOUTH_4S = {"S": ["4S"]}
EAST_3N = {"E": ["3N"]}


def test_north_declares_south_is_not_asked_for_cards():
    south, others, r = table(NORTH_4S)
    assert (r.calls, r.declarer, r.role) == (CTX, "N", "dummy")
    assert [e for e, _ in south.seen] == ["bid"] * 2 + ["play"]          # two calls, then board over
    assert len(r.played) == 104 and r.ns_score == ns_score(CTX, 0, (True, False), r.tricks)


def test_dummys_cards_are_asked_of_declarer():
    south, others, r = table(SOUTH_4S)
    assert r.role == "declare"
    plays = [p for e, p in south.seen if e == "play"][:-1]
    assert len(plays) == 26 and all(p["hand"] == HANDS["S"] and p["dummy"] == HANDS["N"] for p in plays)
    assert not any(p["seat"] == "N" for e, p in others.seen if e == "play")


def test_south_defends():
    south, _, r = table(EAST_3N)
    assert r.role == "defend" and [e for e, _ in south.seen].count("lead") == 1


def test_passed_out():
    south, _, r = table({})
    assert (r.role, r.declarer, r.tricks, r.ns_score, r.played) == ("passed", None, None, 0, "")
    assert south.seen[-1][0] == "play" and "dummy" not in south.seen[-1][1]


def test_only_legal_information_is_sent():
    south, others, _ = table(SOUTH_4S)
    for endpoint, p in south.seen + others.seen:
        assert "deal" not in p and p["hand"] == HANDS[p["seat"]] and p["matchtype"] == "IMP"
        assert ("dummy" in p) == (endpoint == "play") and ("played" in p) == (endpoint == "play")


def test_meanings_are_the_opponents_only():
    a, b = Script("South", NORTH_4S), Script("Others", {**NORTH_4S, "E": ["1N"]}, alert=True)
    b.bids = {"N": ["1D"], "E": ["1S"]}
    a.bids = {}
    play_board(BOARD7, a, b, "IMP")
    south = a.seen[0][1]
    assert south["ctx"] == "1D1S" and json.loads(south["meanings"]) == ["", "* E shows 1S"]
    east = next(p for e, p in b.seen if p["seat"] == "E")
    assert json.loads(east["meanings"]) == ["* N shows 1D"]
    north = b.seen[0][1]
    assert "meanings" not in north


@pytest.mark.parametrize("wrong,word", [
    ({"bid": {"bid": "1C", "explanation": "x", "alert": False}}, "1C"), ({"bid": {"error": "no"}}, "bid")])
def test_illegal_call_names_the_robot(wrong, word):
    with pytest.raises(SeatFault, match="South.*S.*" + word):
        table(NORTH_4S, wrong=wrong)


@pytest.mark.parametrize("card", ["SA", "D4", "XX"])          # a revoke, not held, nonsense
def test_illegal_card_names_the_robot(card):
    # West leads a club against 4S by South; South then plays from dummy, who has clubs.
    with pytest.raises(SeatFault, match=f"South.*{card}"):
        table(SOUTH_4S, wrong={"play": {"card": card}, "at": 2})


def test_same_seed_same_deal():
    assert deal(1, 5) == deal(1, 5) != deal(2, 5)
    assert [(deal(1, n).dealer, deal(1, n).vul) for n in (1, 2, 4, 7, 16, 17)] == [
        (0, (False, False)), (1, (True, False)), (3, (True, True)), (2, (True, True)), (3, (False, True)),
        (0, (False, False))]


@pytest.fixture
def web():
    """A tiny robot server whose answers are a list of (status, body)."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.server.paths.append(self.path)
            status, body = self.server.root if self.path == "/" else self.server.replies.pop(0)
            if status == "drop":
                return self.connection.close()
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.paths, server.replies, server.root = [], [], (200, {"playsSystems": ["GIB-BBO"], "readsSystems": []})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.url = f"http://127.0.0.1:{server.server_port}"
    yield server
    server.shutdown()


def test_http_seat_waits_out_a_busy_server(web, monkeypatch):
    naps = []
    monkeypatch.setattr("contr52.sim.seats.time.sleep", naps.append)
    web.replies = [(503, {}), (429, {}), (503, {}), (503, {}), (503, {}), (200, {"bid": "1S"})]
    assert HttpSeat("x", web.url).ask("bid", {"ctx": "1S--"}) == {"bid": "1S"}
    assert naps == [1, 2, 4, 5, 5]


def test_http_seat_reports_the_servers_error_after_one_retry(web, monkeypatch):
    monkeypatch.setattr("contr52.sim.seats.time.sleep", lambda s: None)
    web.replies = [(400, {"error": "no such hand"})] * 2
    with pytest.raises(RuntimeError, match="no such hand"):
        HttpSeat("x", web.url).ask("bid", {})


def test_http_seat_retries_a_dropped_connection_once(web, monkeypatch):
    monkeypatch.setattr("contr52.sim.seats.time.sleep", lambda s: None)
    seat = HttpSeat("x", web.url)
    web.replies = [("drop", {}), (200, {"bid": "1S"})]
    assert seat.ask("bid", {}) == {"bid": "1S"}
    web.replies = [("drop", {})] * 2
    with pytest.raises(Unreachable, match="x at http"):
        seat.ask("bid", {})


def test_an_unreachable_robot_is_not_a_fault():
    class Gone(Script):
        def ask(self, endpoint, params):
            raise Unreachable("gone")

    with pytest.raises(Unreachable):
        play_board(BOARD7, Gone("South", {}), Script("Others", {}), "IMP")


def test_an_error_on_board_over_leaves_the_board_standing():
    class NoBoardOver(Script):
        def ask(self, endpoint, params):
            if len(params.get("played", "")) == 104 or params["ctx"] == "-" * 8:
                raise RuntimeError("400: no card to play")
            return super().ask(endpoint, params)

    for bids in (NORTH_4S, {}):
        south, others = NoBoardOver("South", bids), Script("Others", bids)
        assert play_board(BOARD7, south, others, "IMP") == table(bids)[2]
        with pytest.raises(SeatFault, match="no card to play"):
            play_board(BOARD7, south, others, "IMP", board_over_must_answer=True)


def test_http_seat_needs_the_dailys_system(web):
    web.root = (200, {"playsSystems": ["SAYC"]})
    with pytest.raises(RuntimeError, match="GIB-BBO"):
        HttpSeat("x", web.url)


def test_http_seat_sends_only_listed_systems(web):
    assert HttpSeat("x", web.url).systems == {"ourSystem": "GIB-BBO"}
