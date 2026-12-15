# Research update

## Research question

When an LLM answers a Macedonian question using a fixed media knowledge graph, does choosing its next retrieval action after seeing the returned edges improve answer correctness and evidence support compared with predicting one complete plan or repeatedly reviewing fixed evidence?

The full graph stays in Python. The model reads a question, proposes names to search, and selects starting entities from Python's matching labels and aliases. Python then shows the available relationship types at selected entities. The model requests a relationship and direction, sees the returned edges and neighboring entities, and decides what to do next. It can search again or navigate further before answering. Reference starting entities, accepted answers and proof paths enter scoring only.

The four methods are `iterative`, `one_plan`, `fixed_evidence_review` and `question_only`. Iterative navigation uses maximum decision budgets of **8, 16 and 32**, after two initial calls for search terms and start selection, with early stopping and one additional answer-only call after exhaustion. All calls count toward cost and review-control matching. One-plan retrieval predicts up to four paths, eight steps per path and 32 steps overall. Fixed-evidence review predicts a plan once and matches the corresponding iterative trial's total model calls when available. Tokens and time can differ. Question-only receives no search results or retrieved evidence. Search returns 20 candidates per page, graph lookups return up to 40 edges per page, and each trial retrieves at most 160 edges. Iterative navigation can request subsequent pages; one-plan execution takes the first page and records when retrieval is partial.

The [graph](../data/media-knowledge-graph-expanded.json) contains **19,060 entities, 35,102 edges and 57 relationship types**, covering film and music with documented Macedonian connections. Related foreign collaborators remain eligible through those connections. The [question set](../data/media-questions-expanded.json) contains **2,000 automatically derived questions**: 400 development and 1,600 test, covering one- to four-hop paths, intersections and graph-relative insufficient evidence. Specific source types, musical roles, qualifications and provenance are preserved. These are imported source assertions, without independent verification of every real-world fact.

The graph and questions can be rebuilt offline from the [frozen source archive](../data/media-source-snapshots.zip) using `python build-graph.py` and `python build-questions.py`. Reconstruction was checked in an isolated folder. [Dataset structure and reproduction](../README.md#dataset)

## Graph quality audit

The automatic audit applies domain-specific test-driven quality checks from the literature and compares stored assertions with frozen source records. It checks structure, source fidelity, type rules, identity mappings, domain connections, question references and reconstruction without calling a model. [Full methodology, findings and limitations](graph-quality/report.md) · [Machine-readable audit](graph-quality/audit.json) · [Script](../audit-graph.py)

All **35,102 active edges and 70,050 source assertions** match explicit source fields and applicable context. The older HTML credits now have field-level checks, richer responses replace 16 incomplete historical assertions, and three supported relationships were recovered. One Wikidata cast credit points to a Wikimedia list article; it was excluded from the usable graph while preserving its original record and reason. No benchmark question depends on it. This is a source-level contradiction that a copying check alone would miss.

Every retained node has a documented Macedonian connection under the bounded rule. The rule includes work-part links, precise contributor roles and two frozen official pages establishing Foltin's Bitola origin and Petrit Çeku's Ohrid Summer participation. It does not assign Macedonian nationality to foreign collaborators or expand their unrelated catalogues. The report documents these source-to-entity mappings and their limits.

All **2,001 reference queries** match independent traversal with fully source-supported proofs; all six generated input files rebuild byte for byte. The original 2,000 questions retain their IDs, wording, queries, accepted answers, proof paths and split assignments. The graph hashes were updated, and the 101/300/1,600 stage membership is unchanged. The fixed cohort is stored in the source archive so corrections do not silently select different questions.

Two hundred primary agent types remain unspecified because the sources lack sufficient typing; one direct lookup remains unavailable. One endpoint-type check is unresolved. There are also 62 explicit person-type agreements between linked Wikidata and MusicBrainz records, with no conflicts in that checked overlap. These narrow checks do not establish provider independence or the factual accuracy of every credit. **No larger benchmark was run.** The runner and scorer are unchanged, and previous model results retain their original inputs. The Kaggle template is prepared for the corrected graph but has not been executed with it.

## External corroboration of benchmark facts

All 2,001 question references were inventoried, covering **7,599 distinct proof relationships**. Comparisons with separately maintained publications corroborate **850 relationships**; **6,749 remain unconfirmed** under the automatic identity and role rules. The sources include BSF, Kino Tuškanac, AVIE's original credits, Deezer catalogue metadata and IMDb's official research files. IMDb comparisons also check title/year and person-name identity. MusicBrainz lookups supply discovery identifiers only and never count as independent confirmation.

All saved proof facts have external support for **100 questions**. A weaker measure finds at least one fully supported path for every accepted answer in **105 questions**. There are **1,800 answerable questions without complete proof-fact coverage** and **101 graph-relative insufficient-evidence cases**. The strict supported-question IDs and per-fact evidence are recorded automatically in the [verification results](graph-quality/benchmark-verification.json). No question, accepted answer, proof, stage membership or graph relationship was changed by this verification.

There are **71 relationships matching a source already cited upstream**; those matches are reported separately, with overlap possible when another source confirms the same relationship. The checks cannot rule out undocumented shared source origins, and they do not independently validate every attached qualifier or the Macedonian wording. Unconfirmed is not a finding of falsity. Missing principal credits, incomplete listings and failed requests remain inconclusive. Bandcamp access challenges supplied no accepted evidence and were not bypassed.

**No manual annotation or review stage is required.** Unsupported cases receive a final automatic unconfirmed status. The full corpus remains a graph-navigation benchmark; claims of externally corroborated factual answers must respect the measured support coverage. No universal factual-accuracy percentage is claimed.

[External-check methodology and reproduction](graph-quality/report.md#external-checks-of-benchmark-facts) · [Film identifier comparison](graph-quality/film-id-checks.json) · [Frozen external evidence](../data/benchmark-evidence.zip)

Copying correctness and factual correctness remain distinct. The earlier importer had missed two source relationships, which were repaired. The erroneous Wikimedia-list cast credit was copied faithfully from an incorrect upstream statement and was excluded. The external checks add corroboration beyond that import-fidelity audit; they do not erase the remaining uncertainty.

The new scripts use imperative standard-library code. The graph, benchmark runner and scorer are unchanged. Raw IMDb files and full webpage HTML remain in the ignored cache; only factual fields, comparison outcomes and source fingerprints are published. Information courtesy of IMDb (https://www.imdb.com). Used with permission.

**No new model run or larger benchmark was performed.**

## Full-graph search check

The recorded check used the **entire earlier 19,061-node, 35,100-edge graph** with four development questions: a two-hop chain, an intersection, a four-hop chain and graph-relative missing evidence. Two GPU workers split the questions, each loading the same full graph. These results precede the graph-quality corrections above. The full held-out evaluation remains unrun.

The first run completed 32 trials but exposed a prompt problem: 14 initial selections copied the literal placeholder `ID`, and 12 plan trials ended with invalid plans. Search had returned all required starting entities. The selection prompt now asks for actual candidate keys, and its response schema permits only IDs returned by search. This uses no reference answers or gold starts. [Initial run and exact inputs](full-graph-search-check/initial/)

The corrected private Kaggle run used Qwen3 4B Instruct on two T4 GPUs. It completed **all 32 trials with zero invalid actions, rejected plans, API failures, invalid JSON, context-limit failures or output-limit failures**. Setup took **178.5 seconds** and inference **127.2 seconds**, about five minutes combined. Initial search returned all reference starts, and selection chose the correct starts, in **28/28 graph-method trials**. These are repeated conditions on four questions. All 12 completed review controls matched their corresponding iterative trial's total model-call count. The largest observed input was 7,344 tokens with a 65,536-token context limit.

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

The counts measure accepted answer entities and complete cited reference paths, not the quality of the free-text Macedonian answer. Every attempted trial stays in the correctness denominator. One question-only response has an unresolved name. Only three questions have positive reference paths, so support is reported out of three. These four targeted debugging questions cannot establish a method ranking.

Semantic mistakes remain in the raw outputs. For example, the model follows `credited_to` and wrongly claims a vocal credit, even though only `vocal_performance_by` would establish that role. It also stops early on longer questions or supplies incomplete or unreceived citations. Larger maximum budgets do not force it to keep searching. These are measured model errors; Python does not replace choices or answers with gold values.

The real run retrieved at most 14 edges per trial and did not exercise pagination or the 160-edge ceiling. Separate **simulated local checks** exercised subsequent pages, the evidence limit, multi-step paths and matched calls; those checks are not real model performance results. The frozen run inputs preserve the graph and questions used for these scores.

[Corrected raw outputs, scores and frozen inputs](full-graph-search-check/corrected/) · [Both run summaries and hashes](full-graph-search-check/summary.json) · [Private Kaggle version](https://www.kaggle.com/code/tomibogoeski/kg-navigation-check?scriptVersionId=380401320)

Each folder preserves its exact input ZIP, notebook, environment metadata, raw responses and locally computed scores. Raw snapshots contain the full graph projection used by navigation, plus the SHA-256 hash of that run's master graph. The current scorer also supports the earlier catalogue-based files. The detailed Macedonian report and PDF below describe that earlier stage.

## Historical catalogue-based checks

These are **small development checks**, using Qwen3 4B Instruct (`qwen3:4b-instruct-2507-q4_K_M`) on two Kaggle T4 GPUs. The full 2,000-question benchmark has not been run.

The initial eight-question check completed 64 method/budget trials but exposed 19 truncated outputs. A second eight-question run, with bounded JSON lists and increased context/output limits, completed all 64 trials without API, JSON, context-limit or output-limit failures. It used 181.8 seconds of setup and 1,264.0 seconds of inference. [Initial outputs](kaggle-check-2026-12-08/initial/) and [eight-question correction](kaggle-check-2026-12-08/bounded-64k/) are retained separately.

The earlier final confirmation used **four targeted questions and 32 trials** on the same two fixed graphs: screen credits (181 nodes, 613 edges) and piano recordings (258 nodes, 686 edges). Graphs were selected before matching questions, and the retained questions preserve their full-graph answer sets. Graph methods share the graph; all four methods share the questions. The final subset covers two-hop and four-hop traversal, an intersection and insufficient evidence. It was selected for debugging and structure coverage, not as a representative random sample.

The table reports that historical small-graph confirmation only; it does not measure the new search protocol. Each question requests one valid answer; the final response format allows one answer entity and up to eight evidence IDs.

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

## Prepared evaluation stages

The 400 corpus development questions now have two reproducible subsets. All stages use the same full graph; the 1,600 held-out questions remain unchanged.

| Stage | Questions | Purpose |
| --- | ---: | --- |
| [Development iteration](../data/development-iteration.json) | 101 | Compare prompts and settings and inspect errors. |
| [Development check](../data/development-check.json) | 300 | Check the selected setup on fresh questions. |
| Held-out test | 1,600 | Run the final benchmark after freezing the setup. |

Iteration contains **100 corpus questions plus the existing additional missing-credit diagnostic** from the full-graph Kaggle check. It includes all seven corpus questions used in the recorded Kaggle pilots. The check contains the other 300 corpus development questions. There are 2,000 original corpus questions plus one supplementary diagnostic, rather than an enlarged held-out benchmark.

| Question category | Iteration | Fresh check | Held-out test |
| --- | ---: | ---: | ---: |
| One hop | 20 | 60 | 320 |
| Two hops | 25 | 75 | 400 |
| Three hops | 20 | 60 | 320 |
| Four hops | 20 | 60 | 320 |
| Branching | 10 | 30 | 160 |
| Insufficient evidence | 6 | 15 | 80 |

Questions sharing starting identities stay in the same stage. Branching questions connect their start groups, which are kept together. Identity grouping follows the corpus generator: original source identifier, replaced by the single Wikidata identifier when available. This prevents known starting-identity overlap under that rule, while intermediate entities, answers, sources and templates can overlap on the shared graph.

[Exact membership, grouping rules and hashes](../data/evaluation-splits.json) are recorded. `python prepare-evaluation.py` reconstructs the subsets offline. Membership, category balance, inclusion of recorded pilot questions, starting-identity separation and byte-identical regeneration were checked. **This step prepared the data; the new iteration and fresh-check sets still need model runs.** The four-question Kaggle results above remain the only full-graph model runs reported here.

## Remaining work

Full-graph search removes the requirement to place the entire catalogue in the prompt. Its quality now depends on search wording, candidate selection, relationship choices and evidence limits; the scorer records initial candidate recall separately from start selection and final answers. Exact labels and aliases are preferred, with substring search when no exact matches exist. Fuzzy matching and automatic transliteration are not implemented.

Development/test starting identities are separated, but answers, intermediates, sources and templates can overlap on the shared graph. Current entity and path scores do not independently measure Macedonian fluency or establish publication novelty. Four debugging questions cannot establish a method ranking. The held-out evaluation remains unrun.

Before the following model experiments, keep the [graph-quality findings and automatic external-support classifications](graph-quality/report.md#next-steps-before-model-evaluation) fixed. Report graph-relative navigation separately from externally corroborated factual coverage. There is no pending manual fact-review step. The larger benchmark remains on hold.

The next model steps are, in order:

1. Run the **101-question development iteration** set. Compare prompts and settings and inspect candidate search, starting-entity selection, retrieved paths, answers and citations separately.
2. Evaluate the chosen setup on the **300-question development check**. Keep settings fixed during this check. If its results lead to changes, acknowledge its use for development.
3. Freeze the model and prompts, budgets 8/16/32, retrieval limits and scoring rules, then run the **1,600 held-out questions**. Report each method and budget separately, including failures, answer correctness, evidence support and cost.

See the [stage commands and runtime caveats](../README.md#development-and-final-evaluation). The short Kaggle check does not establish the runtime or quality of these larger experiments.

The [detailed Macedonian report](../reports/project-report-mk.md) and its [PDF export](../reports/project-report-mk.pdf) describe the earlier catalogue-based stage; this Markdown update and the [README](../README.md) describe the current implementation.
