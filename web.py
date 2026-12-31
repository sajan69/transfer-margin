"""Single-user timetable viewer. Run with python web.py ARCHIVE."""

import argparse
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from jinja2 import select_autoescape

from connections import analyse
from lookup import search
from services import load

FIELDS = {
    "origin": "Start",
    "incoming": "First route",
    "alight": "Get off",
    "board": "Get on",
    "outgoing": "Second route",
    "end": "Finish",
}


def resolve(db, values):
    options = {}
    for key in FIELDS:
        kind = "routes" if key in ("incoming", "outgoing") else "stops"
        term = values[key]
        result = search(db, kind, term)
        matches = result["matches"]
        if not matches:
            raise ValueError(f"{FIELDS[key]}: no matches. Try a shorter name or an ID.")
        if matches[0]["id"] == term:
            continue
        if len(matches) == 1:
            values[key] = matches[0]["id"]
        else:
            options[key] = result
    return options


def create_app(db):
    app = Flask(__name__)
    app.jinja_env.autoescape = select_autoescape(["jinja", "html"])
    app.config.update(TRUSTED_HOSTS=["127.0.0.1"], MAX_CONTENT_LENGTH=8192)

    @app.after_request
    def protect(response):
        response.headers.update(
            {
                "Content-Security-Policy": "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            }
        )
        return response

    @app.route("/", methods=["GET", "POST"])
    def home():
        values = {"walk": "240", "after": "08:00:00"}
        options = {}
        report = error = None
        if request.method == "POST":
            values = request.form.to_dict()
            try:
                resolved = values.copy()
                options = resolve(db, resolved)
                if not options:
                    dates = [date.fromisoformat(values[k]) for k in ("first", "second")]
                    ids = [resolved[k] for k in FIELDS]
                    report = analyse(
                        db,
                        dates,
                        ids[:3],
                        ids[3:],
                        int(values["walk"]),
                        values["after"],
                    )
                    if values.get("action") == "download":
                        response = jsonify(report)
                        response.headers["Content-Disposition"] = (
                            "attachment; filename=connection.json"
                        )
                        return response
            except KeyError:
                error = "Complete all fields."
            except ValueError as exc:
                error = str(exc)
        return render_template(
            "board.jinja",
            fields=FIELDS,
            values=values,
            options=options,
            report=report,
            error=error,
        ), 400 if error else 200

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    with closing(sqlite3.connect(":memory:")) as db:
        load(db, args.archive, include_rules=True)
        create_app(db).run(
            host="127.0.0.1", port=8765, threaded=False, debug=False, use_reloader=False
        )
