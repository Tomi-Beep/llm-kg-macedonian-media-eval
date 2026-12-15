# Research update

The main study compares LLM navigation strategies on the **full 2,000-question Macedonian media benchmark**.

## Design and data

The model searches for entities, selects a starting point, requests graph relationships through Python and answers with retrieved evidence. The four methods are `iterative`, `one_plan`, `fixed_evidence_review` and `question_only`. Iterative budgets are 8, 16 and 32; fixed-evidence review matches model-call counts where possible, not tokens or time.

The graph has **19,060 entities, 35,102 edges and 57 relationship types**, mainly from Wikidata and MusicBrainz, with documented Macedonian film/music connections. Questions cover one- to four-hop reasoning, intersections and insufficient evidence in the graph.

| Main evaluation stage | Questions |
| --- | ---: |
| Development iteration | 101: 100 corpus questions plus one diagnostic |
| Development check | 300 |
| Held-out test | 1,600 |

All stages use the full graph. Starting identities are separated; other entities, sources and templates can overlap. [Inputs and commands](../README.md)

## Recorded technical check

Qwen3 4B Instruct on two Kaggle T4 GPUs completed **32 trials on four development questions**, with no technical failures. Search and start selection succeeded in all 28 graph-method trials. Setup took 178.5 seconds and inference 127.2 seconds.

| Method | Budget | Correct / attempted | Complete cited proof / answerable |
| --- | ---: | ---: | ---: |
| iterative | 8 | 1/4 | 1/3 |
| iterative | 16 | 1/4 | 0/3 |
| iterative | 32 | 1/4 | 1/3 |
| one_plan | — | 1/4 | 1/3 |
| fixed_evidence_review | 8 | 2/4 | 2/3 |
| fixed_evidence_review | 16 | 2/4 | 2/3 |
| fixed_evidence_review | 32 | 2/4 | 2/3 |
| question_only | — | 1/4 | N/A |

These are repeated conditions on four questions, not a representative evaluation. Semantic answer/citation errors remain. The run used the earlier 19,061-node, 35,100-edge graph and has not been repeated on the corrected graph. [Raw outputs and frozen inputs](full-graph-search-check/corrected/) · [Earlier checks](kaggle-check-2026-12-08/)

## Quality and status

The automatic audit found no structural violations, matched all 70,050 active assertions to archived source fields, checked all 2,001 references and reproduced six generated inputs byte for byte. Importer omissions were repaired; an incorrect upstream cast credit was excluded. Source fidelity and real-world correctness are separate checks. [Methodology and limitations](graph-quality/report.md)

The external comparison corroborates 850 of 7,599 proof relationships, fully covering 100 questions. It is an optional bonus check outside the main research evaluation, not a prerequisite, dataset filter or basis for primary method comparisons. Unconfirmed cases retain their original source support and remain in the main benchmark; no manual review is pending. [Detailed bonus results](graph-quality/benchmark-verification.json)

**The larger benchmark remains unrun.** The planned sequence remains development iteration, fresh development check, then the held-out test after settings are fixed. Main results will measure graph-relative navigation on the full assigned question sets.

Related navigation research: [Think-on-Graph](https://proceedings.iclr.cc/paper_files/paper/2024/hash/10a6bdcabbd5a3d36b760daa295f63c1-Abstract-Conference.html) and [Reasoning on Graphs](https://proceedings.iclr.cc/paper_files/paper/2024/hash/3e2aeb66481dd63a32421bf032b70384-Abstract-Conference.html).
