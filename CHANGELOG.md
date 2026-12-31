# Changes

## 0.3.0

Set `--max-runs N` to cap the number of scheduled executions across the entire plan, including repeated times. This also works with `--verify`. A plan over budget returns review with `run_budget` and skips output generation. Zero is a valid budget.

## 0.2.0

Schedule multiple times and skip local dates. Check trigger budgets, empty schedules, renewal deadlines and the consistency of generated files. The JavaScript guard now reports the next scheduled instant.

## Upgrading

Regenerate v0.1 plans for verification. CLI generation now blocks empty output unless explicitly allowed. Install tzdata if your system lacks IANA zones.

## Run the offline demo

Download `worker-clockplan.pyz` and check its digest against `SHA256SUMS`. Use Python 3.11 or later.

```sh
python3 worker-clockplan.pyz --demo
```

The wheel installs the `worker-clockplan` command. The source archive includes examples, tests and a synthetic load check. [See the guide and limits](https://github.com/rhfardin/worker-clockplan/tree/v0.2.0#readme).

## 0.1.0

Initial command-line preview.
