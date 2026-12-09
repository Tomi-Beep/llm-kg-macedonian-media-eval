import hashlib
import json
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
