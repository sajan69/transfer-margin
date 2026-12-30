import sqlite3
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from lookup import search
from services import load


class Lookup(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "catalog.zip"
            with ZipFile(path, "w") as z:
                z.writestr(
                    "calendar_dates.txt", "service_id,date,exception_type\nS,20261231,1"
                )
                z.writestr(
                    "stops.txt",
                    "stop_id,stop_name\n01,Bay\n02,Bay\n03,50%_Road\nBay,North",
                )
                z.writestr(
                    "routes.txt",
                    "route_id,route_short_name,route_long_name\nR,07,Coastal",
                )
                z.writestr("stop_times.txt", "invalid")
            load(self.db, path, catalog_only=True)

    def test_exact_id_then_names(self):
        items = search(self.db, "stops", "Bay")["matches"]
        self.assertEqual([i["id"] for i in items], ["Bay", "01", "02"])
        for term in ["07", " COAST "]:
            self.assertEqual(
                search(self.db, "routes", term)["matches"],
                [{"id": "R", "label": "07 Coastal"}],
            )

    def test_literal_and_bounded(self):
        self.assertEqual(
            search(self.db, "stops", "%_")["matches"],
            [{"id": "03", "label": "50%_Road"}],
        )
        self.assertFalse(search(self.db, "stops", "' OR 1=1")["matches"])
        for term in ["  ", "x" * 121, "a\x00"]:
            with self.assertRaises(ValueError):
                search(self.db, "stops", term)

    def test_limit(self):
        self.db.executemany(
            "INSERT INTO stops VALUES(?,?)", [(str(i), "Central") for i in range(21)]
        )
        result = search(self.db, "stops", "central")
        self.assertEqual(len(result["matches"]), 20)
        self.assertTrue(result["more"])
