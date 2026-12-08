# GPT-Live local inference preload experiment

## Hypothesis and scope

The active GPT-Live duplex session handles turn detection itself and does not
configure a local VAD or LiveKit end-of-turn detector. LiveKit Agents 1.8.12
preloads both local models by default. Skipping that preload for the
`gpt-live-client` variant should lower the worker's idle RAM without changing
its active call path. The `cascade-rag` variant retains the SDK default.

`agent.py` sets `LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE=0` for GPT-Live before
the job forkserver starts. The installed SDK's `_preload.py` checks this value
and skips both local models. If a local model is introduced in this variant,
review this setting before relying on its first-call latency.

## Before deployment

At 2026-12-08 17:35 UTC, the previous one-idle-process worker's last 24-hour
average was about 596 MB RAM and 0.046 vCPU. A one-hour sample immediately
before deployment averaged 608 MB and 0.058 vCPU, with a higher transient peak.
Use a full 24-hour post-deployment window for a comparable cost projection.

## Local verification

- 21 Python unit tests passed.
- Import check: GPT-Live sets the preload variable to `0`; `cascade-rag`
  leaves it unset.
- An audio-mode LiveKit debugger session completed three spoken test turns:
  USG preparation contained the confirmed 16-hour fasting instruction; the
  echo question correctly said the clinic does not perform it and mentioned
  monthly cardiology consultation; the closing turn said goodbye. The
  debugger was stopped after testing.
- Dashboard typecheck, 30 tests and production build passed.

The debugger runs the agent locally and does not exercise SIP routing or
Railway's running container. Check registration and RAM after deployment.
