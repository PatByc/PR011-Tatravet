# Decisions

## Accepted — single-clinic dashboard

Build specifically for Tatravet with one shared clinic account. This keeps v1 small; individual staff attribution and multiple clinics are deferred.

## Accepted — Railway application and PostgreSQL

Host the dashboard and PostgreSQL on Railway. Vapi call data arrives through webhooks; there is no scheduled call synchronization. Use the clinic subdomain liniavet.tatravet.pl; the owner manages DNS.

## Accepted — authenticated link sharing

The copy-link action shares the normal panel URL. Users still log in; no access tokens or passwords appear in the URL. Store Argon2id password hashes and opaque hashed sessions in PostgreSQL. Login persists across browser restarts for three days from sign-in, with matching cookie and database expiry; logout and password changes revoke access earlier.

## Accepted — separate operator login

Keep one shared clinic account and one independent administrator account for the operator. Both can access the same single-clinic dashboard. Only the clinic account can change its password in Settings; the administrator password is created and rotated through the Railway service shell. The two reset commands target their respective roles and revoke only that account's sessions. No public registration or staff account management is added.

## Accepted — limited call data and durable follow-up

Store transcripts, available summaries and call metadata, excluding Vapi costs. Preserve staff notes/statuses during provider synchronization. Show descriptive call analytics without claiming bookings or business outcomes. Retention must be agreed before real call collection.

## Accepted later — timed speech turns and private recording archive

Keep timed assistant/caller turns from the end-of-call report as compact JSON alongside the plain transcript. PostgreSQL remains the source for accounts, sessions, indexed call searches, analytics, and transactional staff notes. Store audio files in a private Railway bucket: object storage costs less per GB and keeps large binary files out of PostgreSQL and its backups. PostgreSQL stores only each recording's archive state, size, type, and object key. A short-lived signed URL is issued after clinic session authorization for playback. A separate Railway cron service checks every 15 minutes for completed calls and copies their recordings from Vapi into the bucket; it exits between runs and is not an always-on worker. Its private Vapi API key is not needed by the dashboard webhook. A clinic retention decision is still needed before long-term recording collection.

## Accepted — one contact reason per call

Read Vapi's live `PR011 Tatravet — Powód kontaktu` output and the earlier `Tatravet Contact Reason` format using eight fixed categories. Store one main reason on each call and count missing or invalid values as unknown. Keep the ending-reason chart separate; classification does not imply a booked appointment or medical triage.

## Accepted — automatic callback triage with staff override

Map the EOCR structured contact reason to a callback decision in code. Appointments, appointment changes, animal health, and test results require a callback; prices, clinic information, other, and unknown do not. Ignore Vapi's `wymagaOddzwonienia` flag and do not infer from the transcript. Mark staff changes as reviewed so later provider events cannot undo them. Only staff can mark `Załatwione`.

## Accepted — browser notifications for new calls

Use an authenticated server event stream backed by PostgreSQL `LISTEN/NOTIFY` while the dashboard is open. Vapi and staff changes trigger refreshes without a 30-second timer; reconnect and tab focus also refresh the view. A persistent in-panel alert appears for every newly reported real call, regardless of browser permission, and states whether callbacks are required. An optional system notification uses the same event after permission is granted. The tab title counts new completed calls since the panel opened, clearing when the call list is opened. The first report timestamp prevents duplicate webhook alerts. Existing calls do not trigger launch-day popups. No push service, installed app or taskbar badge in this version.

## Accepted — cache dependency layers and trim production packaging

Keep dependency layers independent of source edits and omit development tools/build caches from the runtime image. The service-specific npm cache mount was removed after Railway rejected the Dockerfile; use standard layer caching until the service's accepted cache configuration can be verified. Preserve Prisma migrations and account setup commands. Use a JavaScript Next config so runtime startup does not depend on a TypeScript config compiler. Cold builds still need downloads; no fixed deployment time is promised.

## Accepted — explicit runtime configuration

Production startup must have PUBLIC_URL and a resolved PostgreSQL DATABASE_URL. Fail early instead of serving an app with the localhost fallback. Operational logs expose only sanitized error codes and non-secret configuration status. Database connection strings, driver messages and query text remain excluded.

## Accepted — webhook-only Vapi connection

The owner declined scheduled call synchronization. Connect the saved Vapi assistant directly with authenticated status-update/end-of-call-report webhooks. The dashboard webhook needs no Vapi API key. A separate recording archive job uses one; it does not synchronize call metadata. Connection indicators use webhook configuration and last receipt, without treating an idle phone line as a failed sync. Historical call backfill is outside this selected setup.

## Accepted — simple Railway start override

Use `npm start` in Railway, preserving migrations as a separate pre-deploy step. Railway's Docker start override uses exec form; a bare `&&` does not chain commands. Runtime diagnostics remain available as a manual command and in the Docker default CMD.

## Accepted — Vapi default with a separate LiveKit worker

Keep Vapi as the dashboard's default when `USE_LIVEKIT_AGENT` is unset or false. Store `isVapiAgent` on calls so historical Vapi records and future LiveKit records can share one staff-facing history without losing provider provenance; keep staff notes across provider updates. Package the GPT-Live worker as a separate Railway service from `livekit-agent/` in this repository. The flag does not route telephone calls or provide LiveKit ingestion by itself. Retain the authenticated Vapi webhook, assistant allowlist, and Vapi-only recording archive while the LiveKit service is tested separately.

## Accepted — private LiveKit EOCR and agent audio archive

Send SIP reports from the LiveKit worker to the dashboard over Railway private networking with a separate bearer secret and agent allowlist. Queue compact reports in the existing private bucket before delivery and replay them from the archive cron; do not give the worker database access. Run a separate post-call LiveKit Inference analysis for summary and contact reason. Copy the SDK's local audio file to the existing bucket at session end instead of adding Egress. Browser test rooms do not enter production history. The owner handles Telnyx/SIP routing manually.

## Accepted — provider-neutral staff interface

Keep provider names as internal integration details. The call list and call details show the information staff need without naming the underlying voice service.

## Accepted — urgent veterinary referral and callback priority

For the LiveKit agent, described animal emergencies take priority over ordinary callback capture and FAQ answers. Direct callers to a 24-hour veterinary clinic without diagnosis or a named unverified clinic, then say reception will call back when available. Do not promise a transfer, urgent appointment or exact callback time. Use approved opening hours to identify after-hours calls; routine calls after hours are not urgent by time alone. The LiveKit report carries an urgency flag. Store urgent calls as the distinct staff status `CALLBACK_URGENT`, preserve staff overrides, include them in the callback queue, and show them as one red category in the chart instead of double-counting their contact reason. Vapi's existing structured output and classification remain unchanged.

## Accepted — restore Responses delegation for live clinic answers

Keep GPT-Live's separate GPT-5.4 mini Responses backend for delegated FAQ lookup and relevance checks. The client-delegation trial produced filler, missed confirmed clinic facts, and missed the urgent referral in a browser acceptance call. In the repeat browser call on 29 November 2026 after restoring the backend, the agent gave the confirmed Saturday hours and a positive USG answer, then spoke the exact urgent referral with the callback sentence and closed the room. A brief progress cue still preceded the USG answer, so the no-preamble behavior remains open for polish. Retain the separate post-call analysis model. Browser calls do not verify SIP reporting or dashboard urgency status.

A later runtime audio-gate trial was reverted at the owner's request after the browser call sounded worse. In that call, GPT-Live added a comma to the urgent callback sentence, so the exact farewell matcher missed it and the agent replied to a second goodbye. The closing matcher now ignores punctuation so the first urgent farewell closes the room. The no-preamble behavior remains a prompt-level goal; do not reintroduce the audio gate without a new request and browser acceptance check.

## Accepted — recover missed GPT-Live FAQ delegation

On 1 December 2026, LiveKit traces showed that follow-up questions about USG and RTG preparation received spoken unconfirmed answers without a second `search_pr011_faq` call, although earlier service questions in both calls used the FAQ tool successfully. The trace did not expose whether GPT-Live skipped backend delegation or the backend skipped its tool. Keep approved facts in Upstash, upgrade LiveKit Agents to 1.8.12, and enable its missed-delegation recovery instead of hardcoding preparation answers. Clarify in the voice prompt that a follow-up asking for a different clinic fact needs a new delegation. Log only delegation mode/source and FAQ lookup status, never caller content or identifiers. Recovery uses an additional detector after an undelegated turn and needs live-call checks for answer timing, duplicate replies, FAQ grounding, and urgent-referral priority.

The first post-deployment acceptance call returned both preparation answers with separate FAQ lookups. Its first spoken farewell ended in "Do widzenia" but did not match the previous fixed phrase list, so the agent answered a second goodbye. Close on any completed assistant turn ending in "Do widzenia" to tolerate natural variations of the farewell while keeping the prompt's exact requested wording.

## Trial — inject approved V4 facts into GPT-Live

Tag and publish the retrieval-backed worker at `livekit-agent-v1.0.0` before the trial. Use the already approved V4 speaker prompt and its facts block without compressing the facts. Adapt Vapi placeholders and `endCall` instructions to LiveKit runtime context and code-driven session closure. Keep the Warsaw-time greeting, calendar context, validated SIP caller context, urgent referral, post-call analysis, private reporting, and audio archival. The active `gpt-live-client` variant gives the facts directly to GPT-Live, removes its FAQ tool and Upstash startup lookup, and leaves GPT-5.4 mini available only for callback workflow decisions. Disable missed-delegation recovery because factual turns should now be answered directly. Keep the legacy `cascade-rag` variant and its Upstash requirement separately. Local tokenizer measurement with `o200k_base` estimated about 5,657 speaker-instruction tokens and 622 backend-instruction tokens; live calls must verify grounding, latency, interruptions, urgent referral, and farewell behavior before treating the trial as accepted.
