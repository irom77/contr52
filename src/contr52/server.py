"""The Seat Robot API over HTTP."""

import json
import logging
import os
import subprocess
import time

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from contr52 import ROOT, __version__
from contr52.engine import Engine
from contr52.position import NAMES, SYSTEM, SYSTEMS, BadRequest
from contr52.robots import CreoleRobot, EngineUnavailable

FLAGS = "players manualAlerts dummyProgress match cc carding samples readings".split()
log = logging.getLogger("contr52")


def build() -> str:
    """The commit that is running; an image has no git and is told when it is built."""
    if told := os.environ.get("CONTR52_BUILD"):
        return told
    try:
        return subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def create_app(engine: Engine) -> Flask:
    app = Flask(__name__)
    about = {
        "engine": "Contr52", "version": __version__, "build": build(),
        "description": "Built on Creole by Henning Sperr (https://github.com/hsperr/creole)",
        "playsSystems": SYSTEMS, "readsSystems": SYSTEMS, "cardings": SYSTEMS,
        "defaults": {name: SYSTEM for name in NAMES},
        **{flag: False for flag in FLAGS},
    }

    @app.after_request
    def allow_the_site(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return jsonify(error=exc.description), exc.code

    @app.get("/")
    def root():
        return jsonify(about)

    def respond(endpoint: str):
        start, params = time.perf_counter(), request.args.to_dict()
        try:
            answer, status = engine.answer(endpoint, params), 200
        except BadRequest as exc:
            answer, status = {"error": str(exc)}, 400
        except EngineUnavailable as exc:
            answer, status = {"error": f"not available now: {exc}"}, 503
        except Exception as exc:
            log.exception("%s failed", endpoint)
            answer, status = {"error": f"{type(exc).__name__}: {exc}"}, 500
        ms = round(1000 * (time.perf_counter() - start))
        print(json.dumps({"endpoint": endpoint, "status": status, "ms": ms, "params": params, "answer": answer}),
              flush=True)
        return jsonify(answer), status

    for endpoint in ("bid", "lead", "play"):
        app.add_url_rule(f"/{endpoint}", endpoint, lambda endpoint=endpoint: respond(endpoint))
    return app


def make_app() -> Flask:
    return create_app(Engine(CreoleRobot()))
