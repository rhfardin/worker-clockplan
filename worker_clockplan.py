"""Compile a finite local schedule into UTC cron triggers and a Worker guard."""

import argparse
import csv
import json
import re
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def plan(zone, at, start, days, weekdays=DAYS, gap="error", fold="error"):
    if not 1 <= days <= 730 or not weekdays or set(weekdays) - set(DAYS):
        raise ValueError("Choose 1–730 days and weekdays from " + ",".join(DAYS))
    if not re.fullmatch("[0-9]{2}:[0-9]{2}", at):
        raise ValueError("Use HH:MM")
    if gap not in ("skip", "error") or fold not in ("first", "second", "both", "error"):
        raise ValueError("Unknown DST policy")
    tz = ZoneInfo(zone)
    clock = time.fromisoformat(at)
    rows = []
    minutes = set()
    crons = set()
    for offset in range(days):
        day = start + timedelta(days=offset)
        if DAYS[day.weekday()] not in weekdays:
            continue
        local = datetime.combine(day, clock)
        choices = set()
        for occurrence in (0, 1):
            utc = local.replace(tzinfo=tz, fold=occurrence).astimezone(UTC)
            if utc.astimezone(tz).replace(tzinfo=None) == local:
                choices.add(utc)
        if not choices:
            if gap == "error":
                raise ValueError(
                    f"{local} does not exist. Choose --gap skip to omit it."
                )
            rows.append([day.isoformat(), at, "skipped", ""])
        if len(choices) == 2 and fold == "error":
            raise ValueError(f"{local} repeats. Choose --fold first, second or both.")
        for index, utc in enumerate(sorted(choices)):
            kind = ("first", "second")[index] if len(choices) > 1 else "normal"
            if len(choices) > 1 and fold not in ("both", kind):
                continue
            if utc.second:
                raise ValueError("Offset cannot be represented in whole minutes")
            minutes.add(int(utc.timestamp()) // 60)
            crons.add(f"{utc.minute} {utc.hour} * * *")
            rows.append(
                [day.isoformat(), at, kind, utc.isoformat().replace("+00:00", "Z")]
            )
    return {
        "zone": zone,
        "at": at,
        "start": start.isoformat(),
        "end_exclusive": (start + timedelta(days=days)).isoformat(),
        "weekdays": list(weekdays),
        "gap": gap,
        "fold": fold,
        "crons": sorted(crons),
        "minutes": sorted(minutes),
        "calendar": rows,
    }


def write(result, folder):
    folder.mkdir()
    (folder / "plan.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    with (folder / "calendar.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(["local_date", "wall_time", "occurrence", "utc"])
        writer.writerows(result["calendar"])
    (folder / "guard.mjs").write_text(
        "// Regenerate before the exclusive local end date "
        + result["end_exclusive"]
        + "\n"
        "const minutes = new Set(" + json.dumps(result["minutes"]) + ");\n"
        "export function shouldRun(scheduledTime) {\n"
        "  return Number.isSafeInteger(scheduledTime) && minutes.has(Math.floor(scheduledTime / 60000));\n"
        "}\n",
        encoding="utf8",
    )
    (folder / "triggers.json").write_text(
        json.dumps({"triggers": {"crons": result["crons"]}}, indent=2) + "\n",
        encoding="utf8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zone")
    parser.add_argument("at")
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--days", required=True, type=int)
    parser.add_argument(
        "--weekdays", default=",".join(DAYS), help="Comma-separated mon,tue,..."
    )
    parser.add_argument("--gap", choices=["error", "skip"], default="error")
    parser.add_argument(
        "--fold", choices=["error", "first", "second", "both"], default="error"
    )
    parser.add_argument("--out", required=True, type=Path)
    a = parser.parse_args()
    try:
        result = plan(
            a.zone, a.at, a.start, a.days, a.weekdays.lower().split(","), a.gap, a.fold
        )
        write(result, a.out)
    except (ZoneInfoNotFoundError, OSError, ValueError, OverflowError) as e:
        parser.error(str(e))
    print(
        json.dumps(
            {
                "runs": len(result["minutes"]),
                "crons": result["crons"],
                "end_exclusive": result["end_exclusive"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
