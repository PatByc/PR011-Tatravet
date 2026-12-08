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

## Deployment check

Commit `d8442f8` deployed successfully to the production LiveKit worker on
2026-12-07. The running image reports `_num_idle_processes = 1`, and the worker
registered with LiveKit at 17:22 UTC. No test call was placed during this
cost-reduction change, so first-call latency and concurrent-call behavior still
need observation on real calls.

## First complete 24 hours after deployment

`railway metrics -s 'PR011 LiveKit Agent' --since 1d --cpu --memory --json`
sampled at 2026-12-08 17:23 UTC. The window began after the worker registered
with the one-process configuration.

| Metric | Before | After | Change |
| --- | ---: | ---: | ---: |
| Average CPU | 0.1306 vCPU | 0.0457 vCPU | -65.0% |
| Average memory | 687.44 MB | 594.46 MB | -13.5% |

At Railway's published container rates of $10/GB-month for memory and
$20/vCPU-month for CPU, those averages imply approximately $9.49/month before
and $6.86/month after for the worker's CPU and memory. This is a $2.63/month
or 27.7% reduction if the new averages persist. It is an estimate, not the
invoice amount; network charges and other project services are excluded.
The current billing period contains both configurations, so compare a full
later period for an invoice-level result.
