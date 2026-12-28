#!/usr/bin/env python3
"""Runs on the server itself, outside the HaanJi container, once a night (see haanji-backup.timer).

Copies the database and the recordings to a private bucket. Both are already encrypted by HaanJi with a key that is not in
the copy. SQLite's own backup is used, so calls go on while it runs and the copy is never half written. The server may add
a copy but not read, change or delete one; the bucket deletes each copy after seven days.
"""
import gzip
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone

BUCKET = os.environ["HAANJI_BACKUP_BUCKET"]
DATA = pathlib.Path(os.environ.get("HAANJI_DATA", "/var/lib/docker/volumes/haanji-ledger/_data"))


def copy_database(source: pathlib.Path, target: pathlib.Path) -> int:
    """A whole, checked copy. Returns the number of audit records in it."""
    src, dst = sqlite3.connect(f"file:{source}?mode=ro", uri=True), sqlite3.connect(target)
    try:
        src.backup(dst, pages=500, sleep=0.01)            # in small steps, so a call never waits for it
        if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("the copy is damaged")
        return dst.execute("SELECT count(*) FROM events").fetchone()[0]
    finally:
        src.close()
        dst.close()


def main() -> int:
    name = f"nightly/{datetime.now(timezone.utc):%Y-%m-%dT%H%M%S}"
    with tempfile.TemporaryDirectory(dir="/var/tmp") as d:
        folder = pathlib.Path(d)
        rows = copy_database(DATA / "haanji_ledger.sqlite", folder / "db")
        with open(folder / "db", "rb") as f, gzip.open(folder / "db.gz", "wb") as g:
            shutil.copyfileobj(f, g)
        with tarfile.open(folder / "rec.tar", "w") as t:
            if (DATA / "recordings").exists():
                t.add(DATA / "recordings", "recordings")
        for path, key in ((folder / "db.gz", "haanji_ledger.sqlite.gz"), (folder / "rec.tar", "recordings.tar")):
            subprocess.run(["aws", "s3", "cp", str(path), f"s3://{BUCKET}/{name}/{key}", "--only-show-errors"], check=True, timeout=900)
    print(f"{name}: {rows} audit records copied")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as err:                 # noqa: BLE001 - the reason only, never a record
        print(f"backup failed: {type(err).__name__}", file=sys.stderr)
        sys.exit(1)
