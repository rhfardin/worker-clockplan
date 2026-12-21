# Worker Clockplan

Keep a scheduled Worker at 09:00 local time across clock changes. Generate UTC triggers, an exact-minute JavaScript guard and a calendar that a teammate can review before deployment.

[![Checks](https://github.com/rhfardin/worker-clockplan/actions/workflows/checks.yml/badge.svg)](https://github.com/rhfardin/worker-clockplan/actions/workflows/checks.yml) · [MIT](LICENSE) · Python 3.11+ · v0.1.0 developer preview

## Watch New York change offset

```sh
python3 worker_clockplan.py America/New_York 09:00 --start 2026-03-07 --days 3 --out output
cat output/calendar.csv
```

```text
local_date,wall_time,occurrence,utc
2026-03-07,09:00,normal,2026-03-07T14:00:00Z
2026-03-08,09:00,normal,2026-03-08T13:00:00Z
2026-03-09,09:00,normal,2026-03-09T13:00:00Z
```

[Cloudflare Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/) use UTC. [cron-fast](https://github.com/kbilkis/cron-fast) computes schedules with timezone support. This compiler generates a deployable pair of files and a review calendar for a specific date range.

1. Inspect `output/plan.json` for approved epoch minutes and `end_exclusive`. A plan with zero runs has no active dates.
2. Merge `output/triggers.json` into your Wrangler config, preserving other triggers. Here the Worker wakes at both 13:00 and 14:00 UTC every day.
3. Wire `output/guard.mjs` into your scheduled handler as in [examples/worker.mjs](examples/worker.mjs). Pass `event.scheduledTime` in milliseconds. Only the intended minute passes. The other invocation still consumes a trigger event.

**Regenerate and deploy both files before the exclusive end date** and whenever time-zone rules change. The sample dates are for replay. Choose a future start for deployment. After expiry the guard returns false. Handle retries idempotently in your application.

## Choose how ambiguous times behave

The default is to stop with exit 2 when a local time vanishes or repeats. Select `--gap skip` for a skipped calendar row and `--fold first`, `second` or `both` for repeated times. For example, compare the two occurrences of 01:30.

```sh
python3 worker_clockplan.py America/New_York 01:30 --start 2026-11-01 --days 1 --fold both --out repeated
```

Use `--weekdays mon,tue,wed,thu,fri` to filter by local day. Plans span 1–730 days and require a fresh output directory. Exit 0 writes the files. Exit 2 signals invalid input or a write failure. The generator needs IANA zone data available to Python's `zoneinfo`. Node.js 24 runs the JavaScript integration test, which skips when Node is unavailable.

## Install and test

Run the examples from the repository root. The Python code uses the standard library. To install the command in an active virtual environment and run the tests locally, use

```sh
python3 -m pip install .
worker-clockplan --help
python3 -m unittest -v
```

The installed command accepts the same arguments as `python3 worker_clockplan.py`. See the [implementation](worker_clockplan.py), [test data](examples/) and [contributor guide](CONTRIBUTING.md).
