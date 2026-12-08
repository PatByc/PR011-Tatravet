# Railway and LiveKit cost learnings

## What Railway charges for

Railway bills a running service for its measured CPU and RAM even between
calls. The Hobby subscription is $5/month and includes the first $5 of
resource usage; reducing usage below $5 does not reduce that subscription.
Published container rates are $10/GB-month of RAM and $20/vCPU-month of CPU.
Builds are free. [Railway pricing](https://docs.railway.com/pricing/plans),
[billing explanation](https://docs.railway.com/pricing/understanding-your-bill).

The LiveKit worker, not the recording archive cron, was the main Railway
expense. Prompt size and GPT-5.4 mini delegation affect model usage during
calls, not the worker's idle Railway charge. Dashboard and PostgreSQL are
separate running services and still consume part of the Hobby allowance.

## Measured optimization: one ready process

The Python agent initially used the SDK's default idle job-process count. We
set `AgentServer(num_idle_processes=1)` on 2026-12-07 to keep one process ready.
The first complete 24-hour comparison showed:

| Worker average | Before | After | Change |
| --- | ---: | ---: | ---: |
| CPU | 0.1306 vCPU | 0.0457 vCPU | -65.0% |
| RAM | 687.44 MB | 594.46 MB | -13.5% |

At Railway's published rates, those averages project the worker's CPU and RAM
from about $9.49 to $6.86 per 30 days, a $2.63/month reduction if sustained.
These are projections, not invoice totals. See
[the measurement record](evals/2026-12-07-livekit-idle-processes.md).
Additional simultaneous calls may wait for a new job process to start.

## Second optimization: skip unused local inference preload

LiveKit Agents 1.8.12 preloads a local VAD and `v1-mini` end-of-turn model in
its Linux forkserver by default. Its `_preload.py` says the end-of-turn weights
can cost about 450 MB; current LiveKit documentation describes loaded copies
as roughly 310–340 MB. The active `gpt-live-client` variant creates an
`AgentSession` with a GPT-Live `DuplexModel` and no local VAD or turn detector.
GPT-Live handles its own turn detection. [LiveKit preload guidance](https://docs.livekit.io/agents/logic/turns/turn-detector/),
[GPT-Live turn handling](https://docs.livekit.io/agents/models/realtime/gpt-live/).

For that variant, `agent.py` sets
`LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE=0` before the job forkserver starts.
The `cascade-rag` variant retains the SDK default. If a local detector or VAD
is added to the GPT-Live session later, review this setting: skipping preload
would move its loading cost to the first call.

The local audio debugger passed clinic-answer and farewell checks. A synthetic
browser-style room dispatched to the deployed worker and the agent joined.
Immediately after deployment, Railway showed about 293 MB RAM, rising to about
358 MB in the minutes after the test session, versus about 598 MB immediately
before deployment.
These are point-in-time readings. Compare the same 24-hour CPU and RAM averages
before drawing a cost conclusion; the test has not verified SIP audio or
barge-in. See [the experiment record](evals/2026-12-08-livekit-preload.md).
Do not compare billing period totals that mix old and new deployments.

## Options considered

- Zero ready processes may reduce idle usage further but adds job startup
  latency to the first call. Keep one until call-start latency is measured.
- Railway Serverless sleeps based on outbound network activity. A LiveKit
  worker keeps a connection to LiveKit, so Serverless is not a reliable way to
  make this telephone agent sleep; waking also adds latency.
  [Railway Serverless](https://docs.railway.com/deployments/serverless).
- LiveKit Cloud Build includes agent hosting but can cold-start by 10–20
  seconds and has hard monthly limits, including a $2.50 LiveKit Inference
  allowance. Its paid warm-hosting plan starts at $50/month. It needs a
  separate call-quality and total-cost assessment before migration.
  [LiveKit limits](https://docs.livekit.io/deploy/admin/quotas-and-limits/),
  [pricing](https://livekit.com/pricing).

Read metrics without accessing caller data:

```bash
railway metrics -s 'PR011 LiveKit Agent' --since 1d --cpu --memory --json
railway usage projects --project 'PR011-Tatravet' --period current --json
```

The usage command returns service totals for the whole billing period. It is
useful for invoices, but 24-hour metrics are better for comparing a recent
worker configuration change.
