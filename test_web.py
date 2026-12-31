import sqlite3
import tempfile
import unittest
from pathlib import Path

from services import load
from test_transfers import fixture
from web import create_app


class Viewer(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "feed.zip"
            fixture(path, "X,Y,2,240,")
            load(db, path, include_rules=True)
        self.client = create_app(db).test_client()
        self.url = "http://127.0.0.1:8765/"
        self.data = dict(
            origin="City",
            incoming="07",
            alight="East",
            board="West",
            outgoing="09",
            end="Bay",
            first="2026-12-30",
            second="2026-12-31",
            walk="120",
            after="23:58:00",
        )

    def test_compare_and_export(self):
        page = self.client.post(self.url, data=self.data)
        self.assertEqual(page.data.count(b"margin -60 s"), 2)
        self.assertEqual(page.data.count(b"24:06:00"), 1)
        export = self.client.post(self.url, data=dict(self.data, action="download"))
        self.assertEqual(export.json["inbound"], ["A", "R", "X"])
        self.assertIn("attachment", export.headers["Content-Disposition"])

    def test_partial_lookup_keeps_original_labels(self):
        page = self.client.post(self.url, data=dict(self.data, end="unknown"))
        self.assertEqual(page.status_code, 400)
        self.assertIn(b'value="City"', page.data)
        self.assertIn(b'value="07"', page.data)
        self.assertIn(b"Finish: no matches", page.data)

    def test_boundaries(self):
        self.assertEqual(self.client.get("http://example.org/").status_code, 400)
        page = self.client.post(self.url, data=dict(self.data, end="<script>"))
        self.assertEqual(page.status_code, 400)
        self.assertIn(b"&lt;script&gt;", page.data)
        self.assertNotIn(b"<script>", page.data)
        self.assertEqual(
            self.client.post(self.url, data={"end": "z" * 9000}).status_code, 413
        )
