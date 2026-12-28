"""The nightly copy of the server's database (ops/aws/haanji_backup.py)."""
import importlib.util
import os
from pathlib import Path

from haanji.ledger import CallLedger

os.environ.setdefault("HAANJI_BACKUP_BUCKET", "test-bucket")            # read when the script starts; nothing is sent here
spec = importlib.util.spec_from_file_location("haanji_backup", Path(__file__).parents[1] / "ops/aws/haanji_backup.py")
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


def test_a_copy_taken_while_calls_are_written_opens_and_verifies(tmp_path):
    live = CallLedger(tmp_path / "live.sqlite")
    for i in range(20):
        live.append("turn", {"call_id": f"CALL-{i}", "caller": "hello"})
    rows = backup.copy_database(tmp_path / "live.sqlite", tmp_path / "copy.sqlite")
    live.append("turn", {"call_id": "CALL-LATER"})
    copy = CallLedger(tmp_path / "copy.sqlite")
    assert rows == 20 == len(copy.events()) and copy.verify() == (True, None)
