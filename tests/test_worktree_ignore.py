from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ensure_worktree_ignore.py"
RULES = [b"!/*/.agent-artifacts/", b"!/*/.agent-artifacts/**"]


class WorktreeIgnoreTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve() / "worktrees"
        self.root.mkdir()
        self.ignore = self.root / ".ignore"

    def cli(self, check=True):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.root)],
            check=check, capture_output=True, timeout=10,
        )

    def test_create_and_repeat(self):
        self.assertEqual(self.cli().stdout, b"updated\n")
        created = self.ignore.read_bytes()
        self.assertEqual(created.splitlines(), RULES)
        self.assertEqual(self.cli().stdout, b"unchanged\n")
        self.assertEqual(self.ignore.read_bytes(), created)

    def test_preserve_user_bytes_and_line_endings(self):
        original = b"# local\xff\r\nlogs/\r\n"
        self.ignore.write_bytes(original)
        self.cli()
        self.assertEqual(self.ignore.read_bytes(), original + b"\r\n".join(RULES) + b"\r\n")

    def test_append_only_missing_rule_after_unterminated_user_line(self):
        for existing, missing in (RULES, RULES[::-1]):
            with self.subTest(existing=existing):
                original = b"# user rules\n" + existing + b"\nbuild/"
                self.ignore.write_bytes(original)
                self.cli()
                updated = self.ignore.read_bytes()
                self.assertTrue(updated.startswith(original))
                self.assertEqual(updated.splitlines(), original.splitlines() + [missing])

    def test_reject_symlink_and_directory(self):
        target = self.root.parent / "other"
        target.write_bytes(b"unchanged")
        self.ignore.symlink_to(target)
        self.assertNotEqual(self.cli(check=False).returncode, 0)
        self.assertTrue(self.ignore.is_symlink())
        self.assertEqual(target.read_bytes(), b"unchanged")
        self.ignore.unlink()
        self.ignore.mkdir()
        self.assertNotEqual(self.cli(check=False).returncode, 0)
        self.assertTrue(self.ignore.is_dir())

    def test_reject_redirected_root_and_hard_link(self):
        target = self.root.with_name("elsewhere")
        self.root.rename(target)
        self.root.symlink_to(target, target_is_directory=True)
        self.assertNotEqual(self.cli(check=False).returncode, 0)
        self.assertFalse((target / ".ignore").exists())
        self.root.unlink()
        self.root.mkdir()
        original = target / "file"
        original.write_bytes(b"keep")
        os.link(original, self.ignore)
        self.assertNotEqual(self.cli(check=False).returncode, 0)
        self.assertEqual(original.read_bytes(), b"keep")

    def test_reject_worktrees_directory_in_checkout(self):
        (self.root.parent / ".git").write_text("gitdir: /example")
        self.assertNotEqual(self.cli(check=False).returncode, 0)
        self.assertFalse(self.ignore.exists())

    def test_concurrent_initialization(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            calls = [pool.submit(self.cli, check=False) for _ in range(6)]
            results = [call.result() for call in calls]
        self.assertEqual([r.stderr for r in results if r.returncode], [])
        self.assertEqual(sum(r.stdout == b"updated\n" for r in results), 1)
        self.assertEqual(self.ignore.read_bytes().splitlines(), RULES)


if __name__ == "__main__":
    unittest.main()
