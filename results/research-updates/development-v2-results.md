# Development iteration — v2 results

Qwen3 4B Instruct completed 808 trials on the same 101 development questions and full graph as v1. After calibration, eight parallel questions completed the evaluation in 21m 37s. Of 2,747 executed model calls, one reached the generation limit.

| Method (budgets 8 / 16 / 32) | Correct / 101 | Correct with complete cited proof / 95 |
| --- | ---: | ---: |
| iterative | 39 / 40 / 39 | 26 / 27 / 25 |
| one_plan | 22 | 10 |
| fixed_evidence_review | 22 / 22 / 22 | 10 / 10 / 10 |
| question_only | 6 | — |

At budget 16, iterative improved on three-hop questions (1/20 to 7/20) and complete cited proof (22 to 27), while one-hop accuracy fell from 18/20 to 10/20. It made 165 empty or invalid requests (162 empty lookup results), including 123 where the opposite direction contained edges, and 106 repeated requests. The planner returned 55 empty plans, including 50 answerable questions. Fixed review shared the planned evidence and draft for all questions. Its 276 additional calls at budget 16 produced no correctness changes.

All six confirmed question-only answers were abstentions. Subsequent inspection found answerability-specific wording in the missing-evidence questions, so abstention scores require the corrected question presentation.

[Frozen inputs](../cluster-development-v2/inputs.zip) · [Raw runs, scores and calibration](../cluster-development-v2/outputs.zip) · [Protocol](development-v2.md)
