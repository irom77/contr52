import json

import pytest
from creole import server as wire
from helpers import HANDS

from contr52.engine import Engine
from contr52.robots import Bid, EngineUnavailable
from contr52.server import build, create_app

BID = "/bid?seat=S&dealer=N&vul=NS&ctx=1S--&hand=" + HANDS["S"]
LEAD = "/lead?seat=E&dealer=N&vul=NS&ctx=1S--2S--4S------&hand=" + HANDS["E"]
PLAY = f"/play?seat=W&dealer=N&vul=NS&ctx=1S--2S--4S------&hand={HANDS['W']}&dummy={HANDS['S']}&played="


class Broken:
    name = "Broken"

    def __init__(self, error=None, card=None):
        self.error, self.c = error, card

    def bid(self, p):
        raise self.error

    def card(self, p):
        if self.error:
            raise self.error
        return self.c


def client(robot):
    return create_app(Engine(robot)).test_client()


@pytest.fixture(scope="module")
def c(quick):
    return client(quick)


def test_bid(c):
    r = c.get(BID)
    assert r.status_code == 200 and r.json["bid"] == "2S"
    assert r.json["alert"] is False and r.json["explanation"]


def test_cards(c):
    assert c.get(LEAD).json["card"] in {"SJ", "S9", "HK", "HQ", "H9", "H8", "D8", "D7", "D6", "CJ", "C4", "C3", "C2"}
    assert c.get(PLAY + "HKH2").json["card"] in {"HT", "H5", "H3"}


@pytest.mark.parametrize("path", ["/", "/?eventType=daily&event=x&partner=Brill&opponents=Brill"])
def test_root_states_every_flag(c, path):
    j = c.get(path).json
    assert j["engine"] == "Contr52" and j["version"] and j["build"]
    assert "Creole" in j["description"]
    assert j["playsSystems"] == ["GIB-BBO"] and j["defaults"]["ourSystem"] == "GIB-BBO"
    assert set(j["defaults"]) == {"ourSystem", "theirSystem", "ourCarding", "theirCarding"}
    for flag in "players manualAlerts dummyProgress match cc carding samples readings".split():
        assert j[flag] is False


@pytest.mark.parametrize("path", ["/", "/bid", "/lead", "/play", "/nowhere", BID])
def test_cors_on_every_answer_errors_too(c, path):
    assert c.get(path).headers["Access-Control-Allow-Origin"] == "*"


@pytest.mark.parametrize("path", ["/bid", BID + "1", "/play?seat=Q"])
def test_malformed_is_400_with_error(c, path):
    r = c.get(path)
    assert r.status_code == 400 and r.json["error"] and "bid" not in r.json and "card" not in r.json


def test_board_over(c):
    r = c.get(PLAY + "".join(wire.card_name(x) for x in range(52)))
    assert r.status_code == 200 and r.json == {"boardOver": True}


def test_passed_out_board_over(c):
    r = c.get("/play?seat=S&dealer=N&vul=NS&ctx=--------&played=&hand=" + HANDS["S"])
    assert r.status_code == 200 and r.json == {"boardOver": True}


def test_engine_unavailable_is_503():
    r = client(Broken(EngineUnavailable("busy"))).get(BID)
    assert r.status_code == 503 and "busy" in r.json["error"]


def test_unexpected_error_is_500_without_a_card():
    r = client(Broken(ZeroDivisionError("oops"))).get(LEAD)
    assert r.status_code == 500 and r.json["error"] and "card" not in r.json


def test_illegal_choice_is_500():
    r = client(Broken(card=wire.parse_card("S6"))).get(PLAY + "HKH2")
    assert r.status_code == 500 and "S6" in r.json["error"] and "card" not in r.json


def test_each_request_is_logged(c, capsys):
    c.get(BID)
    line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert line["endpoint"] == "bid" and line["answer"]["bid"] == "2S" and line["ms"] >= 0 and line["status"] == 200


def test_an_image_states_the_commit_it_was_built_from(monkeypatch):
    monkeypatch.setenv("CONTR52_BUILD", "abc1234")
    assert build() == "abc1234"
    monkeypatch.setenv("CONTR52_BUILD", "")
    assert build() != ""
