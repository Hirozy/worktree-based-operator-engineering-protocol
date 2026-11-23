from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from update_campaign import update_campaign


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


if __name__ == "__main__":
    unittest.main()
