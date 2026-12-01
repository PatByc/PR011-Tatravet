# Future plans

## Optimize instructions if the retrieval-backed LiveKit agent returns

The `livekit-agent-v1.0.0` release passed the shared behavioral prompt to both GPT-Live and the GPT-5.4 mini Responses backend on delegated turns. The two models received different addenda, and the approved FAQ facts were retrieved from Upstash rather than duplicated in either prompt. Repeating the entire shared behavioral prompt was functional but used more backend context than necessary.

If this retrieval-backed version is restored or developed further, give GPT-Live the speaking rules and delegation policy, and give GPT-5.4 mini only the safety, FAQ-tool, relevance, and callback rules it needs. Keep the existing urgent-referral behavior. Measure prompt tokens, delegated-turn latency, and cost, then repeat the USG/RTG follow-up, unknown-fact, urgent-referral, and farewell tests before deploying the change.

The current prompt-injected V4 test variant already separates voice and backend instructions; this item concerns the tagged retrieval-backed baseline.
