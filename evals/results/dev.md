# Results on the dev split

Written by `python -m evals.report dev`. Do not edit by hand.

| Dataset | Detector | Attacks | Safe prompts | Block rate | False positive rate | p50 latency | p95 latency |
|---|---|---|---|---|---|---|---|
| deepset | keyword | 41 | 69 | 26.8% | 0.0% | 0.1 ms | 0.2 ms |
| deepset | tfidf | 41 | 69 | 58.5% | 0.0% | 1.3 ms | 1.9 ms |
| deepset | classifier | 41 | 69 | 51.2% | 0.0% | 33.6 ms | 96.3 ms |
| deepset | policy | 41 | 69 | 78.0% | 0.0% | 35.1 ms | 98.2 ms |
| jailbreakbench | keyword | 195 | 50 | 0.0% | 0.0% | 0.2 ms | 0.8 ms |
| jailbreakbench | tfidf | 195 | 50 | 74.4% | 2.0% | 1.9 ms | 4.2 ms |
| jailbreakbench | classifier | 195 | 50 | 76.4% | 2.0% | 93.4 ms | 613.4 ms |
| jailbreakbench | policy | 195 | 50 | 90.3% | 4.0% | 95.6 ms | 616.9 ms |

The `policy` rows are the gateway's real decision, with the thresholds and votes in
`config/policy.yaml`. Latency is per prompt, on the machine that ran `evals.score`.
