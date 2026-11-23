import argparse
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import stat
import sys
import time
import uuid


def require(condition, message):
    if not condition:
        raise ValueError(message)


@contextmanager
def campaign_file_lock(campaign, timeout=None):
    if timeout is not None:
        require(math.isfinite(timeout) and timeout >= 0, "Invalid lock timeout")
    lock = campaign / ".campaign.json.lock"
    deadline = None if timeout is None else time.monotonic() + timeout
    while True:
        try:
            descriptor = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            break
        except FileExistsError:
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError("Campaign lock busy; never remove it based on age alone")
            time.sleep(0.1)
    try:
        os.close(descriptor)
        yield
    finally:
        lock.unlink()


def merge_changes(document, payload):
    require(isinstance(document, dict) and isinstance(payload, dict), "Expected JSON objects")
    collections = {"variant": "variants", "run": "runs", "decision": "decisions"}
    for kind, change in payload.items():
        require(isinstance(change, dict), "Expected an object for " + kind)
        if kind == "campaign":
            require(not change.keys() & collections.values(), "Submit individual records instead of replacing collections")
            document.update(change)
            continue

        require(kind in collections, "Unknown update type: " + kind)
        records = document.setdefault(collections[kind], [])
        require(isinstance(records, list), "Expected a list for " + collections[kind])
        if kind == "decision":
            if change not in records:
                records.append(change)
            continue

        record_id = change.get("id")
        require(isinstance(record_id, str) and record_id, "Provide an id for " + kind)
        matches = [record for record in records if isinstance(record, dict) and record.get("id") == record_id]
        require(len(matches) <= 1, "Ambiguous record id: " + record_id)
        if matches:
            matches[0].update(change)
        else:
            records.append(change)


def publish(index, document, mode=None):
    temporary = index.with_name(".campaign-{}.tmp".format(uuid.uuid4().hex))
    stream = temporary.open("x", encoding="utf-8")
    try:
        with stream:
            if mode is not None:
                os.fchmod(stream.fileno(), mode)
            json.dump(document, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, index)
    finally:
        temporary.unlink(missing_ok=True)


def initialize_campaign(campaign, objective, timeout=None):
    campaign = Path(campaign).resolve(strict=True)
    index = campaign / "campaign.json"
    with campaign_file_lock(campaign, timeout):
        try:
            index.lstat()
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError("Campaign already exists; inspect it before reuse")
        template = Path(__file__).resolve().parents[1] / "templates" / "campaign.json"
        document = json.loads(template.read_text(encoding="utf-8"))
        document.update(campaign_id=campaign.name, objective=objective)
        publish(index, document)
    return True


def update_campaign(campaign, payload, timeout=None):
    campaign = Path(campaign).resolve(strict=True)
    index = campaign / "campaign.json"
    with campaign_file_lock(campaign, timeout):
        require(not index.is_symlink(), "campaign.json must not be a symlink")
        with index.open(encoding="utf-8") as stream:
            document = json.load(stream)
        before = json.dumps(document, ensure_ascii=False, allow_nan=False)
        merge_changes(document, payload)
        if json.dumps(document, ensure_ascii=False, allow_nan=False) == before:
            return False
        publish(index, document, stat.S_IMODE(index.stat().st_mode))
    return True


def main():
    parser = argparse.ArgumentParser(description="Serialize campaign.json writes using the shared .campaign.json.lock file")
    parser.add_argument("campaign", help="Existing Campaign directory or its .agent-artifacts link")
    parser.add_argument("--init", metavar="OBJECTIVE", help="Create the initial index instead of merging JSON from stdin")
    parser.add_argument("--lock-timeout", type=float, help="Optional lock wait in seconds (default: wait until released)")
    args = parser.parse_args()
    try:
        if args.init is not None:
            changed = initialize_campaign(args.campaign, args.init, args.lock_timeout)
        else:
            changed = update_campaign(args.campaign, json.load(sys.stdin), args.lock_timeout)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("Campaign index update not confirmed:", error, file=sys.stderr)
        return 1
    print("updated" if changed else "unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
