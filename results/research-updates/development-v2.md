# Development iteration — protocol v2

- Graph methods share the model's extracted goal, search and chosen starting entities. Prompts emphasize the required entity type and every relationship condition. Answer IDs and citations are restricted to retrieved edges; stopping and navigation decisions remain the model's.
- `one_plan` selects paths using the relationship schema. Fixed review reuses its exact evidence and first answer. Logical call counts, executed calls and matched-call comparisons are recorded alongside token and time costs.
- Accuracy uses all attempts with unique catalogue name matching. Answerable accuracy, correct abstention and complete cited paths are reported separately.

The next cluster job compares 1, 2, 4 and 8 simultaneous questions on the same eight development questions, then reruns the 101-question iteration. After reviewing the revised results, run the fresh 300-question development check and fix settings before the 1,600-question held-out test. The revised workflow was verified with simulated replies; its model performance awaits the cluster run.

[Protocol code](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/aa9fb60/run-benchmark.py) · [Cluster launcher](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/aa9fb60/run-cluster.py)

[Original report and repository snapshot](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/aa9fb60365d06332f05a4d2b973cf2d06b50f30d/results/research-update.md)
