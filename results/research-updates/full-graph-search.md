# Full-graph search

Python retained the entire 19,061-node, 35,100-edge graph. The model proposed search terms, selected starting entities from matching names and aliases, then chose graph relationships. Search returned up to 20 candidates, expansion up to 40 edges per page, and each trial had a 160-edge limit. References were reserved for scoring.

An initial four-question Kaggle run exposed 14 placeholder-ID selections and 12 invalid plans. Restricting selection to returned candidate IDs corrected those issues. The corrected Qwen3 4B run on two T4 GPUs completed 32 trials without technical failures, with correct search and starting selection in all 28 graph-method trials. Inference took 127.2 seconds.

| Method | Budget | Correct / attempted | Supported / answerable | Unresolved names |
| --- | ---: | ---: | ---: | ---: |
| iterative | 8 | 1/4 | 1/3 | 0 |
| iterative | 16 | 1/4 | 0/3 | 0 |
| iterative | 32 | 1/4 | 1/3 | 0 |
| one_plan | - | 1/4 | 1/3 | 0 |
| fixed_evidence_review | 8 | 2/4 | 2/3 | 0 |
| fixed_evidence_review | 16 | 2/4 | 2/3 | 0 |
| fixed_evidence_review | 32 | 2/4 | 2/3 | 0 |
| question_only | - | 1/4 | N/A | 1 |

The model still made semantic errors on roles, longer paths and citations. These were four diagnostic questions. Pagination and the evidence limit were checked with simulated replies.

[Raw outputs and frozen inputs](../full-graph-search-check/)

[Original report and repository snapshot](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/3edd9623edbe955f6906d63187f1200e9488a2c6/results/research-update.md)
