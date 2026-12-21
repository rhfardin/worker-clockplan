# Contributing to Worker Clockplan

Use Python 3.11 or later and a virtual environment. Start with invented data in a temporary directory. Keep real mail, lists, credentials, logs and personal paths out of the repository.

```sh
python3 -m worker_clockplan --demo
python3 -m unittest -v
python3 tools/load_check.py
python3 -m pip install ruff==0.17.8
ruff check .
ruff format --check .
```

Install tzdata if needed. Use Node.js 24 to include both live JavaScript guard tests.

## Two small starting points

1. Add a leap-day weekday filter case. Assert both the exact UTC minute and the local date in the calendar.
2. Exercise nextRunAfter immediately before and after the second occurrence of a repeated time.

Start at [`plan`](worker_clockplan.py) and the existing [unit tests](test_clock.py). Use [test_cli.py](test_cli.py) to cover exit status and visible output from a separate working directory.

## Before opening a pull request

- Reproduce the previous behavior with a focused test. Include one case that should pass and one that should fail.
- Explain which input or decision changed. Keep report keys compatible or document the migration. Add a synthetic example for new CLI flags.
- Run the commands above. Build the single-file app with `python3 tools/build_zipapp.py` and check `python3 -I dist/worker-clockplan.pyz --demo`.
- Report security problems [privately](SECURITY.md). For ordinary bugs include OS, Python version, exact command and a tiny invented reproduction.
