import hashlib
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from audit import audit
from services import active, load
from timetable import arrivals, departures

TIMES = """trip_id,stop_id,stop_sequence,arrival_time,departure_time,pickup_type
T,01,1,23:59:00,24:01:00,
T,02,5,24:08:00,24:08:00,0
"""


class Board(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "feed.zip"
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def build(self, times=TIMES):
        with ZipFile(self.path, "w") as z:
            z.writestr(
                "calendar_dates.txt", "service_id,date,exception_type\nS,20261230,1"
            )
            z.writestr("stops.txt", "stop_id,stop_name\n01,City\n02,Bay")
            z.writestr("routes.txt", "route_id,route_short_name\nR,07")
            z.writestr(
                "trips.txt", "trip_id,route_id,service_id,trip_headsign\nT,R,S,Bay"
            )
            z.writestr("stop_times.txt", times)
        load(self.db, self.path, include_calls=True)

    def board(self, stop="01", route="R", day=30):
        return departures(self.db, active(self.db, date(2026, 12, day)), stop, route)

    def test_overnight_and_calendar(self):
        self.build()
        self.assertEqual(
            self.board(),
            [dict(time="24:01:00", trip="T", headsign="Bay", stop="City", route="07")],
        )
        self.assertEqual(self.board(day=31), [])
        self.assertEqual(self.board("02"), [])
        self.assertEqual(self.board(route="07"), [])

    def test_snapshot_audit(self):
        self.build()
        report = audit(self.path)
        self.assertEqual(
            report["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest()
        )
        self.assertEqual(
            report["rows"],
            dict(weekly=0, changes=1, stops=2, routes=1, trips=1, calls=2),
        )
        self.assertEqual(report["departures_after_service_midnight"], 2)

    def test_arrivals(self):
        self.build(TIMES.replace("24:08:00,0", "24:10:00,0"))
        self.assertEqual(arrivals(self.db, ["S"], "01", "R"), [])
        self.assertEqual(
            arrivals(self.db, ["S"], "02", "R", origin="01")[0]["time"], "24:08:00"
        )
        self.assertEqual(arrivals(self.db, ["S"], "02", "R", origin="02"), [])
        self.assertEqual(arrivals(self.db, [], "02", "R"), [])

    def test_restricted_destination(self):
        self.build(TIMES.replace("pickup_type", "drop_off_type"))
        self.db.execute("UPDATE calls SET dropoff=1 WHERE stop='02'")
        self.assertEqual(arrivals(self.db, ["S"], "02", "R"), [])
        self.assertEqual(departures(self.db, ["S"], "01", "R", destination="02"), [])

    def test_loop_direction(self):
        self.build(TIMES + "T,01,9,24:15:00,24:15:00,0\n")
        self.assertEqual(
            len(departures(self.db, ["S"], "01", "R", destination="02")), 1
        )
        self.assertEqual(
            arrivals(self.db, ["S"], "01", "R", origin="02")[0]["time"], "24:15:00"
        )
        self.db.execute("UPDATE calls SET pickup=2 WHERE stop='02'")
        self.assertEqual(arrivals(self.db, ["S"], "01", "R", origin="02"), [])

    def test_pickup(self):
        for flag in "123":
            self.build(TIMES.replace("24:01:00,", "24:01:00," + flag))
            self.assertEqual(self.board(), [])
            self.db.close()
            self.db = sqlite3.connect(":memory:")
            self.addCleanup(self.db.close)

    def test_optional_columns(self):
        self.build("\n".join(line.rsplit(",", 1)[0] for line in TIMES.splitlines()))
        self.assertEqual(len(self.board()), 1)

    def test_rollback(self):
        for old, new in (("02", "unknown"), (",5,", ",1,"), ("24:08:00", "25:60:00")):
            with self.assertRaises((sqlite3.IntegrityError, ValueError)):
                self.build(TIMES.replace(old, new))
            self.assertFalse(
                self.db.execute("SELECT name FROM sqlite_master").fetchall()
            )
