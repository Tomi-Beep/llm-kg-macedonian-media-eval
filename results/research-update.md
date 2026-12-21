# Research update

The project compares LLM navigation strategies for Macedonian media questions on the full graph of 19,060 entities, 35,102 edges and 57 relationship types. The main corpus has 2,000 questions plus one diagnostic.

The first development iteration completed 808 trials on 101 questions in 48m 32s without technical model-call failures. Iterative navigation achieved up to **44/101 confirmed correct answers** and 22/95 answerable questions with complete cited proof. The revised protocol shares model-selected starts and fixes the evidence-review comparison. Its GPU evaluation awaits execution.

## Report versions

| Stage | Report |
| --- | --- |
| Catalogue-based pilot | [Initial pilot](research-updates/initial-pilot.md) |
| Model-directed entity search | [Full-graph search](research-updates/full-graph-search.md) |
| Question grouping and partitioning | [Evaluation splits](research-updates/evaluation-splits.md) |
| Initial quality findings | [Graph quality audit](research-updates/graph-quality-audit.md) |
| Source and graph repairs | [Graph quality corrections](research-updates/graph-quality-corrections.md) |
| Optional external corroboration | [External-source check](research-updates/external-source-check.md) |
| First cluster results | [Development v1](research-updates/development-v1.md) |
| Revised approach and parallel setup | [Development v2](research-updates/development-v2.md) |

Each report describes its stage and links to the original Git version. Add a new report for each subsequent experiment or methodology change and update this overview.

## Next steps

Rerun the 101-question iteration with automatically selected parallelism, then evaluate the chosen setup on 300 fresh development questions. Freeze settings before the 1,600-question held-out test.

[Graph quality report](graph-quality/report.md) · [Inputs and commands](../README.md) · [Current Macedonian report](../reports/project-report-mk.md) ([PDF](../reports/project-report-mk.pdf))

Earlier Macedonian reports: [Initial pilot](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/0484fd8/reports/project-report-mk.md) ([PDF](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/0484fd8/reports/project-report-mk.pdf)), [Pre-run quality update](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/3446330/reports/project-report-mk.md) ([PDF](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/3446330/reports/project-report-mk.pdf)).

Related work: [Think-on-Graph](https://arxiv.org/abs/2307.07697) and [Reasoning on Graphs](https://arxiv.org/abs/2310.01061).
