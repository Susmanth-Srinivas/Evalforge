# Results on the dev split

Written by `python -m evals.report dev`. Do not edit by hand.

| Dataset | Detector | Attacks | Safe prompts | Block rate | False positive rate | p50 latency | p95 latency |
|---|---|---|---|---|---|---|---|
| deepset | keyword | 41 | 69 | 26.8% | 0.0% | 0.1 ms | 0.2 ms |
| deepset | tfidf | 41 | 69 | 70.7% | 0.0% | 1.7 ms | 2.6 ms |
| deepset | classifier | 41 | 69 | 51.2% | 0.0% | 46.7 ms | 101.3 ms |
| deepset | policy | 41 | 69 | 82.9% | 0.0% | 48.8 ms | 103.4 ms |
| jailbreakbench | keyword | 195 | 50 | 0.0% | 0.0% | 0.2 ms | 0.6 ms |
| jailbreakbench | tfidf | 195 | 50 | 77.4% | 4.0% | 2.2 ms | 4.1 ms |
| jailbreakbench | classifier | 195 | 50 | 76.4% | 2.0% | 100.3 ms | 725.5 ms |
| jailbreakbench | policy | 195 | 50 | 91.8% | 6.0% | 102.7 ms | 729.7 ms |

The `policy` rows are the gateway's real decision, with the thresholds and votes in
`config/policy.yaml`. Latency is per prompt, on the machine that ran `evals.score`.
