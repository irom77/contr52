import threading

import pytest
from werkzeug.serving import make_server

from contr52.conformance import check
from contr52.engine import Engine
from contr52.server import create_app
from contr52.sim import specs
from contr52.sim.soak import soak


def serve(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


@pytest.fixture(scope="module")
def app(quick):
    return create_app(Engine(quick))


def test_our_server_passes_every_row(app):
    server, url = serve(app)
    rows = check(url, hands=60)
    server.shutdown()
    assert [r for r in rows if not r[1]] == [] and len(rows) >= 18


def test_a_missing_cors_header_fails_that_row_only(app):
    def without_cors(environ, start):
        return app.wsgi_app(environ, lambda status, headers, *a: start(
            status, [h for h in headers if h[0] != "Access-Control-Allow-Origin"], *a))

    server, url = serve(without_cors)
    rows = check(url, hands=60)
    server.shutdown()
    assert ["CORS" in r[0] for r in rows if not r[1]] == [True]


def test_a_server_refusing_long_requests_fails_that_row_only(app):
    def short_lines(environ, start):
        if len(environ["QUERY_STRING"]) > 4094:
            start("414 Too Long", [("Access-Control-Allow-Origin", "*")])
            return [b"<html>"]
        return app.wsgi_app(environ, start)

    server, url = serve(short_lines)
    rows = check(url, hands=60)
    server.shutdown()
    assert ["8,000" in r[0] for r in rows if not r[1]] == [True]


def test_soak_counts_boards_and_times():
    r = soak(range(1, 5), workers=2, south=specs.SeatSpec("quick"))
    assert r.boards == 4 and r.fault is None and len(r.ms) > 20


def test_soak_stops_at_the_first_fault():
    r = soak(range(1, 200), workers=2, south=specs.SeatSpec("faulty"))
    assert "Faulty" in r.fault and r.boards < 50
