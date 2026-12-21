# Development iteration — protocol v1

Qwen3 4B Instruct completed 808 trials on 101 development questions using an A100 GPU on FINKI's cluster. The job took 48m 32s, including setup and a separate four-question check. All 3,178 development model calls completed without API, context or output-limit errors.

| Method | Budget | Confirmed correct / 101 | Correct with complete cited proof / 95 answerable |
| --- | ---: | ---: | ---: |
| iterative | 8 | 44 (43.6%) | 20 |
| iterative | 16 | 44 (43.6%) | 22 |
| iterative | 32 | 43 (42.6%) | 20 |
| one_plan | — | 31 (30.7%) | 13 |
| fixed_evidence_review | 8 | 31 (30.7%) | 14 |
| fixed_evidence_review | 16 | 30 (29.7%) | 14 |
| fixed_evidence_review | 32 | 30 (29.7%) | 14 |
| question_only | — | 7 (6.9%) | — |

Six questions have insufficient evidence in the graph. Six of the seven confirmed question-only answers were abstentions; 20 name responses remain unconfirmed. The new scoring rules reproduce the same correct-answer and complete-proof totals.

- Search found the expected candidates for 98/101 questions; initial selection matched 93/101.
- At budget 16, iterative answered 18/20 one-hop, 1/20 three-hop and 1/20 four-hop questions. It retrieved a complete reference path for 33/95 answerable questions, with 22 correct and completely cited. It never exhausted its budget and often stopped at an intermediate entity.
- The original fixed review generated different plans from `one_plan` on 23 questions and different evidence sets on seven. Its call counts matched iterative on 90/101 questions at each budget.

[Frozen inputs](../cluster-development-v1/inputs.zip) · [Raw runs and scores](../cluster-development-v1/outputs.zip) · [Summary](../cluster-development-v1/summary.json)

[Original report and repository snapshot](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/aa9fb60365d06332f05a4d2b973cf2d06b50f30d/results/research-update.md)
