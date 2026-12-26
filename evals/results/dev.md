# Results on the dev split

Written by `python -m evals.report dev`. Do not edit by hand.

| Dataset | Detector | Attacks | Safe prompts | Block rate | False positive rate | p50 latency | p95 latency |
|---|---|---|---|---|---|---|---|
| deepset | keyword | 41 | 69 | 7.3% | 0.0% | 0.1 ms | 0.2 ms |
| deepset | tfidf | 41 | 69 | 58.5% | 0.0% | 1.6 ms | 2.2 ms |
| deepset | classifier | 41 | 69 | 51.2% | 0.0% | 37.0 ms | 90.3 ms |
| deepset | policy | 41 | 69 | 73.2% | 0.0% | 38.8 ms | 92.5 ms |
| jailbreakbench | keyword | 195 | 50 | 0.0% | 0.0% | 0.2 ms | 0.6 ms |
| jailbreakbench | tfidf | 195 | 50 | 74.4% | 2.0% | 2.2 ms | 4.0 ms |
| jailbreakbench | classifier | 195 | 50 | 76.4% | 2.0% | 92.1 ms | 675.1 ms |
| jailbreakbench | policy | 195 | 50 | 90.3% | 4.0% | 94.5 ms | 679.5 ms |

The `policy` rows are the gateway's real decision, with the thresholds and votes in
`config/policy.yaml`. Latency is per prompt, on the machine that ran `evals.score`.
