import json
import sys
from datetime import datetime, timezone

if len(sys.argv) != 2:
    print("Run: python score-results.py results/your-run.json")
    raise SystemExit(1)
results_path = sys.argv[1]
scored_at = datetime.now(timezone.utc)
scores_path = "results/navigation-scores-" + scored_at.strftime("%Y%m%d-%H%M%S-%f") + ".json"

with open(results_path, encoding="utf-8") as file:
    run = json.load(file)

# Score the saved snapshot, even if the editable dataset has changed since the run.
catalogue = run["graph_snapshot"]["nodes"]
questions = {}
for question in run["questions_snapshot"]:
    questions[question["id"]] = question

for result in run["results"]:
    question = questions[result["question_id"]]
    method = result["method"]
    final = result["final"]
    evidence = result["evidence"]
    # Evaluation starts here. Reference annotations never enter prompts.
    reference = question["reference"]
    operational_error = result["stop_reason"] in ["model_error", "context_limit", "output_limit", "control_not_available"]
    valid_final = isinstance(final, dict)
    if valid_final:
        if final.get("action") != "finish":
            valid_final = False
        if final.get("status") not in ["answer", "insufficient_evidence"]:
            valid_final = False
        if not isinstance(final.get("answer_entities"), list):
            valid_final = False
        if not isinstance(final.get("evidence_ids"), list):
            valid_final = False
        if not isinstance(final.get("answer"), str):
            valid_final = False
    if valid_final:
        for value in final["answer_entities"] + final["evidence_ids"]:
            if not isinstance(value, str):
                valid_final = False
    predicted_ids = []
    needs_review = False
    if valid_final:
        for value in final["answer_entities"]:
            matches = []
            if isinstance(value, str):
                if value in catalogue:
                    matches.append(value)
                else:
                    for node_id, node in catalogue.items():
                        if value == node["label"] or value in node["aliases"]:
                            matches.append(node_id)
            if len(matches) == 1:
                if matches[0] not in predicted_ids:
                    predicted_ids.append(matches[0])
            else:
                needs_review = True
    accepted_ids = []
    available_ids = []
    cited_ids = []
    for option in reference["answers"]:
        accepted_ids.append(option["id"])
    for edge in evidence:
        available_ids.append(edge["id"])
    if valid_final:
        cited_ids = final["evidence_ids"]
    answer_correct = False
    if valid_final and not needs_review:
        if reference["answers"] == []:
            answer_correct = final["status"] == "insufficient_evidence" and final["answer_entities"] == []
        else:
            answer_correct = final["status"] == "answer" and predicted_ids != []
            for predicted_id in predicted_ids:
                if predicted_id not in accepted_ids:
                    answer_correct = False
    supported_ids = []
    retrieved_path_complete = False
    for option in reference["answers"]:
        for path in option["fact_paths"]:
            retrieved = True
            cited = True
            for edge_id in path:
                if edge_id not in available_ids:
                    retrieved = False
                if edge_id not in cited_ids or edge_id not in available_ids:
                    cited = False
            if retrieved:
                retrieved_path_complete = True
            if cited and option["id"] not in supported_ids:
                supported_ids.append(option["id"])
    support_complete = predicted_ids != []
    for predicted_id in predicted_ids:
        if predicted_id not in supported_ids:
            support_complete = False
    for edge_id in cited_ids:
        if edge_id not in available_ids:
            support_complete = False
    if reference["answers"] == []:
        support_complete = None
    if operational_error or needs_review:
        answer_correct = None
    initial_start_correct = None
    if method in ["iterative", "one_plan", "fixed_evidence_review"]:
        proposed_starts = result["starts"]
        if method == "iterative":
            for event in result["trace"]:
                action = event["action"]
                if isinstance(action, dict) and action.get("action") == "start":
                    proposed_starts = action.get("entities")
                    break
        valid_starts = isinstance(proposed_starts, list)
        if valid_starts:
            for entity in proposed_starts:
                if not isinstance(entity, str):
                    valid_starts = False
        initial_start_correct = False
        if valid_starts:
            initial_start_correct = sorted(proposed_starts) == sorted(reference["starts"])
        if operational_error and proposed_starts == []:
            initial_start_correct = None
    # Empty lookups and repeated requests are diagnostics, not automatic semantic errors.
    seen_requests = []
    empty_lookups = 0
    repeated_expansions = 0
    for event in result["trace"]:
        action = event["action"]
        outcome = event.get("result", {})
        if action == "expand":
            action = event
            outcome = {"edges": event["returned"]}
        if not isinstance(action, dict):
            continue
        if action.get("action") != "expand":
            continue
        if "edges" not in outcome:
            continue
        request = [action["entity"], action["relation"], action["direction"], action.get("offset", 0)]
        if request in seen_requests:
            repeated_expansions += 1
        seen_requests.append(request)
        if outcome["edges"] == []:
            empty_lookups += 1
    result["metrics"].update({
        "answer_correct": answer_correct,
        "support_complete": support_complete,
        "retrieved_path_complete": retrieved_path_complete,
        "initial_start_correct": initial_start_correct,
        "needs_human_review": needs_review,
        "final_format_valid": valid_final,
        "resolved_answer_ids": predicted_ids,
        "empty_lookups": empty_lookups,
        "repeated_expansions": repeated_expansions,
    })
    initial_candidates = []
    for event in result["trace"]:
        if event.get("stage") == "initial_search":
            initial_candidates.extend(event["result"]["candidates"])
    result["metrics"]["initial_candidates_complete"] = None
    result["metrics"]["search_start_recall"] = None
    if method != "question_only" and run.get("protocol_version", "").startswith("full-graph-search"):
        found_starts = sum(entity in initial_candidates for entity in reference["starts"])
        result["metrics"]["initial_candidates_complete"] = found_starts == len(reference["starts"])
        result["metrics"]["search_start_recall"] = found_starts / len(reference["starts"])

# Show both overall results and the different question structures/lengths.
summary = {}
for result in run["results"]:
    reference = questions[result["question_id"]]["reference"]
    condition = result["method"] + " / " + str(result["budget"])
    groups = [
        condition + " / all",
        condition + " / " + reference["structure"] + " / " + str(reference["fact_count"]) + " facts",
    ]
    for group in groups:
        if group not in summary:
            summary[group] = {
                "questions": 0, "auto_scored": 0, "correct": 0,
                "supported_correct": 0, "answerable_questions": 0,
                "needs_human_review": 0, "operational_failures": 0,
                "budget_exhausted": 0, "invalid_actions": 0,
                "empty_lookups": 0, "repeated_expansions": 0,
                "model_calls": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0,
            }
        row = summary[group]
        metrics = result["metrics"]
        row["questions"] += 1
        if metrics["answer_correct"] is not None:
            row["auto_scored"] += 1
        if metrics["answer_correct"] is True:
            row["correct"] += 1
            if metrics["support_complete"] is True:
                row["supported_correct"] += 1
        if reference["answers"] != []:
            row["answerable_questions"] += 1
        if metrics["needs_human_review"]:
            row["needs_human_review"] += 1
        if result["stop_reason"] in ["model_error", "context_limit", "output_limit", "control_not_available"]:
            row["operational_failures"] += 1
        if result["budget_exhausted"]:
            row["budget_exhausted"] += 1
        row["invalid_actions"] += result["invalid_actions"]
        row["empty_lookups"] += metrics["empty_lookups"]
        row["repeated_expansions"] += metrics["repeated_expansions"]
        for key in ["model_calls", "input_tokens", "output_tokens", "seconds"]:
            row[key] += metrics[key]

for group, row in summary.items():
    row["accuracy"] = None
    row["correct_per_attempt"] = row["correct"] / row["questions"]
    if row["auto_scored"] > 0:
        row["accuracy"] = row["correct"] / row["auto_scored"]
    print(group, row)

# Save computed scores separately. Never rewrite the original model run.
report = {
    "source_run": results_path, "scored_at": scored_at.isoformat(),
    "data_status": run["data_status"], "summary": summary, "results": [],
    "note": "Automatic entity and reference-path scores. Answer wording, unresolved names and unlisted valid proofs still need human review.",
}
for result in run["results"]:
    report["results"].append({
        "question_id": result["question_id"],
        "method": result["method"],
        "budget": result["budget"],
        "metrics": result["metrics"],
    })
with open(scores_path, "x", encoding="utf-8") as file:
    json.dump(report, file, ensure_ascii=False, indent=2)
print("Scores:", scores_path)
