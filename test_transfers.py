import sqlite3
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from services import load
from transfers import rule


def fixture(path, rules=None):
    with ZipFile(path, "w") as z:
        z.writestr(
            "calendar_dates.txt",
            "service_id,date,exception_type\nS,20261230,1\nS,20261231,1\nB,20261230,1",
        )
        z.writestr(
            "stops.txt",
            "stop_id,stop_name,location_type\nA,City,0\nX,East,0\nY,West,0\nZ,Bay,0\nP,Station,1",
        )
        z.writestr("routes.txt", "route_id,route_short_name\nR,07\nQ,09")
        z.writestr("trips.txt", "trip_id,route_id,service_id\nI,R,S\nO,Q,S\nL,Q,B")
        z.writestr(
            "stop_times.txt",
            """trip_id,stop_id,stop_sequence,arrival_time,departure_time
I,A,1,23:40:00,23:40:00
I,X,2,23:58:00,23:58:00
O,Y,1,24:01:00,24:01:00
O,Z,2,24:15:00,24:15:00
L,Y,1,24:06:00,24:06:00
L,Z,2,24:20:00,24:20:00""",
        )
        if rules is not None:
            z.writestr(
                "transfers.txt",
                "from_stop_id,to_stop_id,transfer_type,min_transfer_time,to_route_id\n"
                + rules,
            )


class Transfers(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.zip"
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def build(self, rules=None):
        fixture(self.path, rules)
        load(self.db, self.path, include_rules=True)

    def test_directed(self):
        self.build("X,Y,2,240,\nY,X,3,,")
        self.assertEqual(rule(self.db, "X", "Y"), ("minimum", 240))
        self.assertEqual(rule(self.db, "Y", "X"), ("prohibited", 0))
        self.assertEqual(rule(self.db, "A", "Z"), ("unspecified", None))

    def test_rollback(self):
        for row in [
            "X,Y,2,,",
            "X,Y,2,-1,",
            "X,Y,3,,Q",
            "P,Y,3,,",
            "X,Y,4,,",
            "X,Y,0,,\nX,Y,3,,",
            "X,U,3,,",
        ]:
            with (
                self.subTest(row=row),
                self.assertRaises((ValueError, sqlite3.IntegrityError)),
            ):
                self.build(row)
            self.assertEqual(
                self.db.execute("SELECT name FROM sqlite_master").fetchall(), []
            )
