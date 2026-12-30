import hashlib
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from services import active, load

WEEK = """service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date
001,1,0,1,0,0,0,0,20261228,20261230
"""
HEADER = "date,exception_type,service_id\n"


class Calendars(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sample.zip"
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def feed(self, changes, week=WEEK):
        with ZipFile(self.path, "w") as archive:
            if week:
                archive.writestr("calendar.txt", week)
            archive.writestr("calendar_dates.txt", "\ufeff" + HEADER + changes)
        return load(self.db, self.path)

    def test_service_dates(self):
        digest = self.feed('20261228,2,001\n20261229,1,"A,B"\n20261230,1,001\n')
        self.assertEqual(digest, hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(
            [active(self.db, date(2026, 12, d)) for d in (21, 28, 29, 30)],
            [[], [], ["A,B"], ["001"]],
        )
        self.assertEqual(active(self.db, date(2027, 1, 4)), [])

    def test_declared_coverage(self):
        with ZipFile(self.path, "w") as z:
            z.writestr("calendar.txt", WEEK)
            z.writestr(
                "feed_info.txt",
                "feed_publisher_name,feed_start_date,feed_end_date\nDemo,20261228,20261230",
            )
        load(self.db, self.path)
        for d in (28, 30):
            self.assertEqual(active(self.db, date(2026, 12, d)), ["001"])
        self.assertEqual(active(self.db, date(2026, 12, 29)), [])
        for d in (27, 31):
            with self.assertRaisesRegex(ValueError, "outside feed coverage"):
                active(self.db, date(2026, 12, d))

    def test_exception_only(self):
        self.feed("20261229,1,holiday\n", None)
        self.assertEqual(active(self.db, date(2026, 12, 29)), ["holiday"])
        self.assertEqual(active(self.db, date(2026, 12, 30)), [])

    def test_weekly_bounds(self):
        self.feed("")
        for d in (28, 30):
            self.assertEqual(active(self.db, date(2026, 12, d)), ["001"])
        self.assertEqual(active(self.db, date(2026, 12, 29)), [])

    def test_failed_import_leaves_no_tables(self):
        for changes in (
            "20260229,1,X",
            "20261229,3,X",
            "20261229,1",
            "20261229,1,X\n20261229,2,X",
        ):
            with self.assertRaises((ValueError, sqlite3.IntegrityError)):
                self.feed(changes)
            self.assertEqual(
                self.db.execute("SELECT name FROM sqlite_master").fetchall(), []
            )

    def test_limits_and_headers(self):
        with patch("services.LIMIT", 8), self.assertRaisesRegex(ValueError, "96 MiB"):
            self.feed("")
        with self.assertRaisesRegex(ValueError, "header"):
            self.feed("", WEEK.replace("monday", "sunday"))
        with self.assertRaisesRegex(ValueError, "missing"):
            self.feed("", None)
