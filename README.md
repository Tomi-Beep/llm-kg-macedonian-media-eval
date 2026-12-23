# LLM navigation of a Macedonian media knowledge graph

The project tests whether an LLM can understand a Macedonian question, find relevant entities, navigate a supplied knowledge graph and answer with cited evidence.

The **full 2,000-question corpus** is the main benchmark. Two 101-question development iterations are complete. Protocol v3 is ready for the next development run.

## Data and methods

The graph contains **19,060 entities, 35,102 edges and 57 relationship types**, covering film and music with documented Macedonian connections. Sources are mainly Wikidata and MusicBrainz, with Makfest and ZAMP records. Specific roles, identifiers, qualifications and provenance are preserved. `credited_to` is a generic recording credit; it does not establish a vocal or composer role.

The model proposes search terms, then selects starting entities from Python's grouped matches. Every graph method uses that same model-selected start. The iterative method chooses numbered, directed graph lookups and unseen pages. One-plan paths use directed predicate keys. Python returns the requested facts from the full graph. Graph methods use the same final-answer instructions, select IDs from retrieved edges and cite the returned facts. Reference answers remain in the evaluator.

| Method | Process |
| --- | --- |
| `iterative` | Choose each next action after seeing retrieved evidence; maximum budgets 8, 16 and 32. |
| `one_plan` | Predict complete paths once, retrieve them, then answer. |
| `fixed_evidence_review` | Use the exact `one_plan` evidence and first answer, then review them to match iterative call counts where possible. |
| `question_only` | Answer from the model's knowledge using names. |

The primary graph metric is correct entity selection with complete cited proof among answerable questions. Scores also cover confirmed entity accuracy, abstention, search/start selection, direction and repeated lookups, incomplete pagination, failures and cost. Names are resolved through unique normalized catalogue matches. The evaluator compares iterative and fixed review on questions with equal logical call counts. Starting identities are separated across stages. Accuracy is graph-relative.

## Main evaluation

All stages use the same full graph. The corpus contains 400 development and 1,600 held-out questions; one extra development diagnostic gives these stages:

| Stage | Questions | Purpose |
| --- | ---: | --- |
| Development iteration | 101 | 100 corpus questions plus the diagnostic; improve settings. |
| Development check | 300 | Check the chosen settings on fresh questions. |
| Held-out test | 1,600 | Final comparison after settings are fixed. |

Questions cover one- to four-hop paths, intersections and graph-relative insufficient evidence. All questions use uniform wording independent of answerability. The [split manifest](data/evaluation-splits.json) fixes stage membership.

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

On FINKI's cluster, submit `sbatch run-cluster.sbatch` after installing requirements in `.venv`. It uses Ollama from `~/mk-claims-pilot`. Eight development questions compare 1, 2, 4 and 8 parallel workers. The selected setting runs 24 paired diagnostic questions followed by the complete 101-question iteration. Completed questions are saved and resumable. Results are under `results/cluster-parallel-v3-development-iteration/`, including `diagnostic/scores.json` and `evaluation/scores.json`. Use `sbatch run-cluster.sbatch data/development-check.json` for the later 300-question check.

## Checks and reports

The [quality report](results/graph-quality/report.md) documents source fidelity, structure, identity, scope, reference answers and reproducibility. These checks support dataset quality without requiring a second source for every fact. No manual annotation or review queue is required. Run `python audit-graph.py` to reproduce the audit.

The external comparison corroborates 850 proof relationships and completely covers 100 questions. This is an optional bonus check outside the main research evaluation; it does not filter the dataset, change splits or determine primary comparisons. Other cases retain their original source evidence; lack of external confirmation does not make them wrong. [Bonus results and question IDs](results/graph-quality/benchmark-verification.json)

The [research update](results/research-update.md) includes versioned reports and frozen experimental results.

For a short Kaggle run, upload [the notebook](kaggle/kg-navigation-check.ipynb) privately, enable Internet and use T4 x2. Its inference cap is 30 minutes after setup. Refresh embedded inputs with `python kaggle/update-inputs.py`; commit graph changes first. The cap does not predict full-benchmark runtime.

[Македонски извештај](reports/project-report-mk.md) ([PDF](reports/project-report-mk.pdf)). `archive/` and `.cache/` are ignored by Git.
