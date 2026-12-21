# Evaluation splits

The 2,000-question corpus was divided into three stages. One existing diagnostic question was added to the iteration set.

| Category | Iteration | Development check | Held-out test |
| --- | ---: | ---: | ---: |
| One hop | 20 | 60 | 320 |
| Two hops | 25 | 75 | 400 |
| Three hops | 20 | 60 | 320 |
| Four hops | 20 | 60 | 320 |
| Branching | 10 | 30 | 160 |
| Insufficient evidence | 6 | 15 | 80 |
| Total | 101 | 300 | 1,600 |

Starting identity groups were kept within a stage, including linked starts in branching questions. All stages use the full graph; intermediate entities, answers, sources and templates may overlap. Membership, category balance and reproducibility were checked. The new sets awaited model runs at this stage.

[Original split manifest](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/56cc849/data/evaluation-splits.json)

[Original report and repository snapshot](https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval/blob/56cc849b05a34a2fcf1a6531c3b62280eb525da3/results/research-update.md)
