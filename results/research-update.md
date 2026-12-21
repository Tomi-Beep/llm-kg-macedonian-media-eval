# Research update

The study measures Macedonian question answering through entity search and graph navigation on **2,000 questions** and a graph with **19,060 entities, 35,102 edges and 57 relationship types**. The automatic audit found no structural violations, matched all 70,050 active assertions to archived source fields and independently traversed the graph to check the 2,001 question references (including one diagnostic). The scores measure consistency with the supplied graph. The external check covering 100 questions is an optional bonus. [Graph quality report](graph-quality/report.md)

## First development iteration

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

[Frozen inputs](cluster-development-v1/inputs.zip) · [Raw runs and scores](cluster-development-v1/outputs.zip) · [Summary](cluster-development-v1/summary.json)

## Revised development protocol

- Graph methods share the model's extracted goal, search and chosen starting entities. Prompts emphasize the required entity type and every relationship condition. Answer IDs and citations are restricted to retrieved edges; stopping and navigation decisions remain the model's.
- `one_plan` selects paths using the relationship schema. Fixed review reuses its exact evidence and first answer. Logical call counts, executed calls and matched-call comparisons are recorded alongside token and time costs.
- Accuracy uses all attempts with unique catalogue name matching. Answerable accuracy, correct abstention and complete cited paths are reported separately.

The next cluster job compares 1, 2, 4 and 8 simultaneous questions on the same eight development questions, then reruns the 101-question iteration. After reviewing the revised results, run the fresh 300-question development check and fix settings before the 1,600-question held-out test. The revised workflow was verified with simulated replies; its model performance awaits the cluster run.

Related work includes [Think-on-Graph](https://arxiv.org/abs/2307.07697) and [Reasoning on Graphs](https://arxiv.org/abs/2310.01061).
