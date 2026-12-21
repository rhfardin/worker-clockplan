"""A deterministic large synthetic case for CI. Run from the project root."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from datetime import date

import worker_clockplan as clock

result = clock.plan(
    "America/New_York",
    "00:15",
    date(2026, 1, 1),
    730,
    also=[f"{i:02}:15" for i in range(1, 24)],
    gap="skip",
    fold="both",
)
assert len(result["minutes"]) == 17520
assert len(result["crons"]) == 24
assert len(result["calendar"]) == 17522
with tempfile.TemporaryDirectory() as d:
    folder = Path(d) / "full"
    clock.write(result, folder)
    assert clock.verify(folder) == (result, [])
print("17,520 runs verified across 730 days")
