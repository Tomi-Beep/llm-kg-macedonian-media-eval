# LLM navigation of a Macedonian media knowledge graph

Can a language model understand a Macedonian question, find its starting entities, navigate a factual media graph, and answer with supporting edges? The project compares adaptive navigation with a single predicted plan, repeated review of fixed evidence, and answering from the model's own knowledge.

The scope is film and music with a **documented Macedonian connection**. Related foreign collaborators remain in the graph where the sources connect them to eligible works. Worldwide digital availability alone does not establish eligibility.

## Dataset

| File | Contents |
| --- | --- |
| `data/media-knowledge-graph-expanded.json` | 19,060 entities, 35,102 edges, 57 relationship types. |
| `data/media-questions-expanded.json` | 2,000 automatically derived Macedonian questions: 400 development and 1,600 test. |
| `data/media-source-snapshots.zip` | Frozen source responses, identity registry, eligibility evidence, original seed data and fixed question cohort used for reconstruction. |
| `data/search-check-questions.json` | Four development questions for a short check using the full graph. |
| `data/development-iteration.json` | 100 corpus development questions plus the existing missing-credit diagnostic: 101 questions for improving prompts and settings. |
| `data/development-check.json` | 300 fresh development questions for checking the chosen setup. |
| `data/evaluation-splits.json` | Exact stage membership, category counts, identity rules and source hashes; points to the unchanged 1,600 test questions. |
| `data/benchmark-evidence.zip` | External factual records and extracted credit fields, with source links, retrieval provenance and checksums. |
| `data/verification-pages.json` | Automatically matched film/album source candidates; a candidate link alone is not confirmation. |

The corpus includes film credits, artists, release groups, editions, recordings, musical works, explicit musical roles and festival winners. Wikidata, MusicBrainz and the original documented media sources supply the assertions. The graph preserves source types, multiple types, aliases, original identifiers, qualifications, credit attributes and separate source assertions. A recording and the musical work it records are different nodes.

`credited_to` means the artist-credit attached to a recording. It does not establish that the artist composed it or performed a particular instrument. Explicit roles use specific relations such as `composed_by`, `lyrics_by`, `instrument_performance_by` and `vocal_performance_by`. Generic recording credits make up 10,612 edges (30.2%), but only 129 questions (6.45%) involve that relation.

No human annotations are required to build the corpus. These are **source assertions**, not independent verification of real-world truth. Unknown source types stay unknown. Missing evidence means missing in the graph, not that a real-world fact is false.

## Reconstruct the data

Run from the project folder using ordinary Python:

```powershell
python build-graph.py
python build-questions.py
python prepare-evaluation.py
```

These commands use the standard library and frozen inputs; they do not access the network. They replace the generated data files, so preserve any manual edits before rebuilding.

`collect-data.py` is the separate network collection step. It starts from the included source archive, downloads missing enrichment for its existing seed cohort, and updates the archive. Successful frozen responses are reused. The original seed collection and eligibility records are retained inside the ZIP; this is not a new unrestricted crawl of every Macedonian media source.

Question counts by category are 400 one-hop, 500 two-hop, 400 three-hop, 400 four-hop, 200 branching and 100 insufficient-evidence questions. The original automatic selection used uniquely named starts and queries with at most 20 accepted answers and 500 proof paths. The selected wording, formal queries and split assignments are now fixed in `question-membership.json` inside the archive. `build-questions.py` recomputes answers and complete proof paths from the rebuilt graph without resampling the cohort. It rejects references that depend on interpreting qualified assertions.

`resolve-sources.py` performs the targeted network lookups for missing source fields and the two official eligibility pages. The published archive already contains those responses; offline reconstruction does not need to rerun this script. Unknown types remain unknown where the sources provide no type.

Starting-entity identity groups are disjoint across development and test. Answer entities, intermediate entities, sources and templates can overlap because both splits query a shared graph. This is not an unseen-knowledge evaluation.

## Graph quality audit

Run `python audit-graph.py` locally to check the frozen graph, source records, independent endpoint rules, identity links, bounded domain connections, reference answers, split membership and isolated reconstruction. It uses only the standard library, writes `results/graph-quality/audit.json`, and does not call a model or modify the datasets.

All 35,102 active edges and their 70,050 source assertions match the saved source fields and applicable context. Every node has a documented Macedonian connection under the bounded audit rule. One source credit pointing to a Wikimedia list article was excluded and preserved in `excluded_assertions`. Three source-supported relationships were added; all question wording, queries, answers, proof paths and split membership remain unchanged. All 2,001 references agree with independent traversal, and all six generated datasets rebuild byte for byte. [Quality report and research basis](results/graph-quality/report.md) · [Audit results](results/graph-quality/audit.json)

Two hundred primary agent types remain unspecified, one endpoint-type check remains unresolved, and source agreement cannot certify every real-world fact. The report separates these limitations from resolved construction errors. **The larger benchmark remains unrun.** Earlier model results and their original input snapshots are preserved; they do not measure the corrected graph.

## External benchmark-fact checks

The 2,001 questions use **7,599 distinct proof relationships**. External comparisons corroborate **850**, while **6,749 remain unconfirmed**. Every saved proof fact is externally supported for **100 questions**; their original IDs and split assignments are listed in [the verification results](results/graph-quality/benchmark-verification.json). The graph and full question cohort remain unchanged. Unconfirmed cases receive a final automatic status and require no human review; they remain graph-relative questions rather than independently fact-confirmed cases.

The checks use film-archive role fields, original label credits, identifier-matched retail metadata and IMDb's official research files. Film/person identifiers are also checked against names, titles and release years. MusicBrainz responses only discover identifiers and external links. Known original/upstream matches are counted separately, and missing credits never establish that a fact is false. Undocumented shared source origins remain possible. [Rules, measurements and limitations](results/graph-quality/report.md#external-checks-of-benchmark-facts)

```powershell
python collect-evidence.py
python verify-film-ids.py
python verify-benchmark.py
```

The first two commands collect/check public reference data. The last runs offline using the published snapshots and [film comparison outcomes](results/graph-quality/film-id-checks.json). The scripts use only the standard library. Full webpage HTML and IMDb source files remain in the ignored local cache; source fingerprints and analysis outcomes are published. No model is called and no larger benchmark is started. The full corpus measures graph-relative navigation; stronger factual claims must use the automatically recorded support coverage.

Information courtesy of IMDb (https://www.imdb.com). Used with permission.

## Development and final evaluation

All stages query the **same full graph**. The question sets define when we may use a question to improve the setup.

| Stage | Questions | Purpose |
| --- | ---: | --- |
| Development iteration | 101 | Try prompts and settings, inspect search, start-selection, retrieval and answer mistakes. |
| Development check | 300 | Check the chosen setup on fresh questions, without tuning during that run. |
| Held-out test | 1,600 | Run the final benchmark after freezing the prompts, model, budgets, retrieval limits and scoring rules. |

Iteration contains 100 of the original 400 development questions and one existing additional missing-credit diagnostic. The other 300 original development questions form the check set. The original 2,000-question corpus and its 1,600 test questions are unchanged. The diagnostic is not added to the held-out test or counted as a new corpus annotation.

All seven corpus questions used in the recorded Kaggle pilots are in iteration. Questions sharing a starting identity stay together; branching questions also join their starting-identity groups. The rule uses original source IDs, or a single Wikidata ID when available, matching the corpus generator. Each stage contains every question category. Answers, intermediate entities, sources and templates can still overlap because the graph is shared; this is not an unseen-knowledge test.

`python prepare-evaluation.py` rebuilds the four-question check, both development subsets and the membership manifest. The allocation first reserves previously used starting groups for iteration, then selects whole remaining groups in deterministic hash order within category targets. The manifest records the exact resulting membership.

Run the stages **in order**, using the existing runner:

```powershell
python run-benchmark.py data/development-iteration.json development
python run-benchmark.py data/development-check.json development
python run-benchmark.py data/media-questions-expanded.json test
```

These commands are separate experiments, not a command sequence to launch unattended. Score each saved raw run with `score-results.py`. The new development subsets have been prepared and checked, but have not been run through the model. The Kaggle notebook still defaults to the four-question technical check. Its 30-minute cap and observed runtime do not establish how long these larger stages will take.

If the development check leads to another change, disclose that it informed development; do not describe it afterward as an untouched confirmation. Keep the held-out questions unused until the final setup is fixed.

## Four methods

The full graph stays in Python. Graph methods first read the question and propose names to search. Python searches all entity labels and aliases, and the model selects starting entities from the matches. It then receives the relationship schema and the available relationship types at selected entities. Edge endpoints appear only after retrieval. Only the question string enters prompts; reference starts, answers and proof paths stay in the evaluator.

| Method | Process |
| --- | --- |
| `iterative` | Search names, select a start, request a relationship, inspect returned edges, and choose another action or finish. It can search again and select additional starts. Tested at maximum budgets 8, 16 and 32. |
| `one_plan` | After searching and selecting starts, predict complete relationship paths once. Python executes the plan; the model answers from those edges. |
| `fixed_evidence_review` | Use a single predicted plan, then repeatedly review its fixed evidence. Total model calls match the corresponding iterative trial when enough calls remain for a final answer. |
| `question_only` | Answer using the model's own knowledge, without search results or retrieved evidence. |

Each question asks for one valid answer. Responses allow at most one answer entity and eight evidence IDs. A single plan can contain at most four paths, eight steps per path and 32 total steps. These limits cover the generated question structures; they do not supply correct IDs or relationships. The current model limits are 65,536 context tokens and 4,096 output tokens.

The fixed-evidence control matches **call count**, not token count or elapsed time. Search and selection take two calls; planning takes one more. The control is unavailable if matching the iterative call count leaves no final-answer call. A failed plan or model call can stop before the target call count. Failed trials and unavailable controls remain visible in the results; call matching applies to completed controls.

A budget counts navigation decisions **after two initial calls** (search terms and starting-entity selection). Search, start, expand, finish, invalid and repeated actions consume decisions. All calls, including the two initial calls, are counted in costs and review-control matching. The model may finish early. After exhausting the budget it receives one additional answer-only call. `one_plan` can propose at most 32 total relationship steps. An expansion can return multiple edges; budgets are not edge counts.

## Small Kaggle check

The recorded full-graph search check used the earlier 19,061-node, 35,100-edge graph. It completed all 32 trials: 178.5 seconds of setup and 127.2 seconds of inference, with no invalid actions, rejected plans or API/JSON/context/output failures. Search and start selection were correct in all 28 graph-method trials. Semantic answer and evidence mistakes remain. It has not been rerun on the corrected graph. [Full-graph results](results/full-graph-search-check/) and [current research update](results/research-update.md) separate these findings from the historical small-graph runs.

The current integration check asks **four development questions against the entire graph**, using the same full graph for every graph method. Two GPU workers split the questions into two groups; these are question groups, not separate graphs.

The subset covers a two-hop chain, an intersection, a four-hop chain and graph-relative missing evidence. Three questions come unchanged from the development set. The additional missing-vocal-credit question is automatically checked against the master graph. `prepare-evaluation.py` reconstructs the four-question file.

Search prefers case-insensitive exact labels or aliases; if there are none, it uses substring matches. It returns 20 candidates per page. Graph lookups return up to 40 edges per page, with at most 160 retrieved edges per trial. Results include the total and next page offset. Iterative navigation can request more pages; one-plan execution uses the first page of each lookup and records partial retrieval. A partial page cannot establish that a fact is absent. These are explicit retrieval limits, not graph partitions. There is no fuzzy spelling or automatic transliteration.

Four questions produce 32 method/budget trials: 12 iterative, 4 one-plan, 12 fixed-evidence review and 4 question-only. These are repeated conditions on four questions, not 32 independent questions. Earlier diagnostics used eight development questions covering all one- to four-hop levels. This is a technical check, not evidence for general model rankings or a completed evaluation of the 2,000-question corpus.

Upload [kaggle/kg-navigation-check.ipynb](kaggle/kg-navigation-check.ipynb) to a **private** Kaggle notebook. Enable Internet and select GPU T4 x2. Save and Run All. The notebook runs one question group per GPU, records the model digest and input hashes, and caps inference at 30 minutes **after setup**. Setup includes downloading the pinned full graph, Ollama and the model and warming both GPUs. The graph download is checked against its SHA-256 hash. Partial results are preserved if inference reaches the cap.

After changing the runner, scorer or check questions, refresh the notebook's embedded inputs before uploading. Commit graph changes first; this command also pins the graph download to its matching commit and checksum:

```powershell
python kaggle/update-inputs.py
```

Historically, the first eight-question run exposed 19 truncated outputs. The next eight-question run completed all 64 trials with no API, JSON, context-limit or output-limit failures. These runs are retained separately under `results/kaggle-check-2026-12-08/`; their frozen `inputs.zip` files preserve the exact code and batches used. The final four-question run completed all 32 trials without technical failures: 188.4 seconds of setup and 284.2 seconds of inference on two T4 GPUs. Completed fixed-evidence controls matched iterative call counts. [Raw runs and frozen inputs](results/kaggle-check-2026-12-08/), [computed summary](results/kaggle-check-2026-12-08/summary.json), and the [research update](results/research-update.md), [detailed Macedonian report](reports/project-report-mk.md) and [PDF export](reports/project-report-mk.pdf) are included. These are targeted development checks; semantic model mistakes remain in the scores.

Earlier checks above used full catalogues of small fixed graphs. They are historical results from a different input protocol. The current protocol searches the full graph and only shows candidates and retrieved neighborhoods, so the full catalogue does not need to fit in one prompt. The per-trial retrieval cap still limits evidence available to the model.

## Run locally

With Ollama installed and running:

```powershell
python -m pip install -r requirements.txt
ollama pull qwen3:4b-instruct-2507-q4_K_M
python run-benchmark.py
```

Use `.venv/Scripts/python.exe` instead of `python` for the existing Windows environment. The default is the four development questions in `data/search-check-questions.json`, using the full graph. The runner accepts a question-file path and split; for a later held-out run, use `python run-benchmark.py data/media-questions-expanded.json test`. That starts 1,600 questions and is not the short debugging check. Create a `results` folder if using the scripts outside a fresh checkout. The local runner has a per-call timeout; the overall 30-minute cap belongs to the Kaggle notebook.

The runner prints a unique raw results filename. Score that exact file:

```powershell
python score-results.py results/navigation-YOUR-RUN-TIMESTAMP.json
```

The scorer writes a separate timestamped file. It does not rewrite the raw model run.

## Data structures and code

`run-benchmark.py` is the model/navigation loop. Its four helpers call the model, search entity names, look up edges and list available relationships. `score-results.py` evaluates the saved run separately. The reconstruction scripts and `prepare-evaluation.py` create the inputs.

The master graph is one Python **dictionary**:

| Key | Python structure | Meaning |
| --- | --- | --- |
| `nodes` | Dictionary of dictionaries | Entity ID maps to its label, types, aliases and original source identifiers. |
| `relations` | Dictionary of dictionaries | Relationship name maps to its meaning and endpoint types. |
| `edges` | List of dictionaries | Each edge connects `from` to `to` through `relation`, with an `id` and source `assertions`. |
| `sources` | Dictionary of dictionaries | Source ID maps to URL, retrieval information and a frozen ZIP member. |
| `excluded_assertions` | List of dictionaries | Rejected source credits with their original edge, target record and exclusion reason; unavailable to graph navigation. |

The model sees structured edges, not prewritten evidence sentences. Retrieved edges retain `id`, `from`, `relation`, `to` and relevant assertion context. Full provenance remains in the master graph. Raw runs save the graph projection used by navigation and the master graph hash. Selecting direction `in` traverses an edge backwards without changing its stored direction.

The expanded questions file is a **list of dictionaries**. Each has `id`, `question` and `reference`. The reference contains a formal query, split, difficulty, acceptable answers and proof paths. `answers` is a list because several entities can be acceptable; each answer's `fact_paths` is a list of paths, each itself a list of edge IDs.

The check question file is also a list of question dictionaries. The runner always reads the full master graph separately. A search result is a dictionary with `candidates` (ID-to-node dictionary), `total` and `next_offset`. A graph lookup returns `edges` (a list of edge dictionaries), `total` and `next_offset`. It never reads reference starts to choose a navigation action.

## Outputs and scoring

Each raw run saves settings, model digest, source graph hash, retrieval limits, graph/question snapshots and a `results` list. Each trial saves exact prompts, raw replies, parsed actions, retrieved edges, final answer, stopping reason, tokens and elapsed time. Wrong valid choices are executed as requested. Invalid actions consume rounds; Python does not substitute gold selections.

JSON response schemas constrain the output structure. Remaining checks enforce graph access and budgets or identify technical failures. Model errors, output limits and context limits are reported separately from semantic mistakes.

Automatic scoring measures:

- Whether the proposed entity is an accepted answer, using IDs, exact names and documented aliases. A nonempty subset of accepted answers counts as correct if it contains no incorrect entity; this is not full answer-set recall.
- Whether cited retrieved edges contain a complete reference path for each proposed answer.
- Whether retrieval found a reference path, initial candidate recall, starting-entity selection, invalid actions, empty lookups and repeated expansions.
- Calls, tokens, time and budget exhaustion.

`correct_per_attempt` uses every attempted trial as its denominator. `accuracy` uses only automatically scored trials, so always read it with coverage, unresolved names and operational failures. Unresolved names are flagged rather than silently accepted. Evidence support is not an applicable comparison for `question_only`, which receives no evidence. Insufficient-evidence answers have no positive support-path score.

These scores assess entities and graph paths. They do not establish Macedonian fluency, real-world factual accuracy, or the correctness of free-text explanations. Equivalent proofs not in the saved references and unresolved names need separate adjudication if they are to receive additional credit.

## Archived work

`archive/` contains earlier code, pilot datasets, results and reports. It is ignored by Git. The active source ZIP includes the seed data required for reconstruction, so rebuilding does not depend on the ignored archive or `.cache`.
