import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import time
import uuid


PURPOSE = r"[a-z0-9]+(?:-[a-z0-9]+)*"
# Only directory allocation is length-limited. Older Runs may still need their first sync.
MAX_RUN_ID_LENGTH = 96
MAX_PURPOSE_LENGTH = MAX_RUN_ID_LENGTH - len("YYYYMMDD-HHMMSS-") - len("-ffff")
RUN_ID = re.compile(r"([0-9]{8}-[0-9]{6})-" + PURPOSE + r"-[0-9a-f]{4}")
RUN_TIMES = ("created_at", "started_at", "finished_at")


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


def read_index(index):
    require(not index.is_symlink(), "campaign.json must not be a symlink")
    with index.open(encoding="utf-8") as stream:
        return json.load(stream)


def valid_variant_id(value):
    return isinstance(value, str) and value not in ("", ".", "..") and Path(value).name == value


def create_run(campaign, variant_id, purpose, timeout=None):
    """Reserve a directory. The Worker publishes the result after the Run ends."""
    require(valid_variant_id(variant_id), "Expected a single Variant directory name")
    require(len(purpose) <= MAX_PURPOSE_LENGTH,
            f"Run directory names are limited to {MAX_RUN_ID_LENGTH} characters. "
            f"Shorten purpose from {len(purpose)} to at most {MAX_PURPOSE_LENGTH} characters.")
    require(re.fullmatch(PURPOSE, purpose), "Use lowercase letters, digits and hyphens for purpose")
    campaign = Path(campaign).resolve(strict=True)
    with campaign_file_lock(campaign, timeout):
        document = read_index(campaign / "campaign.json")
        require(document["status"] == "active", "Campaign is not active")
        variants = campaign / "variants"
        variant = variants / variant_id
        require(variant.resolve(strict=True) == variant and variant.is_dir(),
                "Expected a real Variant directory inside the Campaign")
        runs = variant / "runs"
        require(not runs.is_symlink(), "runs must not be a symlink")
        runs.mkdir(exist_ok=True)

        # A Run in another Variant may still be active and absent from the index.
        indexed = {run["id"] for run in document["runs"]}
        roots = [path / "runs" for path in variants.iterdir() if not path.is_symlink() and path.is_dir()]
        while True:
            now = datetime.now(timezone.utc).astimezone().replace(microsecond=0)
            run_id = f"{now:%Y%m%d-%H%M%S}-{purpose}-{secrets.token_hex(2)}"
            if run_id in indexed or any((root / run_id).exists() for root in roots):
                continue
            directory = runs / run_id
            try:
                directory.mkdir()
            except FileExistsError:
                continue
            return {
                "id": run_id, "variant_id": variant_id, "status": "pending",
                "created_at": now.isoformat(), "started_at": None, "finished_at": None,
                "run_directory": str(directory),
                "result_path": (directory / "result.md").relative_to(campaign).as_posix(),
            }


def check_run(previous, change):
    for field in ("variant_id", "result_path", *RUN_TIMES):
        if previous.get(field) is not None and field in change:
            require(change[field] == previous[field], "Cannot replace Run " + field)

    run = {**previous, **change}
    status = run.get("status")
    if previous.get("status") in ("completed", "failed", "cancelled"):
        require(status not in ("pending", "running"), "Cannot reopen a terminal Run")
    match = RUN_ID.fullmatch(run["id"])
    # Old IDs and partial historical records remain editable without migration.
    if previous and (not match or not all(key in previous for key in RUN_TIMES)):
        return
    if not match and not all(key in run for key in RUN_TIMES):
        return
    require(match, "Expected YYYYMMDD-HHMMSS-<purpose>-<random> for a new Run")
    require(valid_variant_id(run.get("variant_id")) and
            run.get("result_path") == f"variants/{run['variant_id']}/runs/{run['id']}/result.md",
            "Run ID, variant_id and result_path must agree")
    require(status in ("pending", "running", "completed", "failed", "cancelled"), "Unknown Run status")
    times = {}
    for key in RUN_TIMES:
        require(key in run, "Missing Run " + key)
        value = run[key]
        if value is None:
            times[key] = None
            continue
        require(isinstance(value, str), "Expected timestamp for " + key)
        stamp = datetime.fromisoformat(value)
        require(stamp.tzinfo is not None, "Missing UTC offset for " + key)
        times[key] = stamp
    if times["created_at"] is not None:
        require(times["created_at"].strftime("%Y%m%d-%H%M%S") == match[1],
                "Run ID prefix must match local created_at")
    known = [t for t in times.values() if t is not None]
    require(known == sorted(known), "Run timestamps are out of order")
    if status in ("pending", "running"):
        require(times["created_at"] is not None, "Active Run needs created_at")
        require(times["finished_at"] is None, "Active Run cannot have finished_at")
        require((times["started_at"] is None) == (status == "pending"), "Unexpected started_at for " + status)
    elif status == "completed":
        require(all(times.values()), "Completed Run needs creation, start and finish times")
    elif times["created_at"] is None or times["finished_at"] is None:
        require(isinstance(run.get("note"), str) and run["note"].strip(),
                "Unknown creation or finish time requires a recovery note")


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
        if kind == "run":
            check_run(matches[0] if matches else {}, change)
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
        document = read_index(index)
        before = json.dumps(document, ensure_ascii=False, allow_nan=False)
        merge_changes(document, payload)
        if json.dumps(document, ensure_ascii=False, allow_nan=False) == before:
            return False
        publish(index, document, stat.S_IMODE(index.stat().st_mode))
    return True


def main():
    parser = argparse.ArgumentParser(description="Create Run directories and serialize campaign.json writes")
    parser.add_argument("campaign", help="Existing Campaign directory or its .agent-artifacts link")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--init", metavar="OBJECTIVE", help="Create the initial index instead of merging JSON from stdin")
    actions.add_argument("--create-run", nargs=2, metavar=("VARIANT", "PURPOSE"),
                         help="Create a Run directory with a host-local timestamp and print its JSON metadata. "
                              f"Maximum {MAX_RUN_ID_LENGTH} characters for the name, {MAX_PURPOSE_LENGTH} for PURPOSE.")
    parser.add_argument("--lock-timeout", type=float, help="Optional lock wait in seconds (default: wait until released)")
    args = parser.parse_args()
    try:
        if args.init is not None:
            changed = initialize_campaign(args.campaign, args.init, args.lock_timeout)
        elif args.create_run:
            print(json.dumps(create_run(args.campaign, *args.create_run, timeout=args.lock_timeout)))
            return 0
        else:
            changed = update_campaign(args.campaign, json.load(sys.stdin), args.lock_timeout)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("Campaign operation not confirmed:", error, file=sys.stderr)
        return 1
    print("updated" if changed else "unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
