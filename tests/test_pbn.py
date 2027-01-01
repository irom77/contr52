import zipfile
from pathlib import Path

import pytest
from creole import server as wire

from contr52.data.pbn import Reader, brill_calls

FILE = Path(__file__).parent / "data/two-boards.pbn"


@pytest.fixture
def reader():
    return Reader(FILE)


@pytest.fixture
def records(reader):
    return {r.entrant: r for r in reader}


def test_both_spellings_give_the_same_calls(records):
    assert records["Robo"].calls == tuple(wire.parse_calls("1S--2S--4S------"))
    assert records["Brill"].calls == tuple(wire.parse_calls("1S--2S--3N------"))


def test_both_ways_to_write_the_vulnerability(records):
    assert records["Robo"].vul == records["Brill"].vul == (True, False)
    assert records["Passer"].vul == (False, False)


def test_the_rest_of_a_record(records):
    r = records["Robo"]
    assert (r.date, r.board, r.system, r.dealer, r.tricks) == ("2026-12-20", 1, "BBOGib", 0, 10)
    assert r.hands[2] == tuple(wire.parse_hand("T73.762.A54.Q985"))
    assert r.played == tuple(wire.parse_card(c) for c in ("HK", "H2", "H3", "HA"))
    assert r.ns_score == 620 and records["Brill"].ns_score == 600
    assert records["Passer"].ns_score == 0 and records["Passer"].tricks is None


def test_unusable_boards_are_counted(reader):
    assert [r.entrant for r in reader] == ["Robo", "Brill", "Passer"]
    assert reader.skipped == {"no result": 1, "auction": 1}


def test_daily_files_in_a_zip_name_their_event(tmp_path):
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.write(FILE, "daily-mp-strongest-hand-2026-12-20-field.pbn")
        z.writestr("readme.txt", "no")
    assert {r.kind for r in Reader(tmp_path / "x.zip")} == {"mp-strongest-hand"}


def test_only_brill_calls_and_each_position_once(records):
    got = list(brill_calls(records.values(), "BBOGib"))
    south = [p for p, _ in got if p.seat == 2]
    # Robo's South calls are not Brill's. Brill's own: 2S after 1S--, Pass after 3N.
    assert [len(p.calls) for p in south] == [2, 6]
    # N, E, W at 1S, --, --, then after 2S: North's two different answers come from one position: the first counts.
    assert len({(p.seat, p.vul, p.calls) for p, _ in got}) == len(got)
    north = [(p, c) for p, c in got if p.seat == 0 and len(p.calls) == 4]
    assert len(north) == 1 and north[0][1] == wire.parse_call("4S")
    assert all(p.hand == records["Robo"].hands[p.seat] and p.dummy is None and p.played == () for p, _ in got)


def test_other_systems_and_short_events_are_left_out(records):
    assert not list(brill_calls(records.values(), "Brill"))


def test_the_large_archive_names_the_system_by_file(tmp_path):
    text = FILE.read_text().replace('[BiddingSystem "BBOGib"]\n', "")
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        for name in ("training_output.pbn", "BBOGib_training_output.pbn", "BBOGib_output.pbn"):
            z.writestr(name, text)
    assert {r.system for r in Reader(tmp_path / "x.zip", "training_output.pbn")} == {"Brill"}
    only = Reader(tmp_path / "x.zip", "BBOGib_training_output.pbn")
    assert {r.system for r in only} == {"BBOGib"} and len(list(only)) == 3


def test_south_is_brill_in_the_large_archive(tmp_path):
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.writestr("BBOGib_training_output.pbn", FILE.read_text().replace('[South "Robo"]', '[South "BBOGib"]'))
    record = next(iter(Reader(tmp_path / "x.zip", "BBOGib_training_output.pbn")))
    assert {p.seat for p, _ in brill_calls([record])} == {0, 1, 2, 3}
