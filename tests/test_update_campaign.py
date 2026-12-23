from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from update_campaign import create_run, update_campaign


class CampaignConcurrencyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.campaign = Path(temporary.name)
        self.index = self.campaign / "campaign.json"
        self.index.write_text("{}")

    def test_waiting_writer_merges_latest_index(self):
        lock = self.campaign / ".campaign.json.lock"
        lock.touch()

        def finish_first_write(_delay):
            self.index.write_text('{"objective": "first update"}')
            lock.unlink()

        with patch("update_campaign.time.sleep", side_effect=finish_first_write) as wait:
            update_campaign(self.campaign, {"campaign": {"status": "paused"}})

        wait.assert_called_once()
        self.assertEqual(json.loads(self.index.read_text()), {"objective": "first update", "status": "paused"})

    def test_parallel_processes_preserve_run_updates(self):
        def write(run):
            subprocess.run(
                [sys.executable, str(SCRIPTS / "update_campaign.py"), str(self.campaign)],
                input=json.dumps({"run": run}), text=True, check=True, timeout=10,
                stdout=subprocess.DEVNULL,
            )

        runs = [{"id": "r1", "outcome": "passed"}, {"id": "r1", "note": "verified"}, {"id": "r2"}]
        with ThreadPoolExecutor(max_workers=len(runs)) as pool:
            list(pool.map(write, runs))

        self.assertCountEqual(json.loads(self.index.read_text())["runs"], [
            {"id": "r1", "outcome": "passed", "note": "verified"}, {"id": "r2"},
        ])

    def test_id_collision_with_index_and_unpublished_run_in_other_variant(self):
        prefix = "20261219-101230-bugfix-"
        self.index.write_text(json.dumps({"status": "active", "runs": [{"id": prefix + "aaaa"}]}))
        (self.campaign / "variants/V001/runs" / (prefix + "bbbb")).mkdir(parents=True)
        (self.campaign / "variants/V002").mkdir()
        with patch("update_campaign.datetime") as clock, patch(
            "update_campaign.secrets.token_hex", side_effect=["aaaa", "bbbb", "cccc"]
        ):
            clock.now.return_value.astimezone.return_value = datetime.fromisoformat("2026-12-19T10:12:30-03:00")
            run = create_run(self.campaign, "V002", "bugfix")
        self.assertEqual(run["id"], prefix + "cccc")
        self.assertTrue(Path(run["run_directory"]).is_dir())

    def test_corrections_keep_old_ids_decisions_and_missing_times(self):
        original = {"id": "old", "variant_id": "V001", "result_path": "variants/V001/runs/old/result.md"}
        self.index.write_text(json.dumps({"runs": [original], "decisions": [{"run_ids": ["old"]}]}))
        update_campaign(self.campaign, {"run": {"id": "old", "note": "recovered"}})
        self.assertEqual(json.loads(self.index.read_text()), {
            "runs": [dict(original, note="recovered")], "decisions": [{"run_ids": ["old"]}],
        })
        with self.assertRaises(ValueError):
            update_campaign(self.campaign, {"run": {"id": "old", "variant_id": "V002"}})

    def test_partial_legacy_timestamp_is_untouched_by_note_update(self):
        original = {"id": "legacy", "created_at": "2026-11-01T09:30:00"}
        self.index.write_text(json.dumps({"runs": [original]}))
        update_campaign(self.campaign, {"run": {"id": "legacy", "note": "reviewed"}})
        self.assertEqual(json.loads(self.index.read_text())["runs"], [dict(original, note="reviewed")])


class RunTimingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.campaign = Path(temporary.name)
        self.index = self.campaign / "campaign.json"
        self.index.write_text('{"runs":[]}')
        self.run = {
            "id": "20261101-015959-test-0a1b", "variant_id": "V001",
            "result_path": "variants/V001/runs/20261101-015959-test-0a1b/result.md",
            "status": "pending", "created_at": "2026-11-01T01:59:59-04:00",
            "started_at": None, "finished_at": None,
        }

    def test_long_existing_directory_can_sync_and_still_checks_timestamps(self):
        run_id = "20261101-015959-" + "a" * 76 + "-0a1b"
        path = f"variants/V001/runs/{run_id}/result.md"
        (self.campaign / path).parent.mkdir(parents=True)
        (self.campaign / path).write_text("cancelled")
        run = dict(self.run, id=run_id, result_path=path, status="cancelled",
                   finished_at=self.run["created_at"])
        with self.assertRaises(ValueError):
            update_campaign(self.campaign, {"run": dict(run, result_path="wrong")})
        update_campaign(self.campaign, {"run": run, "decision": {"run_ids": [run_id]}})
        update_campaign(self.campaign, {"run": {"id": run_id, "note": "reviewed"}})
        self.assertEqual(json.loads(self.index.read_text()), {
            "runs": [dict(run, note="reviewed")], "decisions": [{"run_ids": [run_id]}],
        })
        with self.assertRaises(ValueError):
            update_campaign(self.campaign, {"run": {"id": run_id, "started_at": "2026-11-01T02:00:00-05:00"}})

    def test_dst_fallback_and_late_sync_preserve_event_times(self):
        update_campaign(self.campaign, {"run": self.run})
        run_id = self.run["id"]
        start = "2026-11-01T01:00:00-05:00"
        end = "2026-11-01T01:05:00-05:00"
        update_campaign(self.campaign, {"run": {"id": run_id, "status": "running", "started_at": start}})
        update_campaign(self.campaign, {"run": {"id": run_id, "status": "completed", "finished_at": end}})
        update_campaign(self.campaign, {"run": {"id": run_id, "note": "verified"}})
        self.assertEqual(json.loads(self.index.read_text())["runs"], [
            dict(self.run, status="completed", started_at=start, finished_at=end, note="verified")
        ])
        with self.assertRaises(ValueError):
            update_campaign(self.campaign, {"run": {"id": run_id, "finished_at": None}})

    def test_cancelled_before_start(self):
        run = dict(self.run, status="cancelled", finished_at=self.run["created_at"])
        update_campaign(self.campaign, {"run": run})
        self.assertEqual(json.loads(self.index.read_text())["runs"], [run])

    def test_interrupted_run_with_unknown_offset_is_not_reopened_by_delayed_update(self):
        run = dict(self.run, status="failed", created_at=None, note="Worker stopped before saving metadata")
        update_campaign(self.campaign, {"run": run})
        with self.assertRaises(ValueError):
            update_campaign(self.campaign, {"run": self.run})
        self.assertEqual(json.loads(self.index.read_text())["runs"], [run])

    def test_invalid_timing_or_path_never_published(self):
        for change in (
            {"created_at": "2026-11-01T01:59:59"},
            {"created_at": "2026-11-01T01:59:58-04:00"},
            {"status": "running", "started_at": "2026-11-01T01:00:00-04:00"},
            {"status": "completed"},
            {"status": "failed", "note": "  "},
            {"created_at": None},
            {"finished_at": self.run["created_at"]},
            {"variant_id": "V002"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                update_campaign(self.campaign, {"run": {**self.run, **change}})
        self.assertEqual(json.loads(self.index.read_text()), {"runs": []})


if __name__ == "__main__":
    unittest.main()
