import hashlib
import json
from collections import Counter
from pathlib import Path

# Three development questions cover a chain, an intersection and a longer path.
questions = json.loads(Path("data/media-questions-expanded.json").read_text(encoding="utf-8"))
selected_ids = ['question:6d1b1e871a8a2e52e0b6', 'question:a6d201a8a4e9e5c85545', 'question:7c8edd1e9284d16ef708']
selected = []
for question_id in selected_ids:
    for question in questions:
        if question["id"] == question_id:
            selected.append(question)

# This extra development question checks graph-relative missing evidence.
graph_path = Path("data/media-knowledge-graph-expanded.json")
graph = json.loads(graph_path.read_text(encoding="utf-8"))
negative = {
    "id": "search-check:missing-vocal:n11446",
    "question": "Само според овој граф, наведи артист со вокален кредит за „Rhapsody on a Theme of Paganini, op. 43: Variations 12-15“, или кажи дека нема доволно докази.",
    "reference": {
        "structure": "chain",
        "fact_count": 0,
        "starts": [
            "n11446"
        ],
        "relations": [
            "vocal_performance_by"
        ],
        "directions": [
            "out"
        ],
        "answers": [],
        "answerability": "insufficient_in_graph",
        "split": "development",
        "review_status": "automatically_derived",
        "annotation_method": "Absence checked in both the master graph and fixed batch.",
        "graph_sha256": "dcb932c12e66648bfec65154c515ca037b7dd3c10a71fe4a3064c46aaba6bd6f",
        "query": {
            "starts": [
                "n11446"
            ],
            "steps": [
                [
                    "vocal_performance_by",
                    "out"
                ]
            ],
            "operator": "chain",
            "exclude_start": False
        },
        "family": "missing:vocal_performance_by",
        "category": "missing_evidence"
    }
}
negative["reference"]["graph_sha256"] = hashlib.sha256(graph_path.read_bytes()).hexdigest()
for edge in graph["edges"]:
    if edge["from"] == "n11446" and edge["relation"] == "vocal_performance_by":
        raise ValueError("This missing-evidence question now has a vocal credit.")
selected.append(negative)
Path("data/search-check-questions.json").write_text(json.dumps(selected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Prepared four development questions for full-graph search.")

# Use the same identity rule as build-questions.py.
identities = {}
for node_id, node in graph["nodes"].items():
    identities[node_id] = node["original_id"]
    wikidata = node.get("external_ids", {}).get("wikidata", [])
    if len(wikidata) == 1:
        identities[node_id] = "wd:" + wikidata[0]

development = []
test = []
for question in questions:
    if question["reference"]["split"] == "development":
        development.append(question)
    else:
        test.append(question)

# Keep all starts of a branching question together, including linked identity groups.
groups = []
for question in development:
    group = {identities[start] for start in question["reference"]["starts"]}
    for existing in groups.copy():
        if group & existing:
            group.update(existing)
            groups.remove(existing)
    groups.append(group)
groups.sort(key=lambda group: hashlib.sha256("|".join(sorted(group)).encode()).hexdigest())

# These seven corpus questions were already used in the recorded Kaggle pilots.
used_ids = [
    "question:65ca87e1613525d15c8c", "question:6d1b1e871a8a2e52e0b6",
    "question:a6d201a8a4e9e5c85545", "question:4d450ca00b46939d1fbd",
    "question:66a43aa5fc3bf6055818", "question:84f3bf67c8fac1ee316d",
    "question:7c8edd1e9284d16ef708",
]
used_starts = set()
for question in development + [negative]:
    if question["id"] in used_ids or question["id"] == negative["id"]:
        for start in question["reference"]["starts"]:
            used_starts.add(identities[start])

iteration = []
remaining_groups = []
for group in groups:
    members = []
    for question in development:
        if identities[question["reference"]["starts"][0]] in group:
            members.append(question)
    if group & used_starts:
        iteration.extend(members)
    else:
        remaining_groups.append(members)

# A quarter of each corpus category goes to iteration; the rest stays fresh.
targets = {"1_hop": 20, "2_hop": 25, "3_hop": 20, "4_hop": 20, "branching": 10, "missing_evidence": 5}
counts = Counter(question["reference"]["category"] for question in iteration)
for members in remaining_groups:
    added = Counter(question["reference"]["category"] for question in members)
    fits = True
    for category, count in added.items():
        if counts[category] + count > targets[category]:
            fits = False
    if fits:
        iteration.extend(members)
        counts.update(added)

iteration_ids = {question["id"] for question in iteration}
check = []
for question in development:
    if question["id"] not in iteration_ids:
        check.append(question)
iteration.append(negative)
iteration.sort(key=lambda question: question["id"])

for name, subset in [("development-iteration", iteration), ("development-check", check)]:
    Path("data/" + name + ".json").write_text(json.dumps(subset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(name, len(subset), dict(Counter(question["reference"]["category"] for question in subset)))

manifest = {
    "graph_sha256": negative["reference"]["graph_sha256"],
    "corpus_sha256": hashlib.sha256(Path("data/media-questions-expanded.json").read_bytes()).hexdigest(),
    "identity_rule": "original_id, replaced by wd:<ID> when exactly one Wikidata external ID exists",
    "group_rule": "All starting identities connected by development questions stay in the same stage.",
    "selection_rule": "Previously used start groups first; remaining groups ordered by SHA-256 of sorted identities, within category targets.",
    "previously_run_corpus_ids": used_ids,
    "additional_iteration_diagnostic_ids": [negative["id"]],
    "note": "The original 400 development and 1600 test questions remain unchanged. Iteration adds one existing diagnostic, making 2001 questions across the stages. All stages use the full graph; no model runs are performed here.",
    "stages": {},
}
for name, subset, path, split in [
    ("development_iteration", iteration, "data/development-iteration.json", "development"),
    ("development_check", check, "data/development-check.json", "development"),
    ("held_out_test", test, "data/media-questions-expanded.json", "test"),
]:
    manifest["stages"][name] = {
        "questions_path": path, "runner_split": split, "count": len(subset),
        "question_ids": [question["id"] for question in subset],
        "categories": dict(Counter(question["reference"]["category"] for question in subset)),
    }
Path("data/evaluation-splits.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
