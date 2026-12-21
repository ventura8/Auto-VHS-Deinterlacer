# Better Stack monitoring

Auto VHS uses the Sentry Python SDK for Better Stack Errors and the official
Logtail Python handler for structured analytics. These are separate destinations
with separate credentials and independent opt-ins. No team management API token
belongs in the application or its release packages.

## Enable a deployment

Both destinations default to off. Set environment variables before launching:

| Variable | Purpose |
| --- | --- |
| `AUTO_VHS_ERRORS_ENABLED` | `true` enables error reporting |
| `AUTO_VHS_BETTER_STACK_DSN` | The Errors application's Sentry-compatible DSN |
| `AUTO_VHS_ANALYTICS_ENABLED` | `true` enables structured analytics |
| `AUTO_VHS_BETTER_STACK_SOURCE_TOKEN` | The separate Logs ingestion token |
| `AUTO_VHS_BETTER_STACK_HOST` | Full HTTPS source-specific ingest URL |

Accepted true values are `true`, `1`, `yes`, and `on`, case-insensitively. Any
other value disables that destination, even when credentials exist. Invalid
credentials or configuration never enable the other destination. Endpoints must
be HTTPS source hosts under `betterstackdata.com`.

PowerShell example, using values copied from your own Better Stack application:

```powershell
$env:AUTO_VHS_ERRORS_ENABLED = "true"
$env:AUTO_VHS_BETTER_STACK_DSN = "<Errors DSN>"
$env:AUTO_VHS_ANALYTICS_ENABLED = "true"
$env:AUTO_VHS_BETTER_STACK_SOURCE_TOKEN = "<Logs source token>"
$env:AUTO_VHS_BETTER_STACK_HOST = "https://<source ingest host>"
.\.VENV\Scripts\python.exe auto_deinterlancer.py
```

On Linux/macOS, export the same variables. A locally provisioned `.env` is ignored
by Git and is **not loaded automatically**. If it contains trusted shell
assignments, load it with `set -a; source .env; set +a` before launching. Never
commit or distribute that file. Production installers obtain the SDKs through
the normal Poetry main dependency group.

## What is collected

- Errors: exception classes and chained stack frames with source basenames,
  function names and line numbers; stage and symbolic OS error code; release,
  operating system and a fresh random run ID.
- Analytics: `run.started`, `run.finished`, `video.finished`, `pipeline.failed`,
  and explicit `telemetry.smoke` events. Numeric fields include elapsed and media
  duration, speed multiplier, process exit code and batch outcome counts.
- Outcomes: success, failure, skipped output, missing input, cancellation and an
  empty queue. Successful work never creates an error issue.

No media contents, source/output names, absolute paths, raw local log messages,
commands, stderr, credentials, exception messages, user identity, request data,
source snippets, locals, or persistent device identifier are uploaded. Safe
stack locations and OS reason codes support diagnosis; detailed messages remain
in the local debug log. Cancellation is not an error report. A run can finish
normally with failed videos; its analytics status is then `failed`. Missing
required tools are startup failures; signal termination and keyboard interrupts
are cancellations. A normal `SystemExit(0)` remains successful.

Errors are limited to one report per stage and exception class per run, with a
maximum of 100 distinct combinations. Analytics preserve every summary until
the 100-record queue fills, then drop new events rather than blocking video
processing. SDK delivery is asynchronous. Logs use two-second connect/read
timeouts and a two-second flush wait; Errors also have a two-second close wait.
The two destination waits are sequential. The Logs adapter starts the SDK worker
as a daemon and stops new batches on close, so pending retry sleeps cannot hold
Python open after the flush deadline. Unsent events may be discarded. SDK retries
are not a durable queue or a billing cap. Interrupted processes can lose buffered
events. No uploader is attached to the ordinary application logger.

The session captures unexpected main-thread Python failures during runtime and
explicitly reports handled encode, mux, batch and output-finalization errors.
Native process exits are reported by exit status. Native crashes inside Python,
forced termination, and import failures before the session starts cannot be
reliably captured by this integration.

## Provisioned resources

- EU Logs source: `3006551`, `auto-vhs-deinterlacer`.
- Linked EU Errors application: [3006552](https://errors.betterstack.com/team/t657889/applications/3006552/data-ingestion).
- [Processing dashboard](https://telemetry.betterstack.com/team/t657889/dashboards/1259624):
  telemetry event volumes, run outcomes and run durations. Dashboard queries
  were executed successfully against the controlled ingestion smoke run.
- Extracted labels: `event`, `status`, `release`, `os`; numeric metrics:
  `elapsed_sec`, `duration_sec`, `speed_x`, with average
  and maximum aggregations. Counts use `sum(logs_count)` to avoid counting the
  extra metric rows twice.

The initial data is labeled `telemetry-smoke`, not evidence of production video
performance. Video speed and duration are ready for metric extraction; add charts when real
processing data is available. This CLI is not an
always-running service, so absence of events is not an outage signal.

## Release verification and lessons reused

The RoRadio and Whisper Pro ASR agents were consulted directly. Their lessons
are implemented here: separate Errors and Logs credentials, keep successes out
of error issues, preserve numeric timings, scrub serialized data, explicitly
capture handled errors, limit duplicates, flush short-lived processes, and
verify ingestion rather than assuming a configured SDK works. RoRadio's native
symbol-upload needs do not apply to Python source frames. Their unresolved
deployment and alert checks are not treated as verified behavior here.

Before each release:

1. Run the full local pipeline with telemetry disabled. Tests replace external
   HTTP/envelope delivery, execute owned code, and inspect actual payloads.
1. On a configured deployment, send a controlled exception tagged `smoke` and a
   `telemetry.smoke` log under a distinct test release; flush both SDKs.
1. Query Errors and Logs independently and confirm release, run ID and numeric
   fields. A successful SDK call alone does not establish delivery.
1. Resolve only the deliberately generated smoke issue after confirming receipt.
   Investigate real unresolved errors before publishing.
1. Review rates and notification routing before enabling alerts. Do not alert on
   inactivity for this on-demand CLI or claim untested alert delivery.

References: [Better Stack Python logs](https://betterstack.com/docs/logs/python/)
and [Sentry Python options](https://docs.sentry.io/platforms/python/configuration/options/).
