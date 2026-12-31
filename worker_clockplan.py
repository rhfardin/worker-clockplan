"""Compile a finite local schedule into UTC cron triggers and a Worker guard."""

import argparse
import csv
import io
import json
import re
import shutil
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


__version__ = "0.3.0"


def plan(
    zone,
    at,
    start,
    days,
    weekdays=DAYS,
    gap="error",
    fold="error",
    *,
    also=(),
    exclude=(),
):
    if (
        type(days) is not int
        or not 1 <= days <= 730
        or not weekdays
        or len(set(weekdays)) != len(weekdays)
        or set(weekdays) - set(DAYS)
    ):
        raise ValueError("Choose 1–730 days and weekdays from " + ",".join(DAYS))
    times = [at, *also]
    if len(times) > 24 or len(times) != len(set(times)):
        raise ValueError("Choose up to 24 distinct times")
    if any(not re.fullmatch("[0-9]{2}:[0-9]{2}", t) for t in times):
        raise ValueError("Use HH:MM")
    if gap not in ("skip", "error") or fold not in ("first", "second", "both", "error"):
        raise ValueError("Unknown DST policy")
    tz = ZoneInfo(zone)
    clocks = [(t, time.fromisoformat(t)) for t in sorted(times)]
    excluded = set(exclude)
    end = start + timedelta(days=days)
    if any(not start <= d < end for d in excluded):
        raise ValueError("Exclusion outside plan window")
    rows = []
    minutes = set()
    crons = set()
    for offset in range(days):
        day = start + timedelta(days=offset)
        if DAYS[day.weekday()] not in weekdays:
            continue
        for wall, clock in clocks:
            if day in excluded:
                rows.append([day.isoformat(), wall, "excluded", ""])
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
                rows.append([day.isoformat(), wall, "skipped", ""])
            if len(choices) == 2 and fold == "error":
                raise ValueError(
                    f"{local} repeats. Choose --fold first, second or both."
                )
            for index, utc in enumerate(sorted(choices)):
                kind = ("first", "second")[index] if len(choices) > 1 else "normal"
                if len(choices) > 1 and fold not in ("both", kind):
                    continue
                if utc.second:
                    raise ValueError("Offset cannot be represented in whole minutes")
                minutes.add(int(utc.timestamp()) // 60)
                crons.add(f"{utc.minute} {utc.hour} * * *")
                rows.append(
                    [
                        day.isoformat(),
                        wall,
                        kind,
                        utc.isoformat().replace("+00:00", "Z"),
                    ]
                )
    return {
        "schema_version": 1,
        "also": sorted(times[1:]),
        "exclude": [d.isoformat() for d in sorted(excluded)],
        "days": days,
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


def artifacts(result):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(["local_date", "wall_time", "occurrence", "utc"])
    writer.writerows(result["calendar"])
    guard = """// Regenerate before the exclusive local end date {}
const schedule = {};
const minutes = new Set(schedule);
export function shouldRun(scheduledTime) {{
  return Number.isSafeInteger(scheduledTime) && minutes.has(Math.floor(scheduledTime / 60000));
}}
// First scheduled instant strictly after a timestamp in milliseconds.
export function nextRunAfter(timestamp) {{
  if (!Number.isSafeInteger(timestamp)) return null;
  let lo = 0, hi = schedule.length;
  while (lo < hi) {{
    const mid = (lo + hi) >>> 1;
    if (schedule[mid] * 60000 <= timestamp) lo = mid + 1;
    else hi = mid;
  }}
  return lo < schedule.length ? schedule[lo] * 60000 : null;
}}
""".format(result["end_exclusive"], json.dumps(result["minutes"]))
    return {
        "plan.json": json.dumps(result, indent=2) + "\n",
        "calendar.csv": buf.getvalue(),
        "guard.mjs": guard,
        "triggers.json": json.dumps({"triggers": {"crons": result["crons"]}}, indent=2)
        + "\n",
    }


def write(result, folder):
    files = artifacts(result)
    folder.mkdir(mode=0o700)
    try:
        for name, value in files.items():
            (folder / name).write_bytes(value.encode())
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def verify(folder):
    """Regenerate from the declared inputs, never import the generated module."""
    path = folder / "plan.json"
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8 * 1024**2:
        raise ValueError("Missing or oversized plan")
    spec = json.loads(path.read_bytes())
    try:
        if (
            spec["schema_version"] != 1
            or not isinstance(spec["zone"], str)
            or len(spec["zone"]) > 255
            or not isinstance(spec["weekdays"], list)
            or len(spec["weekdays"]) > 7
        ):
            raise ValueError
        if (
            any(not isinstance(spec[k], list) for k in ("also", "exclude"))
            or len(spec["also"]) > 23
            or len(spec["exclude"]) > 730
        ):
            raise ValueError
        result = plan(
            spec["zone"],
            spec["at"],
            date.fromisoformat(spec["start"]),
            spec["days"],
            spec["weekdays"],
            spec["gap"],
            spec["fold"],
            also=spec["also"],
            exclude=[date.fromisoformat(d) for d in spec["exclude"]],
        )
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        raise ValueError(
            "Cannot rebuild plan. Regenerate with version 0.2.0 or later."
        ) from err
    drift = []
    for name, expected in artifacts(result).items():
        f = folder / name
        if (
            f.is_symlink()
            or not f.is_file()
            or f.stat().st_size != len(expected.encode())
            or f.read_bytes() != expected.encode()
        ):
            drift.append(name)
    return result, drift


def summary(
    result, drift, as_of=None, warn_days=0, max_triggers=None, allow_empty=False
):
    issues = []
    if drift:
        issues.append("artifact_drift")
    if not result["minutes"] and not allow_empty:
        issues.append("empty_schedule")
    if max_triggers is not None and len(result["crons"]) > max_triggers:
        issues.append("trigger_budget")
    if as_of:
        remaining = (date.fromisoformat(result["end_exclusive"]) - as_of).days
        if remaining <= 0:
            issues.append("expired")
        elif remaining <= warn_days:
            issues.append("renew_soon")
    return {
        "schema_version": 1,
        "runs": len(result["minutes"]),
        "crons": result["crons"],
        "end_exclusive": result["end_exclusive"],
        "skipped": sum(row[2] == "skipped" for row in result["calendar"]),
        "excluded": sum(row[2] == "excluded" for row in result["calendar"]),
        "drift": drift,
        "issues": issues,
        "review": bool(issues),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--version", action="version", version=__version__)
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--out", type=Path, help="Write a new directory only if checks pass"
    )
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument("--verify", type=Path, help="Rebuild and compare a 0.2 plan")
    modes.add_argument("--demo", action="store_true")
    p.add_argument("zone", nargs="?")
    p.add_argument("at", nargs="?")
    p.add_argument("--also", action="append", help="Additional HH:MM, repeatable")
    p.add_argument(
        "--exclude",
        type=date.fromisoformat,
        action="append",
        help="Skip a local date, repeatable",
    )
    p.add_argument("--start", type=date.fromisoformat)
    p.add_argument("--days", type=int)
    p.add_argument("--weekdays", help="Comma-separated mon,tue,...")
    p.add_argument("--gap", choices=["error", "skip"])
    p.add_argument("--fold", choices=["error", "first", "second", "both"])
    p.add_argument("--max-triggers", type=int)
    p.add_argument("--allow-empty", action="store_true")
    p.add_argument(
        "--as-of", type=date.fromisoformat, help="Local date for expiry checks"
    )
    p.add_argument(
        "--warn-days", type=int, help="Flag plans ending within this many days"
    )
    p.add_argument(
        "--max-runs", type=int, help="Cap scheduled executions across the entire plan"
    )
    a = p.parse_args(argv)
    if a.max_runs is not None and a.max_runs < 0:
        p.error("Expected a nonnegative run budget")
    if a.warn_days is not None and (a.warn_days < 0 or not a.as_of):
        p.error("--warn-days requires --as-of and a nonnegative threshold")
    if a.max_triggers is not None and a.max_triggers < 1:
        p.error("Expected a positive trigger budget")
    drift = []
    try:
        if a.verify or a.demo:
            if any(
                x is not None
                for x in (
                    a.zone,
                    a.at,
                    a.also,
                    a.exclude,
                    a.start,
                    a.days,
                    a.weekdays,
                    a.gap,
                    a.fold,
                )
            ):
                p.error("Schedule inputs cannot override --verify or --demo")
            if a.verify:
                result, drift = verify(a.verify)
            else:
                result = plan(
                    "America/New_York", "09:00", date(2026, 3, 7), 3, also=["17:00"]
                )
        else:
            if not all((a.zone, a.at, a.start, a.days)):
                p.error("Supply ZONE HH:MM --start YYYY-MM-DD --days N")
            weekdays = DAYS if a.weekdays is None else a.weekdays.lower().split(",")
            if len(set(weekdays)) != len(weekdays) or len(set(a.exclude or [])) != len(
                a.exclude or []
            ):
                p.error("Duplicate weekday or exclusion")
            result = plan(
                a.zone,
                a.at,
                a.start,
                a.days,
                weekdays,
                a.gap or "error",
                a.fold or "error",
                also=a.also or [],
                exclude=a.exclude or [],
            )
        report = summary(
            result, drift, a.as_of, a.warn_days or 0, a.max_triggers, a.allow_empty
        )
        if a.max_runs is not None and report["runs"] > a.max_runs:
            report["issues"].append("run_budget")
            report["review"] = True
        if a.out and not report["review"]:
            write(result, a.out)
    except ZoneInfoNotFoundError:
        p.error("Unknown zone or missing IANA data. Install tzdata and check the name.")
    except (ValueError, OverflowError, OSError, RecursionError) as e:
        p.error(str(e))
    print(json.dumps(report, indent=2))
    return int(report["review"])


if __name__ == "__main__":
    sys.exit(main())
