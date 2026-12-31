# Better Stack monitoring

Auto VHS sends scrubbed Errors and structured numeric Logs to Better Stack
**by default**, using the Sentry Python SDK and a bundled public submission DSN.
Logs use `log` envelope items, so successful processing does not create error
issues. No private Logs ingestion token or management API credential is bundled.
The optional private HTTP Logs route uses the official Logtail handler.

The [text interface](text_interface.md) shows a short notice of this once, before
its first run, unless both signals are off.

## Opt out or customize delivery

No environment setup is required for the default deployment. To disable both
signals before launching:

```powershell
Set-Item -Path Env:AUTO_VHS_TELEMETRY_ENABLED -Value "false"
```

For a persistent Windows opt-out across future launches:

```powershell
[Environment]::SetEnvironmentVariable("AUTO_VHS_TELEMETRY_ENABLED", "false", "User")
```

Restart your launcher after changing persistent environment variables. On
Linux/macOS, add `export AUTO_VHS_TELEMETRY_ENABLED=false` to your shell profile
or launcher environment.

| Variable | Purpose |
| --- | --- |
| `AUTO_VHS_TELEMETRY_ENABLED` | Global switch, defaults to `true`; `false` overrides both signal switches |
| `AUTO_VHS_ERRORS_ENABLED` | Errors switch, defaults to `true` |
| `AUTO_VHS_ANALYTICS_ENABLED` | Analytics switch, defaults to `true` |
| `AUTO_VHS_BETTER_STACK_DSN` | Optional replacement public DSN for both signals |
| `AUTO_VHS_BETTER_STACK_SOURCE_TOKEN` | Optional private HTTP Logs token, replacing only the analytics route |
| `AUTO_VHS_BETTER_STACK_HOST` | Required HTTPS source URL when using the private Logs token |

Accepted true values are `true`, `1`, `yes`, and `on`, case-insensitively. Any
other explicit value disables that switch. An invalid DSN override disables
public delivery rather than silently falling back to the bundled deployment.
Endpoints must be HTTPS source hosts under `betterstackdata.com`.

A local `.env` is ignored by Git and **not loaded automatically**. Never commit
or distribute private credentials from that file. Production installers obtain
the SDKs through the normal Poetry main dependency group.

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
source snippets, locals, or persistent device identifier are uploaded.
Better Stack can derive an IP address from the network connection, so the
provisioned application also applies `del(.user)` to Errors and Logs ingestion.
Controlled live queries confirmed stored events have no user identity field.
Apply the same ingestion transformation when using your own application. Safe
stack locations and OS reason codes support diagnosis; detailed messages remain
in the local debug log. Cancellation is not an error report. A run can finish
normally with failed videos; its analytics status is then `failed`. Missing
required tools are startup failures; signal termination and keyboard interrupts
are cancellations. A normal `SystemExit(0)` remains successful.

Errors are limited to one report per stage and exception class per run, with a
maximum of 100 distinct combinations. Analytics preserve every summary until
the 100-record queue fills, then drop new events rather than blocking video
processing. SDK delivery is asynchronous. Each public SDK transport has a two-second flush/close wait. Optional HTTP
Logs use two-second connect/read timeouts and a two-second flush wait.
The two destination waits are sequential. Both transport workers are daemons;
the optional HTTP Logs adapter starts its SDK worker
as a daemon and stops new batches on close, so pending retry sleeps cannot hold
Python open after the flush deadline. Unsent events may be discarded. SDK retries
are not a durable queue or a billing cap. The public DSN authenticates submission
permission, not an installed CLI or a unique person. Treat these events as
operational diagnostics, not verified usage, billing or audit evidence; other
submitters can send records independently of the client-side allowlists. Interrupted processes can lose buffered
events. No uploader is attached to the ordinary application logger.

The session captures unexpected main-thread Python failures during runtime and
explicitly reports handled encode, mux, batch and output-finalization errors.
Native process exits are reported by exit status. Native crashes inside Python,
forced termination, and import failures before the session starts cannot be
reliably captured by this integration.

## Provisioned resources

- [Default monitoring dashboard](https://telemetry.betterstack.com/team/t657889/dashboards/1260014):
  received analytics and errors, plus a processing-event viewer.
- Optional private HTTP Logs source: `3006551`, `auto-vhs-deinterlacer`.
- Default public Errors and Logs application: [3006552](https://errors.betterstack.com/team/t657889/applications/3006552/data-ingestion).
- [Optional HTTP Logs dashboard](https://telemetry.betterstack.com/team/t657889/dashboards/1259624):
  telemetry event volumes, run outcomes and run durations. Dashboard queries
  were executed successfully against the controlled ingestion smoke run.
- Extracted labels: `event`, `status`, `release`, `os`; numeric metrics:
  `elapsed_sec`, `duration_sec`, `speed_x`, with average
  and maximum aggregations. Counts use `sum(logs_count)` to avoid counting the
  extra metric rows twice.

The public application's fixed metrics schema exposes event counts, not arbitrary
numeric log attributes. Use its Logs collection for timings, speed and outcomes;
the optional HTTP source additionally supports extracted metric charts. For
example, in Explore Logs select application `3006552`:

```sql
SELECT
  JSONExtractString(raw, 'attributes', 'status') AS outcome,
  count() AS runs,
  avg(JSONExtractFloat(raw, 'attributes', 'elapsed_sec')) AS average_seconds
FROM {{source}}
WHERE dt >= {{start_time}} AND dt < {{end_time}}
  AND JSONExtractString(raw, 'message') = 'run.finished'
GROUP BY outcome
```

The initial data is labeled `telemetry-smoke`, not evidence of production video
performance. Video speed and duration are ready for metric extraction; add charts when real
processing data is available. This CLI is not an
always-running service, so absence of events is not an outage signal.

## Release verification and lessons reused

The RoRadio and Whisper Pro ASR agents were consulted directly. Their lessons
are implemented here: separate Errors and Logs payloads and controls, keep successes out
of error issues, preserve numeric timings, scrub serialized data, explicitly
capture handled errors, limit duplicates, flush short-lived processes, and
verify ingestion rather than assuming a configured SDK works. Public-DSN
structured Logs reuse the verified transport findings shared by the ASUS project.
The default path requires no private bearer token. RoRadio's native
symbol-upload needs do not apply to Python source frames. Their unresolved
deployment and alert checks are not treated as verified behavior here.

Before each release:

1. Run the full local pipeline with telemetry disabled. Tests replace external
   HTTP/envelope delivery, execute owned code, and inspect actual payloads.
1. With telemetry environment variables unset, send a controlled exception tagged `smoke` and a
   `telemetry.smoke` log under a distinct test release; flush both SDKs.
1. Query Errors and Logs independently and confirm release, run ID and numeric
   fields. A successful SDK call alone does not establish delivery.
1. Resolve only the deliberately generated smoke issue after confirming receipt.
   Investigate real unresolved errors before publishing.
1. Review rates and notification routing before enabling alerts. Do not alert on
   inactivity for this on-demand CLI or claim untested alert delivery.

References: [Better Stack Python logs](https://betterstack.com/docs/logs/python/)
and [Sentry Python options](https://docs.sentry.io/platforms/python/configuration/options/).

## CI media dependencies

Intel macOS release verification uses the Homebrew core snapshot
`fbb6990e8a9d2d0409e14eb9d0c6d728ddf4b1ab` (2026-08-14), including FFmpeg 9.0.1
and VapourSynth 79 bottles. This is a CI-only compatibility fixture after
Homebrew stopped publishing Intel bottles; normal installations retain their
usual dependency setup. The helper requires bottles and fails promptly instead
of compiling a dependency chain. Refresh this fixture when compatible prebuilts
are available. See [Homebrew version management](https://docs.brew.sh/Versions).
