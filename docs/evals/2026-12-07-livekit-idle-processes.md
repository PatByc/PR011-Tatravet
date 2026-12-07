# LiveKit worker idle-process reduction

On 2026-12-07, changed the Railway LiveKit worker from the SDK's default idle
process count to `num_idle_processes=1`. This keeps one process ready for a call.
Additional simultaneous calls may wait for a new process to start.

## Before deployment

`railway metrics -s 'PR011 LiveKit Agent' --since 1d --cpu --memory --json`
sampled at 2026-12-07 17:20 UTC:

| Metric | Last 24 hours, average |
| --- | ---: |
| CPU | 0.1306 vCPU |
| Memory | 687.44 MB |

The running worker had eight child job processes before this change. Compare
the same 24-hour averages after several full days with one idle process. Also
check worker registration and first-call latency before drawing a conclusion
about cost or caller experience. These averages are a baseline, not a savings
estimate.
