# Initial pilot — catalogue-based navigation

The original 2,000-question corpus used a graph of 19,061 entities and 35,100 edges. The LLM received an entity catalogue and relationship schema for its assigned graph. Four methods were compared with iterative and review budgets of 8, 16 and 32.

Qwen3 4B Instruct on two Kaggle T4 GPUs completed an initial 64 trials with 19 truncated outputs. Adjusted context/output limits and bounded JSON lists eliminated technical failures in a second 64-trial run. The final technical check used four selected questions on two small graphs (181 nodes/613 edges and 258 nodes/686 edges), with 32 trials and 284.2 seconds of inference.

| Method | Budget | Correct / attempted | Supported / answerable | Unresolved names |
| --- | ---: | ---: | ---: | ---: |
| iterative | 8 | 2/4 | 1/3 | 0 |
| iterative | 16 | 4/4 | 2/3 | 0 |
| iterative | 32 | 4/4 | 2/3 | 0 |
| one_plan | - | 3/4 | 1/3 | 0 |
| fixed_evidence_review | 8 | 3/4 | 1/3 | 0 |
| fixed_evidence_review | 16 | 3/4 | 1/3 | 0 |
| fixed_evidence_review | 32 | 3/4 | 1/3 | 0 |
| question_only | - | 1/4 | N/A | 2 |

The four questions were selected for debugging. Correctness and complete cited proof are separate metrics. The full catalogue exceeded the model context; full-graph search was the next design problem.

[Recorded checks and inputs](../kaggle-check-2026-12-08/)

[Original report and repository snapshot](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/e09c404e51c858f5d06096556c38bcfa18be625c/results/research-update.md)
