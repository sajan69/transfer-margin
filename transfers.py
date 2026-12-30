"""Directed GTFS rules for explicit stop pairs."""

import re

LABELS = {"0": "recommended", "1": "timed", "2": "minimum", "3": "prohibited"}


def import_rules(db, feed, rows):
    db.execute("""CREATE TABLE rules(
        src TEXT REFERENCES stops, dst TEXT REFERENCES stops,
        kind TEXT, minimum INTEGER, PRIMARY KEY(src,dst))""")
    if "transfers.txt" not in feed.namelist():
        return
    stations = {
        stop
        for stop, kind in rows(feed, "stops.txt", ["stop_id"], ["location_type"])
        if kind == "1"
    }
    records = rows(
        feed,
        "transfers.txt",
        ["from_stop_id", "to_stop_id", "transfer_type"],
        [
            "min_transfer_time",
            "from_route_id",
            "to_route_id",
            "from_trip_id",
            "to_trip_id",
        ],
    )
    for src, dst, kind, minimum, *scope in records:
        if any(scope) or src in stations or dst in stations or kind not in LABELS:
            raise ValueError("only direct stop rules of types 0–3 supported")
        if (minimum or kind == "2") and not re.fullmatch("[0-9]{1,9}", minimum):
            raise ValueError("invalid transfer minimum")
        db.execute(
            "INSERT INTO rules VALUES(?,?,?,?)",
            (src, dst, LABELS[kind], int(minimum or 0)),
        )


def rule(db, src, dst):
    return db.execute(
        "SELECT kind,minimum FROM rules WHERE src=? AND dst=?", (src, dst)
    ).fetchone() or ("unspecified", None)
