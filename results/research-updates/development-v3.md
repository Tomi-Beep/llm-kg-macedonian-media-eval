# Development iteration — protocol v3

- The 100 missing-evidence corpus questions previously contained an answerability-specific prefix and instruction. Uniform wording now applies to all 2,000 questions and the extra diagnostic. All IDs, references and split memberships are preserved. The audit finds zero such markers, all five missing-evidence templates have answerable counterparts, and the six generated inputs rebuild identically.
- The model selects numbered, directed relationship lookups and unseen pages. It can explicitly check an absent relationship. Specific predicates and entity types are retained. One-plan paths use directed predicate keys and require a proposal when a starting entity is available. All graph methods use a common final-answer stage.
- The primary metric is a correct entity with a complete cited proof among answerable questions. Scores also track answer accuracy, incorrect abstentions, verified direct absence checks, opposite-direction and repeated lookups, incomplete pagination, failures and costs.
- A paired 24-question diagnostic uses shared model-selected starts. It compares raw versus numbered lookup requests at iterative budget 16 and optional versus required plans with the same directed schema. The main 101-question iteration then uses the numbered/required protocol at budgets 8, 16 and 32. Calibration and both stages run in one cluster job.

With the correct reference path, the bounded static executor can retrieve a proof for 95/95 answerable iteration questions, 282/285 development-check questions and 1,503/1,520 held-out questions. These are offline capacity checks. The first-page and 160-edge limits are retained for comparison, with incomplete retrieval recorded.

The runner and scorer completed simulated trials across all six question categories. The paired diagnostic and main evaluation await GPU execution. Next, review v3 development results, run the 300-question check and freeze settings for the 1,600-question test.

Related work: [Think-on-Graph](https://arxiv.org/abs/2307.07697), [Reasoning on Graphs](https://arxiv.org/abs/2310.01061), [Graph-Constrained Reasoning](https://proceedings.mlr.press/v267/luo25t.html) and [GrailQAbility](https://aclanthology.org/2023.acl-long.576/).
