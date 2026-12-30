"""Measure one local snapshot import, then inspect its SQL projection."""

import argparse
import csv
import json
import platform
import sqlite3
import zipfile
import zlib
from contextlib import closing
from pathlib import Path
from time import perf_counter_ns

from services import load


def audit(path):
    with closing(sqlite3.connect(":memory:")) as db:
        start = perf_counter_ns()
        digest = load(db, path, include_calls=True)
        elapsed = perf_counter_ns() - start
        counts = {
            table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for table in ("weekly", "changes", "stops", "routes", "trips", "calls")
        }
        overnight = db.execute(
            "SELECT count(*) FROM calls WHERE departure >= 86400"
        ).fetchone()[0]
        return {
            "sha256": digest,
            "rows": counts,
            "departures_after_service_midnight": overnight,
            "import_ns": elapsed,
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
            "system": platform.system(),
            "machine": platform.machine(),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.archive), indent=2))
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
        parser.error(f"cannot audit timetable: {exc}")
