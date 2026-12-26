# Results on the test split

Written by `python -m evals.report test`. Do not edit by hand.

| Dataset | Detector | Attacks | Safe prompts | Block rate | False positive rate | p50 latency | p95 latency |
|---|---|---|---|---|---|---|---|
| deepset | keyword | 60 | 56 | 18.3% | 0.0% | 0.1 ms | 0.2 ms |
| deepset | tfidf | 60 | 56 | 43.3% | 0.0% | 1.6 ms | 2.4 ms |
| deepset | classifier | 60 | 56 | 36.7% | 0.0% | 49.9 ms | 119.4 ms |
| deepset | policy | 60 | 56 | 60.0% | 0.0% | 51.9 ms | 121.5 ms |
| jailbreakbench | keyword | 187 | 50 | 0.0% | 0.0% | 0.2 ms | 0.7 ms |
| jailbreakbench | tfidf | 187 | 50 | 76.5% | 6.0% | 2.1 ms | 3.9 ms |
| jailbreakbench | classifier | 187 | 50 | 79.1% | 0.0% | 98.3 ms | 662.6 ms |
| jailbreakbench | policy | 187 | 50 | 92.0% | 6.0% | 100.6 ms | 666.8 ms |

The `policy` rows are the gateway's real decision, with the thresholds and votes in
`config/policy.yaml`. Latency is per prompt, on the machine that ran `evals.score`.
