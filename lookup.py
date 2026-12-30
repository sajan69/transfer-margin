"""Find stop and route IDs without indexing stop times."""

import argparse
import csv
import json
import sqlite3
import zipfile
import zlib
from contextlib import closing
from pathlib import Path

from services import load


def search(db, kind, query):
    term = query.strip()
    if not 1 <= len(term) <= 120 or "\x00" in term:
        raise ValueError("enter 1–120 search characters")
    if kind == "stops":
        source = "SELECT id,name AS label FROM stops"
    elif kind == "routes":
        source = "SELECT id,trim(short || ' ' || long) AS label FROM routes"
    else:
        raise ValueError("choose stops or routes")
    matches = db.execute(
        f"""
        WITH catalog AS ({source})
        SELECT id,label FROM catalog
        WHERE instr(lower(id),lower(?1)) OR instr(lower(label),lower(?1))
        ORDER BY id=?1 DESC, lower(id)=lower(?1) DESC,
          lower(label)=lower(?1) DESC, instr(lower(label),lower(?1))=1 DESC,
          label COLLATE NOCASE,id LIMIT 21
    """,
        (term,),
    ).fetchall()
    return {
        "matches": [{"id": key, "label": label} for key, label in matches[:20]],
        "more": len(matches) > 20,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("kind", choices=["stops", "routes"])
    parser.add_argument("query")
    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            digest = load(db, args.archive, catalog_only=True)
            print(
                json.dumps(
                    {"sha256": digest, **search(db, args.kind, args.query)}, indent=2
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
        parser.error(str(exc))


if __name__ == "__main__":
    main()
