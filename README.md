# LLM navigation of a Macedonian media knowledge graph

The project tests whether an LLM can understand a Macedonian question, find relevant entities, navigate a supplied knowledge graph and answer with cited evidence.

**The full 2,000-question dataset remains the main benchmark.** The larger benchmark has not been run.

## Data and methods

The graph contains **19,060 entities, 35,102 edges and 57 relationship types**, covering film and music with documented Macedonian connections. Sources are mainly Wikidata and MusicBrainz, with Makfest and ZAMP records. Specific roles, identifiers, qualifications and provenance are preserved. `credited_to` is a generic recording credit; it does not establish a vocal or composer role.

The model proposes search terms, selects entities from Python's matches and chooses relationships to retrieve. The full graph stays in Python; reference answers and starting entities never guide model actions.

| Method | Process |
| --- | --- |
| `iterative` | Choose each next action after seeing retrieved evidence; maximum budgets 8, 16 and 32. |
| `one_plan` | Predict complete paths once, retrieve them, then answer. |
| `fixed_evidence_review` | Review one plan's fixed evidence, matching iterative model-call counts where possible. |
| `question_only` | Answer without graph access. |

Scores cover answer entities, complete cited proof paths, search/start selection, failures and cost. They measure answers according to the supplied graph, not universal real-world truth or Macedonian fluency. Starting identities are separated across evaluation stages; answers, intermediates, sources and templates can overlap.

## Main evaluation

All stages use the same full graph. The corpus contains 400 development and 1,600 held-out questions; one extra development diagnostic gives these stages:

| Stage | Questions | Purpose |
| --- | ---: | --- |
| Development iteration | 101 | 100 corpus questions plus the diagnostic; improve settings. |
| Development check | 300 | Check the chosen settings on fresh questions. |
| Held-out test | 1,600 | Final comparison after settings are fixed. |

Questions cover one- to four-hop paths, intersections and graph-relative insufficient evidence. Missing evidence means absent from this graph, not false in reality. The [split manifest](data/evaluation-splits.json) fixes stage membership.

## Run and rebuild

With Ollama installed and running, the default is the four-question technical check:

```powershell
python -m pip install -r requirements.txt
ollama pull qwen3:4b-instruct-2507-q4_K_M
python run-benchmark.py
python score-results.py results/navigation-YOUR-RUN-TIMESTAMP.json
```

Score the filename printed by the runner. For later main evaluation, run each stage separately:

```powershell
python run-benchmark.py data/development-iteration.json development
python run-benchmark.py data/development-check.json development
python run-benchmark.py data/media-questions-expanded.json test
```

Offline reconstruction replaces generated inputs using the frozen [source archive](data/media-source-snapshots.zip):

```powershell
python build-graph.py
python build-questions.py
python prepare-evaluation.py
```

Use `.venv/Scripts/python.exe` for the existing Windows environment. Preserve manual data edits before rebuilding.

## Checks and reports

The [quality report](results/graph-quality/report.md) documents source fidelity, structure, identity, scope, reference answers and reproducibility. These checks support dataset quality without requiring a second source for every fact. No manual annotation or review queue is required. Run `python audit-graph.py` to reproduce the audit.

The external comparison corroborates 850 proof relationships and completely covers 100 questions. This is an optional bonus check outside the main research evaluation; it does not filter the dataset, change splits or determine primary comparisons. Other cases retain their original source evidence; lack of external confirmation does not make them wrong. [Bonus results and question IDs](results/graph-quality/benchmark-verification.json)

The [research update](results/research-update.md) summarizes the recorded small Kaggle check. Its historical inputs and raw outputs are preserved; it does not establish a method ranking or measure the corrected graph.

For a short Kaggle run, upload [the notebook](kaggle/kg-navigation-check.ipynb) privately, enable Internet and use T4 x2. Its inference cap is 30 minutes after setup. Refresh embedded inputs with `python kaggle/update-inputs.py`; commit graph changes first. The cap does not predict full-benchmark runtime.

[Македонски извештај](reports/project-report-mk.md) ([PDF](reports/project-report-mk.pdf)). `archive/` and `.cache/` are ignored by Git.
