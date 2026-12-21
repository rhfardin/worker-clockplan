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

    def test_samoa_skipped_day(self):
        r = plan("Pacific/Apia", "12:00", date(2011, 12, 29), 3, gap="skip")
        self.assertEqual([x[2] for x in r["calendar"]], ["normal", "skipped", "normal"])
        self.assertEqual(len(r["minutes"]), 2)

    def test_exclude_before_gap_resolution(self):
        result = plan(NY, "02:30", spring, 1, exclude=[spring])
        self.assertEqual(result["calendar"][0][2], "excluded")

    def test_overlapping_utc_triggers(self):
        r = plan(NY, "10:00", date(2026, 3, 7), 2, also=["09:00"])
        self.assertEqual(len(r["crons"]), 3)
        self.assertEqual(len(r["minutes"]), 4)
        self.assertEqual(r["calendar"][0][1], "09:00")

    def test_partial_write_cleanup(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "out"
            with (
                patch.object(Path, "write_bytes", side_effect=[1, OSError()]),
                self.assertRaises(OSError),
            ):
                write(plan("UTC", "00:00", fall, 1), out)
            self.assertFalse(out.exists())

    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_guard_against_independent_local_calendar_for_every_minute(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "out"
            write(
                plan(
                    NY,
                    "01:30",
                    date(2026, 1, 1),
                    365,
                    also=["18:15"],
                    exclude=[date(2026, 7, 2)],
                    fold="both",
                    gap="skip",
                ),
                folder,
            )
            subprocess.run(
                [
                    "node",
                    "--input-type=module",
                    "-e",
                    """
import {shouldRun,nextRunAfter} from './guard.mjs';
import assert from 'node:assert/strict';
const begin=Date.UTC(2026,0,1,5), end=Date.UTC(2027,0,1,5);
let next=nextRunAfter(begin-1);
for(let t=begin;t<end;t+=60000){
  const d=new Date(t),h=d.getHours(),m=d.getMinutes();
  const expected=((h===1 && m===30)||(h===18 && m===15)) && !(d.getMonth()===6&&d.getDate()===2);
  assert.equal(shouldRun(t+59999),expected);
  if(expected){assert.equal(next,t); next=nextRunAfter(t);}
}
assert.equal(next,null);
assert.equal(nextRunAfter(NaN),null);
assert.equal(shouldRun("1"),false);
""",
                ],
                cwd=folder,
                env={**__import__("os").environ, "TZ": NY},
                check=True,
                timeout=30,
            )
