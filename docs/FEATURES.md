# Features

## Contact reasons

The analytics tab groups each call by one structured contact reason supplied by Vapi. Missing classifications appear as “Nieustalony powód”; the call details show the same reason. The existing ending-reason chart remains separate.

## Implemented and locally verified

- Polish responsive dashboard using Tatravet colors and self-hosted Poppins.
- Shared clinic login with in-panel password changes, plus a separate administrator login whose password is set only through the Railway service shell. The sidebar identifies administrator sessions on desktop and mobile. Passwords are stored as Argon2 hashes; resetting either account revokes only its own sessions.
- Deployment startup checks for required variables and sanitized database error codes in server logs.
- Searchable, paginated call history and transcript/detail view.
- Timed assistant and caller turns when Vapi sends message timing; private recording archive and playback after the Railway bucket job is configured.
- Callback queue, editable internal notes and conflict detection.
- Automatic callback queue entry from a fixed mapping of EOCR contact reasons; staff decisions take precedence.
- Daily/hourly analytics with Warsaw timezone handling.
- Copy dashboard link and integration status.
- Live in-panel alerts and optional browser notifications for every new real call, with event-driven dashboard updates and a tab-title count of new calls since opening the panel. Paw favicon matching the sidebar mark.
- Notification Settings show permission state, progress and errors immediately, with a test notification button for checking browser and Windows delivery.
- Authenticated Vapi webhook ingestion, assistant allowlist, duplicate-safe updates and webhook receipt status. Scheduled reconciliation is not part of the selected setup.
- PostgreSQL migration, isolated demo fixtures, Docker and Railway configuration.
- Optional idempotent three-call showcase seed for the real-data view, dated 9 November 2026 and visibly labelled as samples.
- Source-independent dependency layer and a production image excluding development tools and build cache.
- Vapi-default provider configuration, call-provider provenance, and a separate LiveKit worker bundle with authenticated EOCR delivery, private-bucket replay, post-call analysis and audio archival. Staff-facing call views omit provider names. Production telephony routing remains manual.
- LiveKit voice sessions greet callers with "Dzień dobry" from 06:00 to 17:59 Warsaw time or "Dobry wieczór" from 18:00 to 05:59. They receive the current Poland-local date, tomorrow, the day after tomorrow, and a validated SIP caller number. Calendar-only questions answer from those dates without external retrieval.
- The active LiveKit test variant reads the approved V4 facts directly from its prompt. It does not call Upstash for factual answers; GPT-5.4 mini remains available for callback workflow decisions. The tagged `livekit-agent-v1.0.0` release preserves the earlier retrieval-backed behavior.
- LiveKit refers described animal emergencies and time-sensitive after-hours concerns to a 24-hour veterinary clinic. Its post-call report can mark `Do oddzwonienia - Pilne`; the dashboard shows a prominent count and direct link to all urgent callbacks, with red status in the queue, call details, and chart.

## Awaiting external setup

- Private Railway recording bucket and scheduled archive service, with a live recording copy and playback check.
- Database backups and any remaining production account or domain configuration.
- Production data retention decision.
- Isolated-database and browser checks for urgent calls, a staging SIP check of the urgent response and recording playback, and the owner's manual telephony cutover.

## Outside v1

Vapi costs, individual staff accounts, public registration, multiple clinics, appointment scheduling and inferred booking conversion.
