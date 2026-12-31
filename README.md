# Worker Clockplan

Keep a scheduled Worker at 09:00 local time across clock changes. Generate UTC triggers, an exact-minute JavaScript guard and a calendar that a teammate can review before deployment.

[![Checks](https://github.com/rhfardin/worker-clockplan/actions/workflows/checks.yml/badge.svg)](https://github.com/rhfardin/worker-clockplan/actions/workflows/checks.yml) · [MIT](LICENSE) · Python 3.11+ · [v0.3.0](https://github.com/rhfardin/worker-clockplan/releases/tag/v0.3.0)

## Try it in under a minute

Download [`worker-clockplan.pyz`](https://github.com/rhfardin/worker-clockplan/releases/download/v0.3.0/worker-clockplan.pyz) and run the built-in synthetic example with Python 3.11 or later. The demo reads no customer files and writes no output files.

```sh
python3 worker-clockplan.pyz --demo
python3 worker-clockplan.pyz --help
```

The [release](https://github.com/rhfardin/worker-clockplan/releases/tag/v0.3.0) also includes a wheel, source archive and `SHA256SUMS`. Compare the download with the matching digest before running. The examples below use a source checkout. Replace `python3 worker_clockplan.py` with `python3 worker-clockplan.pyz` to use the archive with your own files.

On machines without an IANA database, run `python3 -m pip install tzdata` first.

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

## Check a deployment before it goes live

A weekday reminder should run at 09:00 and 17:00 in New York, except for a holiday. Compile the plan, then run a separate check against the generated files.

```sh
python3 worker_clockplan.py America/New_York 09:00 --also 17:00 \
  --weekdays mon,tue,wed,thu,fri --exclude 2027-05-31 \
  --start 2027-01-01 --days 365 --max-triggers 4 --out schedule
python3 worker_clockplan.py --verify schedule --as-of 2027-12-01 --warn-days 14 --max-triggers 4
```

The check passes on December 1. On December 20 it returns `renew_soon`. Supply today's **local date** on each CI run. Without `--as-of` no expiry check runs. `--max-triggers` counts the distinct cron entries in this plan only. Account for any other triggers separately.

- Use `--dry-run` instead of `--out` for a summary without writing. Add up to 24 distinct wall times in total and repeat `--exclude` for more dates. Exclusions are local, must be inside the window and take precedence over resolving a gap or fold on selected weekdays.
- Exit 1 blocks output on drift, renewal warnings, expiry, trigger budget overflow or an empty schedule. Use `--allow-empty` only for an intentional pause. Exit 2 covers invalid inputs or an unreadable plan.
- `--verify` regenerates all four files from `plan.json` using the current zone database. It compares bytes without running JavaScript. An intentional change to the entire bundle can still pass. Review the inputs and preserve exact line endings, including CRLF for the CSV. Regenerate older plans before verifying.
- `nextRunAfter(timestamp)` returns the next approved start in epoch milliseconds or `null`, with a strict greater-than comparison. Use [scheduledTime](https://developers.cloudflare.com/workers/runtime-apis/handlers/scheduled/) for `shouldRun`. The guard accepts the entire scheduled minute. Record an idempotency key per task and minute if retries matter.

Install `tzdata` when Python has no IANA database. The wheel includes this dependency on Windows. Node.js 24 is used for the independent guard test.

## Automation and development

Use the exit status as the gate. A completed check prints JSON by default with `schema_version` set to `1` and a boolean `review`. Exit 0 means the selected checks passed, 1 means review and 2 means invalid input or an operational error. Handle exit 2 separately before reading stdout.

To install the command inside an active virtual environment, run these commands from the repository root.

```sh
python3 -m pip install .
worker-clockplan --demo
python3 -m unittest -v
python3 tools/load_check.py
```

See [release changes](CHANGELOG.md), [operating limits and private reporting](SECURITY.md) and [starter tasks for contributors](CONTRIBUTING.md).

## New in 0.3.0

Set `--max-runs N` to cap the number of scheduled executions across the entire plan, including repeated times. This also works with `--verify`. A plan over budget returns review with `run_budget` and skips output generation. Zero is a valid budget.
