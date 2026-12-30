"""Fixed-time stop calls for a single service day."""

from margin import clock, seconds


def calls(records):
    for trip, stop, seq, arr, dep, pick, drop in records:
        if not seq.isascii() or not seq.isdecimal() or len(seq) > 10:
            raise ValueError("invalid stop sequence")
        if any(flag not in ("", "0", "1", "2", "3") for flag in (pick, drop)):
            raise ValueError("invalid pickup or drop-off type")
        arrival, departure = seconds(arr), seconds(dep)
        if departure < arrival:
            raise ValueError("departure before arrival")
        yield trip, int(seq), stop, arrival, departure, int(pick or 0), int(drop or 0)


def import_catalog(db, feed, rows):
    db.execute("CREATE TABLE stops(id TEXT PRIMARY KEY, name TEXT)")
    db.execute("CREATE TABLE routes(id TEXT PRIMARY KEY, short TEXT, long TEXT)")
    db.executemany(
        "INSERT INTO stops VALUES(?,?)",
        rows(feed, "stops.txt", ["stop_id", "stop_name"]),
    )
    db.executemany(
        "INSERT INTO routes VALUES(?,?,?)",
        rows(feed, "routes.txt", ["route_id"], ["route_short_name", "route_long_name"]),
    )


def import_calls(db, feed, rows):
    if "frequencies.txt" in feed.namelist():
        raise ValueError("frequency schedules not supported")
    import_catalog(db, feed, rows)
    db.execute("CREATE TABLE service_ids(id TEXT PRIMARY KEY)")
    db.execute(
        "INSERT INTO service_ids SELECT id FROM weekly UNION SELECT id FROM changes WHERE kind='1'"
    )
    db.execute("""CREATE TABLE trips(id TEXT PRIMARY KEY, route TEXT REFERENCES routes,
      service TEXT REFERENCES service_ids, headsign TEXT)""")
    db.execute("""CREATE TABLE calls(trip TEXT REFERENCES trips, seq INTEGER,
      stop TEXT REFERENCES stops, arrival INTEGER, departure INTEGER,
      pickup INTEGER, dropoff INTEGER, PRIMARY KEY(trip,seq)) WITHOUT ROWID""")
    db.executemany(
        "INSERT INTO trips VALUES(?,?,?,?)",
        rows(
            feed,
            "trips.txt",
            ["trip_id", "route_id", "service_id"],
            ["trip_headsign"],
            mib=64,
        ),
    )
    records = rows(
        feed,
        "stop_times.txt",
        ["trip_id", "stop_id", "stop_sequence", "arrival_time", "departure_time"],
        ["pickup_type", "drop_off_type"],
        mib=512,
    )
    db.executemany("INSERT INTO calls VALUES(?,?,?,?,?,?,?)", calls(records))
    if not db.execute("SELECT 1 FROM calls LIMIT 1").fetchone():
        raise ValueError("missing stop calls")
    db.execute("CREATE INDEX departures ON calls(stop,departure)")


def departures(db, service_ids, stop, route, *, destination=None):
    return _board(db, service_ids, stop, route, destination, arriving=False)


def arrivals(db, service_ids, stop, route, *, origin=None):
    return _board(db, service_ids, stop, route, origin, arriving=True)


def _board(db, service_ids, stop, route, other, *, arriving):
    # Only fixed SQL fragments vary. All feed and passenger values are bound.
    event, access, order, remote = (
        ("arrival", "dropoff", "<", "pickup")
        if arriving
        else ("departure", "pickup", ">", "dropoff")
    )
    db.execute("CREATE TEMP TABLE IF NOT EXISTS running(id TEXT PRIMARY KEY)")
    db.execute("DELETE FROM running")
    db.executemany("INSERT INTO running VALUES(?)", ((i,) for i in service_ids))
    result = db.execute(
        f"""
        SELECT c.{event},c.trip,t.headsign,s.name,r.short,r.long
        FROM calls c JOIN trips t ON c.trip=t.id JOIN running a ON t.service=a.id
        JOIN stops s ON s.id=c.stop JOIN routes r ON r.id=t.route
        WHERE c.stop=? AND t.route=? AND c.{access}=0
          AND EXISTS (SELECT 1 FROM calls n WHERE n.trip=c.trip AND n.seq{order}c.seq
            AND (? IS NULL OR (n.stop=? AND n.{remote}=0)))
        ORDER BY c.{event},c.trip,c.seq
    """,
        (stop, route, other, other),
    )
    return [
        dict(
            time=clock(at),
            trip=trip,
            headsign=head,
            stop=name,
            route=short or long or route,
        )
        for at, trip, head, name, short, long in result
    ]
