# PR011 LiveKit worker — Railway handoff

This worker runs as its own Railway service. The retrieval-backed baseline is
tagged `livekit-agent-v1.0.0`. The test variant uses the approved V4.0 facts
directly in GPT-Live's startup instructions. GPT-Live speaks with the Cedar
voice and delegates only callback workflow decisions to the GPT-5.4 mini
Responses backend. LiveKit code closes calls after a spoken farewell. The
historical variant key remains `gpt-live-client` so the existing Railway
variable continues to select the worker. The `cascade-rag` benchmark remains
available separately and still requires Upstash.

## Railway service

Create a **new** service in the existing PR011 Railway project. Connect this
repository (`PatByc/PR011-Tatravet`), branch `main`.

| Setting | Value |
| --- | --- |
| Root Directory | `/livekit-agent` |
| Railway Config File | `/livekit-agent/railway.json` |
| Builder | Railpack, Python 3.12 |
| Build Command | `pip install --no-cache-dir -r requirements.txt` |
| Start Command | `python agent.py start --drain-timeout 600` |
| Replicas | One, always running, European region |
| Public domain / health check / cron | None |

The service-specific config file is essential: the repository's root
`/railway.json` belongs to the Next.js dashboard and would otherwise select its
Dockerfile, migration command, `npm start`, and web health check. Check the
**effective** deployment settings before releasing the new worker. The
`/livekit-agent` root contains `agent.py`, `temporal_context.py`, and
`livekit_upstash_faq.py`.

Set these variables on the **LiveKit worker service only**. Use actual values
from the intended LiveKit Cloud project; never commit or print them:

```text
LIVEKIT_URL
LIVEKIT_API_KEY
LIVEKIT_API_SECRET
PR011_LIVEKIT_VARIANT=gpt-live-client
PYTHONUNBUFFERED=1
```

Existing Upstash variables can remain on Railway for rollback or the legacy
`cascade-rag` variant, but the active prompt-injected variant never queries
Upstash during a call.

The config file grants 600 seconds of Railway deployment draining. Keep the
service on restart-on-failure. Do not add `OPENAI_API_KEY`, `DEEPGRAM_API_KEY`,
or `GOOGLE_API_KEY` for this LiveKit Inference route. The dashboard's
`USE_LIVEKIT_AGENT` stays false until a separate request connects LiveKit calls
to dashboard ingestion and changes phone routing.

## Pre-deployment checks

From this directory, with the three LiveKit credentials in the environment or an
ignored `.env`:

```bash
python -m py_compile agent.py
python -m unittest test_temporal_context.py test_agent_runtime.py
```

`settings.json` must select `gpt-live-client`,
`openai/gpt-live-1`, Cedar (`cedar`), `delegation="responses"`, backend model
`gpt-5.4-mini`, prompt-injected V4 knowledge, and agent name `pr011-tatravet`.
The unit test pins the approved-facts block checksum and checks that the
voice agent has no FAQ tool.

## Acceptance and routing boundary

For urgent veterinary situations, the agent gives a short referral to a 24-hour veterinary clinic, says reception will call back when available, and closes without promising a transfer or urgent appointment. It derives today's opening status from the approved facts in its prompt; missing or holiday-specific hours remain unknown. Routine after-hours questions do not receive the urgent callback status. The post-call report includes a boolean `urgent`. Check a synthetic urgent call and an ordinary after-hours question in an isolated environment before a live SIP acceptance call.

Railway logs must show a persistent registered worker named
`pr011-tatravet`, with no missing-variable, import, prompt, or authentication
error. A successful build alone is insufficient.

Before any SIP change, dispatch a browser/Agent Console room to that name and
check the greeting plays once, Cedar speech, direct answers from the prompt
without an FAQ tool call or retrieval preamble, and farewell/room
closure. Use these exact caller prompts:

```text
W jakich godzinach klinika jest otwarta w sobotę?
Czy wykonujecie USG?
Jak przygotować psa do badania krwi?
Ile kosztuje konsultacja?
Czy możecie sprawdzić wolny termin na jutro?
Dziękuję, to wszystko. Do widzenia.
```

Expected facts: Saturday 10:00–15:00; USG is available; blood-test preparation
is 12 hours fasting with a small amount of water two hours before, subject to
individual instructions. Do not invent a consultation price or calendar access.
Also test follow-ups after a service-availability answer: ask how to prepare an
animal for abdominal USG and for RTG. Each follow-up must use the injected facts
and return the approved preparation instructions without a second,
contradictory spoken answer. Check an urgent situation in the same release: it
must still receive the immediate safety referral without backend delegation.
For the Saturday-hours question, the first spoken words must
give the hours directly. Also ask `Jakich lekarzy weterynarii macie?`; the
answer should begin `W Tatravet pracują…`. In LiveKit Cloud → Sessions → Agent
insights → Transcript, confirm neither answer contains `sprawdzam`, `już
sprawdzam`, `zaraz sprawdzę`, `już podpowiem`, `chwileczkę`, or another progress
update before the factual answer.
Also test `Jak pracujecie jutro?` and then `A pojutrze?` on a known weekday.
Each answer must use the weekday resolved from Europe/Warsaw at the start of
that call. The agent must not assume ordinary opening hours apply on public
holidays. On a Thursday, `Jak pracujecie jutro?` must resolve to Friday and
state 08:00–20:00 from the injected facts. If the requested schedule is absent,
the agent must say the hours are unconfirmed.
Then ask `A jaki jest dzień jutro?`. The answer must identify Friday and its
Poland-local calendar date without backend delegation.
For SIP calls, the agent's Context contains a validated caller number from
`sip.phoneNumber` or the `sip_` identity. Browser sessions and calls without a
valid number say it is unavailable. The agent must not read the number aloud.
After the browser test, use only a staging SIP route for telephone testing.
Production Telnyx/SIP routing and Vapi V2 remain unchanged until an explicit
cutover request.

If the worker is unhealthy, stop staging dispatches to `pr011-tatravet`, let
active calls drain, restore the previous staging destination, and retain room
IDs and Railway logs. Do not delete the Vapi assistant, LiveKit project, SIP
trunk, or Upstash index. Session reports in `.tmp/livekit-session-reports/`
are ephemeral on Railway.

## Dashboard EOCR integration

After the dashboard LiveKit webhook is deployed, add `LIVEKIT_EOCR_URL` and `LIVEKIT_EOCR_SECRET` to this worker and attach the existing private `Recordings` bucket credentials. The URL points to the dashboard's Railway private domain and `/api/webhooks/livekit`. The dashboard and recording archive cron need the same secret; the cron retries queued reports from the bucket. See the root `docs/DEPLOYMENT.md` for the variable matrix. This worker needs no dashboard database credentials. Browser rooms retain local diagnostics but do not enter production call history. The owner handles Telnyx/SIP routing manually.
Set `LIVEKIT_EOCR_INCLUDE_BROWSER=true` only on an isolated test worker linked to an isolated dashboard database when checking browser-room ingestion. Keep it false or unset on the production worker.
