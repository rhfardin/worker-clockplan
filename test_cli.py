"""Exercise the real entry point with a working directory outside the checkout."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import worker_clockplan as tool

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "examples"


class Command(unittest.TestCase):
    def test_run_budget(self):
        r = json.loads(self.generate("--max-runs", "2", code=1))
        self.assertIn("run_budget", r["issues"])
        self.assertFalse(self.out.exists())
        self.generate("--max-runs", "3")
        self.run_cli(1, "--verify", self.out, "--max-runs", "0")

    def test_negative_run_budget(self):
        self.run_cli(2, "--demo", "--max-runs", "-1")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cwd = Path(temp.name)
        self.out = self.cwd / "output"

    def run_cli(self, code, *args):
        r = subprocess.run(
            [sys.executable, str(ROOT / "worker_clockplan.py"), *args],
            cwd=self.cwd,
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(r.returncode, code, r.stderr)
        self.assertNotIn(b"Traceback", r.stderr)
        if code == 2:
            self.assertFalse(r.stdout)
            return r.stderr.decode()
        self.assertFalse(r.stderr)
        return r.stdout.decode()

    def test_version(self):
        self.assertEqual(self.run_cli(0, "--version").strip(), tool.__version__)
        self.assertIn(
            f'version = "{tool.__version__}"', (ROOT / "pyproject.toml").read_text()
        )

    def test_demo_is_offline_and_creates_nothing(self):
        result = json.loads(self.run_cli(0, "--demo"))
        self.assertFalse(result["review"])
        self.assertEqual(result["schema_version"], 1)
        self.assertFalse(list(self.cwd.iterdir()))

    def test_empty_command(self):
        self.run_cli(2)

    def test_conflicting_modes(self):
        self.run_cli(2, "--demo", "file")

    def generate(self, *args, code=0):
        return self.run_cli(
            code,
            "America/New_York",
            "09:00",
            "--start",
            "2026-03-07",
            "--days",
            "3",
            "--out",
            self.out,
            *args,
        )

    def test_roundtrip_and_corruption(self):
        self.generate("--also", "13:00", "--exclude", "2026-03-08")
        result = json.loads(self.run_cli(0, "--verify", self.out))
        self.assertEqual((result["runs"], result["excluded"]), (4, 2))
        (self.out / "calendar.csv").unlink()
        (self.out / "guard.mjs").write_text("throw new Error('must never execute')")
        (self.out / "triggers.json").write_text("{}")
        self.assertCountEqual(
            json.loads(self.run_cli(1, "--verify", self.out))["drift"],
            ["calendar.csv", "guard.mjs", "triggers.json"],
        )

    def test_invalid_plan(self):
        self.generate()
        for bad in ["[]", "null", "{", '{"zone":[]}', '{"zone":"UTC","weekdays":2}']:
            (self.out / "plan.json").write_text(bad)
            self.run_cli(2, "--verify", self.out)

    def test_renewal(self):
        self.generate()
        for day, issues in [(7, []), (8, ["renew_soon"]), (10, ["expired"])]:
            r = json.loads(
                self.run_cli(
                    int(bool(issues)),
                    "--verify",
                    self.out,
                    "--as-of",
                    f"2026-03-{day:02}",
                    "--warn-days",
                    "2",
                )
            )
            self.assertEqual(r["issues"], issues)

    def test_budget_prevents_write(self):
        self.assertIn("trigger_budget", self.generate("--max-triggers", "1", code=1))
        self.assertFalse(self.out.exists())

    def test_empty_prevents_write(self):
        self.assertIn("empty_schedule", self.generate("--weekdays", "wed", code=1))
        self.assertFalse(self.out.exists())
        self.generate("--weekdays", "wed", "--allow-empty")

    def test_dry_run(self):
        self.run_cli(
            0, "UTC", "00:00", "--start", "2028-02-29", "--days", "1", "--dry-run"
        )
        self.assertFalse(list(self.cwd.iterdir()))

    def test_invalid_options(self):
        for extra in [
            ("--also", "09:00"),
            ("--exclude", "2025-01-01"),
            ("--warn-days", "5"),
            ("--weekdays", "mon,mon"),
        ]:
            self.generate(*extra, code=2)
        self.assertFalse(self.out.exists())
