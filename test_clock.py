import shutil
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

from worker_clockplan import plan, write

NY = "America/New_York"
spring = date(2026, 3, 8)
fall = date(2026, 11, 1)


class Clock(unittest.TestCase):
    def test_gap(self):
        with self.assertRaises(ValueError):
            plan(NY, "02:30", spring, 1)
        self.assertEqual(
            plan(NY, "02:30", spring, 1, gap="skip")["calendar"][0][2], "skipped"
        )

    def test_fold(self):
        with self.assertRaises(ValueError):
            plan(NY, "01:30", fall, 1)
        for policy, expected in [
            ("first", ["30 5 * * *"]),
            ("second", ["30 6 * * *"]),
            ("both", ["30 5 * * *", "30 6 * * *"]),
        ]:
            self.assertEqual(plan(NY, "01:30", fall, 1, fold=policy)["crons"], expected)

    def test_half_hour_fold(self):
        a, b = plan("Australia/Lord_Howe", "01:45", date(2026, 4, 5), 1, fold="both")[
            "minutes"
        ]
        self.assertEqual(b - a, 30)

    def test_midnight(self):
        self.assertEqual(
            plan("Asia/Kathmandu", "00:00", spring, 1)["calendar"][0][-1],
            "2026-03-07T18:15:00Z",
        )

    def test_filter_local(self):
        self.assertEqual(
            plan("Pacific/Auckland", "01:00", fall, 7, ["mon"])["calendar"][0][-1],
            "2026-11-01T12:00:00Z",
        )

    def test_bounds(self):
        for bad in [0, 731]:
            with self.assertRaises(ValueError):
                plan(NY, "01:30", fall, bad)

    def test_bad_time(self):
        with self.assertRaises(ValueError):
            plan(NY, "26:40", fall, 1)

    def test_no_clobber(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(FileExistsError):
            write(plan(NY, "15:00", fall, 1), Path(d))

    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_real_guard(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "out"
            write(plan(NY, "09:00", date(2026, 3, 7), 2), path)
            subprocess.run(
                [
                    "node",
                    "--input-type=module",
                    "-e",
                    """
import {shouldRun} from './guard.mjs';
import assert from 'node:assert/strict';
for (const [date,hour,expected] of [[7,14,true],[7,13,false],[8,13,true],[8,14,false],[9,13,false],[6,14,false]]) {
  assert.equal(shouldRun(Date.UTC(2026,2,date,hour,0,30)),expected);
}
assert.equal(shouldRun(null),false);
""",
                ],
                cwd=path,
                check=True,
            )
