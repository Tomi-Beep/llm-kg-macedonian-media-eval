# LLM navigation of a Macedonian media knowledge graph

Can a language model understand a Macedonian question, find its starting entities, navigate a factual media graph, and answer with supporting edges? The project compares adaptive navigation with a single predicted plan, repeated review of fixed evidence, and answering from the model's own knowledge.

The scope is film and music with a **documented Macedonian connection**. Related foreign collaborators remain in the graph where the sources connect them to eligible works. Worldwide digital availability alone does not establish eligibility.

## Dataset

| File | Contents |
| --- | --- |
| `data/media-knowledge-graph-expanded.json` | 19,061 entities, 35,100 edges, 57 relationship types. |
| `data/media-questions-expanded.json` | 2,000 automatically derived Macedonian questions: 400 development and 1,600 test. |
| `data/media-source-snapshots.zip` | Frozen source responses, identity registry, eligibility records and original seed data used to reconstruct the graph. |
| `data/evaluation-batches.json` | Two fixed graphs and four development questions for the small Kaggle integration check. |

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

Question counts by category are 400 one-hop, 500 two-hop, 400 three-hop, 400 four-hop, 200 branching and 100 insufficient-evidence questions. Answers and proof paths are computed from graph queries. The generator retains uniquely named starts and queries with at most 20 accepted answers and 500 proof paths. Questions depending on interpreting qualified assertions are excluded.

Starting-entity identity groups are disjoint across development and test. Answer entities, intermediate entities, sources and templates can overlap because both splits query a shared graph. This is not an unseen-knowledge evaluation.

## Four methods

Graph methods receive an **entity catalogue and relationship schema**, followed by the question. They initially receive no edges. Only the question string enters prompts; reference starts, answers and proof paths stay in the evaluator.

| Method | Process |
| --- | --- |
| `iterative` | Choose a start, request a relationship, inspect returned edges, and choose another action or finish. Tested at maximum budgets 8, 16 and 32. |
| `one_plan` | Predict starting entities and complete relationship paths once. Python executes the plan; the model answers from those edges. |
| `fixed_evidence_review` | Use a single predicted plan, then repeatedly review its fixed evidence. Total model calls match the corresponding iterative trial when that trial used at least two calls. |
| `question_only` | Answer using the model's own knowledge, without a catalogue or retrieved evidence. |

Each question asks for one valid answer. Responses allow at most one answer entity and eight evidence IDs. A single plan can contain at most four paths, eight steps per path and 32 total steps. These limits cover the generated question structures; they do not supply correct IDs or relationships. The current model limits are 65,536 context tokens and 4,096 output tokens.

The fixed-evidence control matches **call count**, not token count or elapsed time. It is unavailable if the iterative trial used only one call. A failed plan or model call can stop before the target call count. Failed trials and unavailable controls remain visible in the results; call matching applies to completed controls.

A budget counts navigation decisions, including the initial start and invalid or repeated actions. The model may finish early. After exhausting the budget it receives one additional answer-only call. `one_plan` can propose at most 32 total relationship steps. An expansion can return multiple edges; budgets are not edge counts.

## Small Kaggle check

The full corpus is retained. The current integration check uses two fixed graphs: screen credits (181 nodes, 613 edges, two questions) and piano recordings (258 nodes, 686 edges, two questions). Graphs are selected from source identities and relationships **before** matching development questions; they are not assembled from the gold answer paths. Matching requires the full-graph answer set to remain valid in the batch.

Graph methods use the same batch graph, and all four methods answer the same questions. The four confirmation questions cover two-hop and four-hop traversal, an intersection and graph-relative missing evidence. Three come from the development set; one missing-vocal-credit question is derived automatically with absence checked in both the batch and master graph.

Four questions produce 32 method/budget trials: 12 iterative, 4 one-plan, 12 fixed-evidence review and 4 question-only. These are repeated conditions on four questions, not 32 independent questions. Earlier diagnostics used eight development questions covering all one- to four-hop levels. This is a technical check, not evidence for general model rankings or a completed evaluation of the 2,000-question corpus.

Upload [kaggle/kg-navigation-check.ipynb](kaggle/kg-navigation-check.ipynb) to a **private** Kaggle notebook. Enable Internet and select GPU T4 x2. Save and Run All. The notebook runs one batch per GPU, records the model digest and input hashes, and caps inference at 30 minutes **after setup**. Setup includes downloading Ollama and the model and warming both GPUs. Partial results are preserved if inference reaches the cap.

After changing the runner, scorer or batch data, refresh the notebook's embedded inputs before uploading:

```powershell
python kaggle/update-inputs.py
```

The first eight-question run exposed 19 truncated outputs. The next eight-question run completed all 64 trials with no API, JSON, context-limit or output-limit failures. These runs are retained separately under `results/kaggle-check-2026-12-08/`; their frozen `inputs.zip` files preserve the exact code and batches used. The final four-question run completed all 32 trials without technical failures: 188.4 seconds of setup and 284.2 seconds of inference on two T4 GPUs. Completed fixed-evidence controls matched iterative call counts. [Raw runs and frozen inputs](results/kaggle-check-2026-12-08/), [computed summary](results/kaggle-check-2026-12-08/summary.json), and the [research update](results/research-update.md), [detailed Macedonian report](reports/project-report-mk.md) and [PDF export](reports/project-report-mk.pdf) are included. These are targeted development checks; semantic model mistakes remain in the scores.

The full entity catalogue exceeds the context window used for this check. Fewer questions reduce total runtime but do not reduce the size of each prompt. The small batches solve that issue for this check. A final full-corpus evaluation still needs an explicit input design, such as fixed partitions with matching questions or a separately evaluated catalogue-search stage.

## Run locally

With Ollama installed and running:

```powershell
python -m pip install -r requirements.txt
ollama pull qwen3:4b-instruct-2507-q4_K_M
python run-benchmark.py screen-credits
python run-benchmark.py piano-recordings
```

Use `.venv/Scripts/python.exe` instead of `python` for the existing Windows environment. The default batch is `screen-credits`. Create a `results` folder if using the scripts outside a fresh checkout. The local runner has a per-call timeout; the overall 30-minute cap belongs to the Kaggle notebook.

The runner prints a unique raw results filename. Score that exact file:

```powershell
python score-results.py results/navigation-YOUR-RUN-TIMESTAMP.json
```

The scorer writes a separate timestamped file. It does not rewrite the raw model run.

## Data structures and code

`run-benchmark.py` is the model/navigation loop. Its three helpers call the model, look up edges and list available relationships. `score-results.py` evaluates the saved run separately. The reconstruction scripts and `prepare-evaluation.py` create the inputs.

The master graph is one Python **dictionary**:

| Key | Python structure | Meaning |
| --- | --- | --- |
| `nodes` | Dictionary of dictionaries | Entity ID maps to its label, types, aliases and original source identifiers. |
| `relations` | Dictionary of dictionaries | Relationship name maps to its meaning and endpoint types. |
| `edges` | List of dictionaries | Each edge connects `from` to `to` through `relation`, with an `id` and source `assertions`. |
| `sources` | Dictionary of dictionaries | Source ID maps to URL, retrieval information and a frozen ZIP member. |

The model sees structured edges, not prewritten evidence sentences. Retrieved edges retain `id`, `from`, `relation`, `to` and relevant assertion context. Source provenance remains in the saved graph. Selecting direction `in` traverses an edge backwards without changing its stored direction.

The expanded questions file is a **list of dictionaries**. Each has `id`, `question` and `reference`. The reference contains a formal query, split, difficulty, acceptable answers and proof paths. `answers` is a list because several entities can be acceptable; each answer's `fact_paths` is a list of paths, each itself a list of edge IDs.

The batch file is a dictionary keyed by batch name. Each batch holds `graph`, `questions` and `selection`. The runner reads that batch directly. It never reads reference starts to choose a navigation action.

## Outputs and scoring

Each raw run saves settings, model digest, batch selection, graph/question snapshots and a `results` list. Each trial saves exact prompts, raw replies, parsed actions, retrieved edges, final answer, stopping reason, tokens and elapsed time. Wrong valid choices are executed as requested. Invalid actions consume rounds; Python does not substitute gold selections.

JSON response schemas constrain the output structure. Remaining checks enforce graph access and budgets or identify technical failures. Model errors, output limits and context limits are reported separately from semantic mistakes.

Automatic scoring measures:

- Whether the proposed entity is an accepted answer, using IDs, exact names and documented aliases. A nonempty subset of accepted answers counts as correct if it contains no incorrect entity; this is not full answer-set recall.
- Whether cited retrieved edges contain a complete reference path for each proposed answer.
- Whether retrieval found a reference path, starting-entity selection, invalid actions, empty lookups and repeated expansions.
- Calls, tokens, time and budget exhaustion.

`correct_per_attempt` uses every attempted trial as its denominator. `accuracy` uses only automatically scored trials, so always read it with coverage, unresolved names and operational failures. Unresolved names are flagged rather than silently accepted. Evidence support is not an applicable comparison for `question_only`, which receives no evidence. Insufficient-evidence answers have no positive support-path score.

These scores assess entities and graph paths. They do not establish Macedonian fluency, real-world factual accuracy, or the correctness of free-text explanations. Equivalent proofs not in the saved references and unresolved names need separate adjudication if they are to receive additional credit.

## Archived work

`archive/` contains earlier code, pilot datasets, results and reports. It is ignored by Git. The active source ZIP includes the seed data required for reconstruction, so rebuilding does not depend on the ignored archive or `.cache`.
