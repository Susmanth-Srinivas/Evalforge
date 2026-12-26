# Gateway latency

Written by `python -m scripts.benchmark`. Do not edit by hand.

| Guardrails | Requests | Blocked | p50 latency | p95 latency |
|---|---|---|---|---|
| off | 69 | 0 | 18.8 ms | 24.2 ms |
| on | 69 | 0 | 70.4 ms | 108.1 ms |

The guardrails add 51.6 ms at p50 and 83.9 ms at p95.

The prompts are the safe prompts of the deepset dev split, sent one at a time to a mock
model, on the machine that ran the script. Network time is not included.
