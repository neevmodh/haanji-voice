#!/usr/bin/env python3
"""Runs on the server itself, outside the HaanJi container, once a minute (see haanji-watch.timer).

1. Sends counts and milliseconds to CloudWatch. No call id and no caller words. If HaanJi stops, the "Up" number stops,
   and the alarm fires on the missing number.
2. Copies new audit records, still encrypted, to a bucket with Object Lock, with a signature from a KMS key.

The HaanJi container has no AWS access of its own. Only this script can write the copy or ask for a signature, so a
break-in through the web app cannot change either.
"""
import base64
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

BUCKET, KEY = os.environ["HAANJI_AUDIT_BUCKET"], os.environ["HAANJI_AUDIT_KEY"]
STATE = pathlib.Path(os.environ.get("HAANJI_WATCH_STATE", "/var/lib/haanji-watch/last_seq"))
UNITS = {"FirstAudioP95Ms": "Milliseconds", "EngineP95Ms": "Milliseconds"}


def haanji(*args: str) -> str:
    return subprocess.run(["docker", "exec", "haanji", "haanji", *args], check=True, capture_output=True, text=True, timeout=45).stdout


def aws(*args: str) -> str:
    return subprocess.run(["aws", *args], check=True, capture_output=True, text=True, timeout=45).stdout


def send_numbers() -> None:
    numbers = json.loads(haanji("numbers", "--minutes", "1"))
    data = [{"MetricName": k, "Value": v, "Unit": UNITS.get(k, "Count")} for k, v in numbers.items()]
    aws("cloudwatch", "put-metric-data", "--namespace", "HaanJi", "--metric-data", json.dumps(data))


def copy_audit() -> int:
    after = int(STATE.read_text()) if STATE.exists() else 0
    lines = haanji("audit-export", "--after", str(after))
    if not lines.strip():
        return 0
    records = [json.loads(x) for x in lines.splitlines()]
    first, last = records[0]["seq"], records[-1]["seq"]
    name = f"audit/{datetime.now(timezone.utc):%Y/%m/%d}/{first:09d}-{last:09d}.jsonl"
    with tempfile.TemporaryDirectory() as d:
        body, digest, sig = (pathlib.Path(d) / x for x in ("body", "digest", "sig"))
        body.write_bytes(lines.encode())
        digest.write_bytes(hashlib.sha256(lines.encode()).digest())
        out = aws("kms", "sign", "--key-id", KEY, "--message", f"fileb://{digest}", "--message-type", "DIGEST",
                  "--signing-algorithm", "ECDSA_SHA_256", "--query", "Signature", "--output", "text")
        sig.write_bytes(base64.b64decode(out.strip()))
        # the signature goes first: a copy without one would look like a gap
        for key, path in ((name + ".sig", sig), (name, body)):
            aws("s3api", "put-object", "--bucket", BUCKET, "--key", key, "--body", str(path))
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(str(last))
    return len(records)


failed = 0
for step in (send_numbers, copy_audit):
    try:
        step()
    except subprocess.CalledProcessError as err:       # say which command, never its output: it may hold records
        print(f"{step.__name__}: {' '.join(err.cmd[:4])} failed with {err.returncode}: {(err.stderr or '')[-200:].strip()}", file=sys.stderr)
        failed = 1
    except Exception as err:                           # noqa: BLE001 - the other step must still run
        print(f"{step.__name__}: {type(err).__name__}", file=sys.stderr)
        failed = 1
sys.exit(failed)
