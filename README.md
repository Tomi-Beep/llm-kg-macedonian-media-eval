# LLM navigation of a Macedonian media knowledge graph

The project tests whether an LLM can understand a Macedonian question, find relevant entities, navigate a supplied knowledge graph and answer with cited evidence.

The **full 2,000-question corpus** is the main benchmark. The first 101-question development iteration is complete, and a revised protocol is ready for another development run.

## Data and methods

The graph contains **19,060 entities, 35,102 edges and 57 relationship types**, covering film and music with documented Macedonian connections. Sources are mainly Wikidata and MusicBrainz, with Makfest and ZAMP records. Specific roles, identifiers, qualifications and provenance are preserved. `credited_to` is a generic recording credit; it does not establish a vocal or composer role.

The model proposes search terms and the question's goal, then selects starting entities from Python's matches. Every graph method uses that same model-selected start. Python returns requested relationships from the full graph. Graph answers select IDs from retrieved edges and cite the returned facts. Reference answers remain in the evaluator.

| Method | Process |
| --- | --- |
| `iterative` | Choose each next action after seeing retrieved evidence; maximum budgets 8, 16 and 32. |
| `one_plan` | Predict complete paths once, retrieve them, then answer. |
| `fixed_evidence_review` | Use the exact `one_plan` evidence and first answer, then review them to match iterative call counts where possible. |
| `question_only` | Answer from the model's knowledge using names. |

Scores cover confirmed entity accuracy across all attempts, complete cited proof on answerable questions, correct abstention, search/start selection, failures and cost. Names are resolved through unique normalized catalogue matches. Unresolved names are recorded as unconfirmed. The evaluator also compares iterative and review on questions with equal logical call counts. Accuracy is graph-relative and does not assess answer wording. Starting identities are separated across stages; other entities, sources and templates may overlap.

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

On FINKI's cluster, submit `sbatch run-cluster.sbatch` after installing requirements in `.venv`. It uses Ollama from `~/mk-claims-pilot`. Eight development questions compare 1, 2, 4 and 8 simultaneous questions, with a 20-minute processing limit per setting. The fastest reliable setting that fits on the GPU runs all 101 development questions in the same job. Progress is saved per question, and completed model failures are part of the scores. An interrupted server can resume missing questions at a smaller tested setting. Results, calibration and `evaluation/scores.json` are under `results/cluster-parallel-development-iteration/`. Resubmit the same command to resume. For the fresh 300-question check, use `sbatch run-cluster.sbatch data/development-check.json` after choosing settings.

## Checks and reports

The [quality report](results/graph-quality/report.md) documents source fidelity, structure, identity, scope, reference answers and reproducibility. These checks support dataset quality without requiring a second source for every fact. No manual annotation or review queue is required. Run `python audit-graph.py` to reproduce the audit.

The external comparison corroborates 850 proof relationships and completely covers 100 questions. This is an optional bonus check outside the main research evaluation; it does not filter the dataset, change splits or determine primary comparisons. Other cases retain their original source evidence; lack of external confirmation does not make them wrong. [Bonus results and question IDs](results/graph-quality/benchmark-verification.json)

The [research update](results/research-update.md) includes the first cluster run, its frozen inputs and outputs, and the revised comparison.

For a short Kaggle run, upload [the notebook](kaggle/kg-navigation-check.ipynb) privately, enable Internet and use T4 x2. Its inference cap is 30 minutes after setup. Refresh embedded inputs with `python kaggle/update-inputs.py`; commit graph changes first. The cap does not predict full-benchmark runtime.

[Македонски извештај](reports/project-report-mk.md) ([PDF](reports/project-report-mk.pdf)). `archive/` and `.cache/` are ignored by Git.
