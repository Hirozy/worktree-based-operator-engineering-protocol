from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "update_campaign.py"


class RunCreationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.campaign = Path(temporary.name).resolve() / "campaign"
        self.variant = self.campaign / "variants" / "V001"
        self.variant.mkdir(parents=True)
        self.cli("--init", "Verify bugfix")

    def cli(self, *args, tz="UTC", data="", check=True):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.campaign), *args],
            env=dict(os.environ, TZ=tz), input=data, text=True,
            capture_output=True, timeout=10, check=check,
        )

    def create(self, variant, tz="UTC"):
        result = self.cli("--create-run", variant, "bugfix-check", tz=tz)
        return json.loads(result.stdout)

    def test_local_creation_time_and_paths(self):
        for zone, offset in (("Asia/Kathmandu", "+05:45"), ("America/Phoenix", "-07:00")):
            with self.subTest(zone=zone):
                before = datetime.now(timezone.utc).replace(microsecond=0)
                run = self.create("V001", zone)
                created = datetime.fromisoformat(run["created_at"])
                self.assertTrue(before <= created <= datetime.now(timezone.utc))
                self.assertEqual(run["created_at"], created.isoformat(timespec="seconds"))
                self.assertTrue(run["created_at"].endswith(offset))
                self.assertRegex(run["id"], created.strftime(r"^%Y%m%d-%H%M%S-bugfix-check-[0-9a-f]{4}$"))
                self.assertEqual(run["variant_id"], "V001")
                self.assertIsNone(run["started_at"])
                self.assertIsNone(run["finished_at"])
                directory = self.variant / "runs" / run["id"]
                self.assertEqual(Path(run["run_directory"]), directory)
                self.assertEqual(run["result_path"], "variants/V001/runs/" + run["id"] + "/result.md")
                self.assertEqual(list(directory.iterdir()), [])

    def test_concurrent_creation_leaves_index_untouched(self):
        self.variant.with_name("V002").mkdir()
        index = self.campaign / "campaign.json"
        before = index.read_bytes()
        variants = ["V001", "V002"] * 3
        with ThreadPoolExecutor(max_workers=len(variants)) as pool:
            runs = list(pool.map(self.create, variants))
        self.assertEqual(len({run["id"] for run in runs}), len(variants))
        for variant, run in zip(variants, runs):
            self.assertTrue((self.campaign / "variants" / variant / "runs" / run["id"]).is_dir())
        self.assertEqual(index.read_bytes(), before)

    def test_directory_name_at_limit_preserves_full_purpose(self):
        purpose = "verify-" + "a" * 68
        run = json.loads(self.cli("--create-run", "V001", purpose).stdout)
        self.assertEqual(len(run["id"]), 96)
        self.assertIn(f"-{purpose}-", run["id"])
        self.assertTrue((self.variant / "runs" / run["id"]).is_dir())
        self.assertEqual(run["result_path"], f"variants/V001/runs/{run['id']}/result.md")

    def test_overlong_purpose_rejected_before_allocating_directory(self):
        index = self.campaign / "campaign.json"
        before = index.read_bytes()
        result = self.cli("--create-run", "V001", "verify-" + "a" * 69, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("96 characters", result.stderr)
        self.assertIn("75 characters", result.stderr)
        self.assertEqual(list(self.variant.iterdir()), [])
        self.assertEqual(index.read_bytes(), before)

    def test_rejects_traversal_and_symlink_escape(self):
        outside = self.campaign.parent / "outside"
        outside.mkdir()
        for variant, purpose in (("../../outside", "test"), ("V001", "../test")):
            self.assertNotEqual(self.cli("--create-run", variant, purpose, check=False).returncode, 0)
        self.variant.with_name("V002").symlink_to(outside, target_is_directory=True)
        self.assertNotEqual(self.cli("--create-run", "V002", "test", check=False).returncode, 0)
        self.assertEqual(list(outside.iterdir()), [])

    def test_paused_campaign_rejects_new_runs(self):
        self.cli(data='{"campaign":{"status":"paused"}}')
        self.assertNotEqual(self.cli("--create-run", "V001", "test", check=False).returncode, 0)
        self.assertEqual(list(self.variant.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
