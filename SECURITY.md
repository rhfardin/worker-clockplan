# Security and operating limits

Use trusted plan inputs and a trusted output directory. Verification checks consistency with the declared schedule and local timezone data. It cannot prove authorship or confirm what is deployed. Avoid checking in sensitive operating schedules. Deploy the cron and guard together, monitor expiry and design tasks for repeated delivery.

Review the [input requirements](README.md) before running the latest release. Use patched runtimes, regular local files and a trusted parent directory. Resource limits in this tool do not cap total process memory or CPU time. Run untrusted inputs in an isolated job with independent limits. Treat command arguments, Python exceptions, logs and output as potentially sensitive.

## Report a vulnerability

Use [GitHub private reporting](https://github.com/rhfardin/worker-clockplan/security/advisories/new). Include the version, impact and a minimal synthetic example. Keep customer files, tokens and private paths out of reports.
