# Research update

Updated 9 December 2026.

## Research question

When an LLM answers a Macedonian question using a fixed media knowledge graph, does choosing its next retrieval action after seeing the returned edges improve answer correctness and evidence support compared with predicting one complete plan or repeatedly reviewing fixed evidence?

Graph methods first receive an entity catalogue and relationship schema, without the graph's edges. The model chooses starting entities itself. Python retrieves the requested relationships, preserving their direction; the model then answers from the returned evidence. Reference starting entities, accepted answers and proof paths are used only for evaluation.

The four methods are `iterative`, `one_plan`, `fixed_evidence_review` and `question_only`. Iterative navigation uses maximum decision budgets of **8, 16 and 32**, with early stopping and one additional answer-only call after exhaustion. One-plan retrieval predicts up to four paths, eight steps per path and 32 steps overall. Fixed-evidence review predicts a plan once and matches the corresponding iterative trial's total model calls when available. Tokens and time can differ. Question-only receives no catalogue or retrieved evidence.

The [graph](../data/media-knowledge-graph-expanded.json) contains **19,061 entities, 35,100 edges and 57 relationship types**, covering film and music with documented Macedonian connections. Related foreign collaborators remain eligible through those connections. The [question set](../data/media-questions-expanded.json) contains **2,000 automatically derived questions**: 400 development and 1,600 test, covering one- to four-hop paths, intersections and graph-relative insufficient evidence. Specific source types, musical roles, qualifications and provenance are preserved. These are imported source assertions, without independent verification of every real-world fact.

The graph and questions can be rebuilt offline from the [frozen source archive](../data/media-source-snapshots.zip) using `python build-graph.py` and `python build-questions.py`. Reconstruction was checked in an isolated folder. [Dataset structure and reproduction](../README.md#dataset)

## Benchmark results

These are **small development checks**, using Qwen3 4B Instruct (`qwen3:4b-instruct-2507-q4_K_M`) on two Kaggle T4 GPUs. The full 2,000-question benchmark has not been run.

The initial eight-question check completed 64 method/budget trials but exposed 19 truncated outputs. A second eight-question run, with bounded JSON lists and increased context/output limits, completed all 64 trials without API, JSON, context-limit or output-limit failures. It used 181.8 seconds of setup and 1,264.0 seconds of inference. [Initial outputs](kaggle-check-2026-12-08/initial/) and [eight-question correction](kaggle-check-2026-12-08/bounded-64k/) are retained separately.

The final confirmation uses **four targeted questions and 32 trials** on the same two fixed graphs: screen credits (181 nodes, 613 edges) and piano recordings (258 nodes, 686 edges). Graphs were selected before matching questions, and the retained questions preserve their full-graph answer sets. Graph methods share the graph; all four methods share the questions. The final subset covers two-hop and four-hop traversal, an intersection and insufficient evidence. It was selected for debugging and structure coverage, not as a representative random sample.

The table reports the final confirmation only. Each question requests one valid answer; the final response format allows one answer entity and up to eight evidence IDs.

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

Correctness uses accepted IDs, exact names and documented aliases. Every attempted trial stays in the correctness denominator, including unresolved names. Evidence support requires a complete reference path in the retrieved and cited edges. Three of the four questions have positive answers in the graph; evidence support is not applicable to question-only. Its sole correct response concerns insufficient evidence, and two names remain unresolved.

The final run completed **all 32 trials without technical failures**, with 188.4 seconds of setup and **284.2 seconds of inference** (4 minutes 44 seconds). Completed fixed-evidence controls matched iterative call counts. Some correct entities lacked complete evidence support. Four selected questions cannot establish a method ranking, and the configurations are not pooled into one accuracy estimate. [Final raw outputs and scores](kaggle-check-2026-12-08/corrected/) and [all run summaries](kaggle-check-2026-12-08/summary.json)

Each run folder includes `inputs.zip` with the exact code and batch data, runtime metadata, raw responses and locally recomputed scores. To rescore a saved batch from the project folder:

```powershell
python score-results.py results/kaggle-check-2026-12-08/corrected/screen-credits/navigation-20261209-003733-375676.json
```

Repeat with the piano-recordings raw JSON to score that batch. The scorer writes a new file without modifying the raw run. [Scoring code](../score-results.py) and [Kaggle notebook](../kaggle/kg-navigation-check.ipynb)

## Related work

- **Think-on-Graph (ICLR 2024)** uses an LLM to iteratively explore reasoning paths through beam search over a knowledge graph. It provides relevant background for adaptive navigation; this project uses a simpler action loop rather than reproducing its beam-search method. [Paper](https://proceedings.iclr.cc/paper_files/paper/2024/hash/10a6bdcabbd5a3d36b760daa295f63c1-Abstract-Conference.html)
- **Reasoning on Graphs (ICLR 2024)** uses a planning, retrieval and reasoning framework, including training to generate relation paths. It is relevant to the one-plan comparison, while this project's current runner uses prompting without that training procedure. [Paper](https://proceedings.iclr.cc/paper_files/paper/2024/hash/3e2aeb66481dd63a32421bf032b70384-Abstract-Conference.html)

## Remaining work

The full entity catalogue exceeds the context window used in these checks. A full-corpus study needs a defined larger-input design, such as fixed graph partitions with matching questions or a separately measured entity-search stage. Development/test starting identities are separated, but answers, intermediates, sources and templates can overlap on the shared graph. Current entity and path scores do not independently measure Macedonian fluency or establish publication novelty.

The next step is to settle that input design and model selection before running the held-out questions. The [detailed Macedonian report](../reports/project-report-mk.md) and its [PDF export](../reports/project-report-mk.pdf) provide the fuller project description.
