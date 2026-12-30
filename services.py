"""Inspect active service IDs in a local timetable archive."""

import argparse
import csv
import hashlib
import io
import sqlite3
import zipfile
import zlib
from contextlib import closing
from datetime import date
from pathlib import Path

LIMIT = 96 * 1024**2
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def rows(feed, name, fields, optional=(), *, mib=16):
    if name not in feed.namelist():
        return
    info = feed.getinfo(name)
    if (
        info.file_size > mib * 1024**2
        or info.compress_type not in (0, 8)
        or info.flag_bits & 1
    ):
        raise ValueError("unsupported timetable member")
    with feed.open(info) as raw:
        reader = csv.reader(
            io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""), strict=True
        )
        header = next(reader, [])
        if len(set(header)) != len(header) or not set(fields) <= set(header):
            raise ValueError(f"{name}: invalid header")
        indexes = [header.index(field) for field in fields]
        indexes.extend(header.index(f) if f in header else None for f in optional)
        for number, row in enumerate(reader, 2):
            if (
                len(row) != len(header)
                or not row[indexes[0]].strip()
                or any("\0" in v for v in row)
            ):
                raise ValueError(f"{name}: invalid record {number}")
            yield [row[i] if i is not None else "" for i in indexes]


def day(value):
    if len(value) != 8 or not value.isascii() or not value.isdecimal():
        raise ValueError("expected YYYYMMDD")
    return date.fromisoformat(value).isoformat()


def load(db, path, *, include_calls=False, include_rules=False, catalog_only=False):
    """Load into a fresh connection. Roll back schema and data together."""
    with path.open("rb") as source:
        data = source.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("archive exceeds 96 MiB")
    digest = hashlib.sha256(data).hexdigest()
    with zipfile.ZipFile(io.BytesIO(data)) as feed, db:
        names = feed.namelist()
        if len(names) > 128 or len(names) != len(set(names)):
            raise ValueError("too many or duplicate archive entries")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN")
        db.execute("CREATE TABLE coverage(start TEXT, end TEXT)")
        for _, start, end in rows(
            feed,
            "feed_info.txt",
            ["feed_publisher_name"],
            ["feed_start_date", "feed_end_date"],
        ):
            if db.execute("SELECT 1 FROM coverage").fetchone():
                raise ValueError("multiple feed_info records")
            first, last = day(start) if start else None, day(end) if end else None
            if first and last and first > last:
                raise ValueError("reversed feed coverage")
            db.execute("INSERT INTO coverage VALUES (?,?)", (first, last))
        db.execute("CREATE TABLE snapshot(sha256 TEXT)")
        db.execute("INSERT INTO snapshot VALUES (?)", (digest,))
        db.execute(
            "CREATE TABLE weekly(id TEXT PRIMARY KEY, start TEXT, end TEXT, days TEXT)"
        )
        db.execute(
            "CREATE TABLE changes(id TEXT, day TEXT, kind TEXT, PRIMARY KEY(day,id))"
        )
        count = 0
        for key, start, end, *flags in rows(
            feed, "calendar.txt", ["service_id", "start_date", "end_date", *DAYS]
        ):
            if start > end or not set(flags) <= {"0", "1"}:
                raise ValueError("invalid weekly schedule")
            db.execute(
                "INSERT INTO weekly VALUES(?,?,?,?)",
                (key, day(start), day(end), "".join(flags)),
            )
            count += 1
        for key, when, kind in rows(
            feed, "calendar_dates.txt", ["service_id", "date", "exception_type"]
        ):
            if kind not in ("1", "2"):
                raise ValueError("invalid service exception")
            db.execute("INSERT INTO changes VALUES(?,?,?)", (key, day(when), kind))
            count += 1
        if not count:
            raise ValueError("missing calendar records")
        if catalog_only:
            if include_calls or include_rules:
                raise ValueError("catalog mode excludes stop calls")
            from timetable import import_catalog

            import_catalog(db, feed, rows)
        if include_calls or include_rules:
            from timetable import import_calls

            import_calls(db, feed, rows)
        if include_rules:
            from transfers import import_rules

            import_rules(db, feed, rows)
    return digest


def active(db, when):
    bounds = db.execute("SELECT start,end FROM coverage").fetchone()
    if bounds:
        first, last = bounds
        if (first and when.isoformat() < first) or (last and when.isoformat() > last):
            raise ValueError(
                f"{when} outside feed coverage: {first or '?'} to {last or '?'}"
            )
    return [
        row[0]
        for row in db.execute(
            """
        SELECT id FROM weekly WHERE :day BETWEEN start AND end
          AND substr(days,:weekday,1)='1'
        UNION SELECT id FROM changes WHERE day=:day AND kind='1'
        EXCEPT SELECT id FROM changes WHERE day=:day AND kind='2'
        ORDER BY id
    """,
            {"day": when.isoformat(), "weekday": when.isoweekday()},
        )
    ]


def main():
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("dates", nargs="+", type=date.fromisoformat)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--arrivals", nargs=2, metavar=("STOP", "ROUTE"))
    mode.add_argument("--board", nargs=2, metavar=("STOP", "ROUTE"))
    parser.add_argument("--origin")
    parser.add_argument("--destination")
    args = parser.parse_args()
    if args.origin is not None and not args.arrivals:
        parser.error("--origin requires --arrivals")
    if args.destination is not None and not args.board:
        parser.error("--destination requires --board")
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            digest = load(
                db, args.archive, include_calls=bool(args.board or args.arrivals)
            )
            if args.board or args.arrivals:
                from timetable import arrivals, departures

                if args.arrivals:
                    key, query, options = "arrivals", arrivals, {"origin": args.origin}
                else:
                    key, query, options = (
                        "departures",
                        departures,
                        {"destination": args.destination},
                    )

                print(
                    json.dumps(
                        {
                            "sha256": digest,
                            key: {
                                d.isoformat(): query(
                                    db,
                                    active(db, d),
                                    *(args.board or args.arrivals),
                                    **options,
                                )
                                for d in args.dates
                            },
                        }
                    )
                )
                return
            print(
                json.dumps(
                    {
                        "sha256": digest,
                        "services": {d.isoformat(): active(db, d) for d in args.dates},
                    }
                )
            )
    except (
        OSError,
        ValueError,
        sqlite3.Error,
        csv.Error,
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
        NotImplementedError,
    ) as exc:
        parser.error(f"cannot read timetable: {exc}")


if __name__ == "__main__":
    main()
