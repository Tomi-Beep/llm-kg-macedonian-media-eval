import json
import sys
import unicodedata
from datetime import datetime, timezone

if len(sys.argv) not in [2, 3]:
    print("Run: python score-results.py results/your-run.json [scores.json]")
    raise SystemExit(1)
results_path = sys.argv[1]
scored_at = datetime.now(timezone.utc)
scores_path = sys.argv[2] if len(sys.argv) == 3 else "results/navigation-scores-" + scored_at.strftime("%Y%m%d-%H%M%S-%f") + ".json"

with open(results_path, encoding="utf-8") as file:
    run = json.load(file)

# Use the graph and references saved with this run.
catalogue = run["graph_snapshot"]["nodes"]
questions = {question["id"]: question for question in run["questions_snapshot"]}
connections = set()
for edge in run["graph_snapshot"]["edges"]:
    connections.add((edge["from"], edge["relation"], "out"))
    connections.add((edge["to"], edge["relation"], "in"))


def normalized_name(name):
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


# Resolve names only if they identify a unique node in the entire catalogue.
names = {}
for entity, node in catalogue.items():
    for name in [node["label"]] + node["aliases"]:
        names.setdefault(normalized_name(name), set()).add(entity)

technical_errors = ["model_error", "context_limit", "output_limit"]
trials = {}
for result in run["results"]:
    question = questions[result["question_id"]]
    reference = question["reference"]
    method = result["method"]
    final = result["final"]
    technical_failure = result["stop_reason"] in technical_errors
    for call in result["calls"]:
        if call["error"] in technical_errors:
            technical_failure = True

    valid_final = isinstance(final, dict)
    if valid_final:
        valid_final = (
            final.get("action") == "finish"
            and final.get("status") in ["answer", "insufficient_evidence"]
            and isinstance(final.get("answer_entities"), list)
            and isinstance(final.get("evidence_ids"), list)
            and isinstance(final.get("answer"), str)
        )
    if valid_final:
        for value in final["answer_entities"] + final["evidence_ids"]:
            if not isinstance(value, str):
                valid_final = False
        if final["status"] == "answer" and len(final["answer_entities"]) != 1:
            valid_final = False
        if final["status"] == "insufficient_evidence" and final["answer_entities"]:
            valid_final = False

    predicted_ids = []
    name_resolution = None
    if valid_final and final["status"] == "answer":
        value = final["answer_entities"][0]
        if value in catalogue and method != "question_only":
            predicted_ids = [value]
            name_resolution = "id"
        else:
            matches = names.get(normalized_name(value), set())
            if len(matches) == 1:
                predicted_ids = list(matches)
                name_resolution = "unique_name"
            elif matches:
                name_resolution = "ambiguous_name"
            else:
                name_resolution = "unmapped_name"

    accepted_ids = {option["id"] for option in reference["answers"]}
    answerable = bool(accepted_ids)
    answer_correct = False
    if valid_final and not technical_failure:
        if answerable:
            answer_correct = final["status"] == "answer" and len(predicted_ids) == 1 and predicted_ids[0] in accepted_ids
        else:
            answer_correct = final["status"] == "insufficient_evidence"

    available_ids = {edge["id"] for edge in result["evidence"]}
    cited_ids = set(final["evidence_ids"]) if valid_final else set()
    unavailable_citations = len(cited_ids - available_ids)
    retrieved_path_complete = False
    support_complete = False
    for option in reference["answers"]:
        for path in option["fact_paths"]:
            proof = set(path)
            if proof <= available_ids:
                retrieved_path_complete = True
                if option["id"] in predicted_ids and proof <= cited_ids and unavailable_citations == 0 and answer_correct:
                    support_complete = True
    if not answerable or method == "question_only":
        support_complete = None

    initial_start_correct = None
    initial_candidates_complete = None
    search_start_recall = None
    if method != "question_only":
        initial_starts = result.get("initial_starts", result["starts"])
        initial_candidates = set()
        for event in result["trace"]:
            if event.get("stage") == "initial_search":
                initial_candidates.update(event["result"]["candidates"])
            if event.get("stage") == "initial_selection":
                initial_starts = list(event["result"].get("selected_entities", {}))
        expected_starts = set(reference["starts"])
        initial_start_correct = set(initial_starts) == expected_starts
        if run.get("protocol_version", "").startswith("full-graph-search"):
            found_starts = len(expected_starts & initial_candidates)
            initial_candidates_complete = found_starts == len(expected_starts)
            search_start_recall = found_starts / len(expected_starts)

    empty_lookups = 0
    repeated_expansions = 0
    opposite_direction_lookups = 0
    checked_absence = False
    remaining_pages = {}
    seen_requests = []
    navigation_actions = 0
    for event in result["trace"]:
        action = event["action"]
        outcome = event.get("result", {})
        if "round" in event and (not isinstance(action, dict) or action.get("action") not in ["finish", "stop"]):
            navigation_actions += 1
        if action == "expand":
            action = event
            outcome = {"edges": event["returned"]}
        if not isinstance(action, dict) or action.get("action") != "expand" or "edges" not in outcome:
            continue
        request = [action["entity"], action["relation"], action["direction"], action.get("offset", 0)]
        if request in seen_requests:
            repeated_expansions += 1
        seen_requests.append(request)
        entity, relation, direction, offset = request
        key = (entity, relation, direction)
        remaining_pages[key] = outcome.get("next_offset")
        if not outcome["edges"]:
            empty_lookups += 1
            opposite = (entity, relation, "in" if direction == "out" else "out")
            if key not in connections and opposite in connections:
                opposite_direction_lookups += 1
            if (not answerable and method != "question_only" and len(reference["query"]["steps"]) == 1
                    and entity in reference["starts"] and [relation, direction] == reference["query"]["steps"][0]
                    and offset == 0 and key not in connections):
                checked_absence = True

    metrics = result["metrics"]
    metrics.update({
        "answer_correct": answer_correct,
        "support_complete": support_complete,
        "retrieved_path_complete": retrieved_path_complete,
        "initial_start_correct": initial_start_correct,
        "initial_candidates_complete": initial_candidates_complete,
        "search_start_recall": search_start_recall,
        "final_format_valid": valid_final,
        "resolved_answer_ids": predicted_ids,
        "name_resolution": name_resolution,
        "technical_failure": technical_failure,
        "invalid_plan": result.get("plan_valid") is False or result["stop_reason"] == "invalid_plan",
        "empty_plan": result.get("plan_valid") is True and result.get("planned_paths") == 0,
        "nonempty_plan": result.get("plan_valid") is True and result.get("planned_paths", 0) > 0,
        "plan_missing_start": result.get("plan_missing_start", False),
        "empty_lookups": empty_lookups,
        "repeated_expansions": repeated_expansions,
        "opposite_direction_lookups": opposite_direction_lookups,
        "unread_lookup_pages": sum(value is not None for value in remaining_pages.values()),
        "retrieval_limit_reached": result.get("retrieval_limit_reached", False),
        "false_abstention": answerable and valid_final and final["status"] == "insufficient_evidence" and not technical_failure,
        "checked_absence": checked_absence,
        "supported_abstention": checked_absence and answer_correct,
        "unavailable_citations": unavailable_citations,
        "navigation_actions": navigation_actions,
    })
    # Older runs made every saved call independently.
    for key in ["model_calls", "input_tokens", "output_tokens", "seconds"]:
        metrics.setdefault("executed_" + key, metrics[key])
    trials[(question["id"], method, result["budget"])] = result

# All attempted questions contribute to accuracy, including unconfirmed names and failures.
summary = {}
for result in run["results"]:
    reference = questions[result["question_id"]]["reference"]
    condition = result["method"] + " / " + str(result["budget"])
    if run.get("diagnostic"):
        condition += " / " + result["variant"]
    groups = [condition + " / all", condition + " / " + reference["structure"] + " / " + str(reference["fact_count"]) + " facts"]
    metrics = result["metrics"]
    for group in groups:
        if group not in summary:
            summary[group] = {
                "questions": 0, "correct": 0, "answerable_questions": 0, "answerable_correct": 0,
                "insufficient_correct": 0, "supported_correct": 0, "retrieved_complete": 0,
                "unresolved_names": 0, "technical_failures": 0, "invalid_finals": 0,
                "initial_candidates_complete": 0, "initial_start_correct": 0,
                "invalid_plans": 0, "empty_plans": 0, "budget_exhausted": 0, "invalid_actions": 0,
                "nonempty_plans": 0, "plans_missing_start": 0, "opposite_direction_lookups": 0,
                "unread_lookup_pages": 0, "retrieval_limited_trials": 0, "false_abstentions": 0,
                "checked_absences": 0, "supported_abstentions": 0,
                "empty_lookups": 0, "repeated_expansions": 0, "unavailable_citations": 0, "navigation_actions": 0,
                "model_calls": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0,
                "executed_model_calls": 0, "executed_input_tokens": 0, "executed_output_tokens": 0, "executed_seconds": 0,
            }
        row = summary[group]
        row["questions"] += 1
        if reference["answers"]:
            row["answerable_questions"] += 1
            if metrics["answer_correct"]:
                row["answerable_correct"] += 1
        elif metrics["answer_correct"]:
            row["insufficient_correct"] += 1
        if metrics["answer_correct"]:
            row["correct"] += 1
        if metrics["support_complete"]:
            row["supported_correct"] += 1
        if metrics["retrieved_path_complete"]:
            row["retrieved_complete"] += 1
        if metrics["name_resolution"] in ["ambiguous_name", "unmapped_name"]:
            row["unresolved_names"] += 1
        if metrics["technical_failure"]:
            row["technical_failures"] += 1
        if not metrics["final_format_valid"]:
            row["invalid_finals"] += 1
        if metrics["initial_candidates_complete"]:
            row["initial_candidates_complete"] += 1
        if metrics["initial_start_correct"]:
            row["initial_start_correct"] += 1
        if metrics["invalid_plan"]:
            row["invalid_plans"] += 1
        if metrics["empty_plan"]:
            row["empty_plans"] += 1
        row["nonempty_plans"] += metrics["nonempty_plan"]
        row["plans_missing_start"] += metrics["plan_missing_start"]
        row["retrieval_limited_trials"] += metrics["retrieval_limit_reached"]
        row["false_abstentions"] += metrics["false_abstention"]
        row["checked_absences"] += metrics["checked_absence"]
        row["supported_abstentions"] += metrics["supported_abstention"]
        if result["budget_exhausted"]:
            row["budget_exhausted"] += 1
        row["invalid_actions"] += result["invalid_actions"]
        for key in ["empty_lookups", "repeated_expansions", "opposite_direction_lookups", "unread_lookup_pages", "unavailable_citations", "navigation_actions",
                    "model_calls", "input_tokens", "output_tokens", "seconds",
                    "executed_model_calls", "executed_input_tokens", "executed_output_tokens", "executed_seconds"]:
            row[key] += metrics[key]

for group, row in summary.items():
    row["accuracy"] = row["correct"] / row["questions"]
    row["correct_per_attempt"] = row["accuracy"]
    row["answerable_accuracy"] = None
    row["supported_accuracy"] = None
    row["insufficient_accuracy"] = None
    if row["answerable_questions"]:
        row["answerable_accuracy"] = row["answerable_correct"] / row["answerable_questions"]
        if not group.startswith("question_only"):
            row["supported_accuracy"] = row["supported_correct"] / row["answerable_questions"]
    insufficient_questions = row["questions"] - row["answerable_questions"]
    if insufficient_questions:
        row["insufficient_accuracy"] = row["insufficient_correct"] / insufficient_questions
    print(group, row)

# Compare iterative and review on the same questions with equal logical call counts.
paired = {}
for budget in ([] if run.get("diagnostic") else run["budgets"]):
    row = {"questions": 0, "matched_calls": 0, "matched_answerable": 0, "iterative_correct": 0, "review_correct": 0,
           "iterative_answerable_correct": 0, "review_answerable_correct": 0,
           "iterative_supported": 0, "review_supported": 0, "shared_planned_evidence": 0, "shared_planned_draft": 0}
    for question_id in questions:
        iterative = trials.get((question_id, "iterative", budget))
        review = trials.get((question_id, "fixed_evidence_review", budget))
        planned = trials.get((question_id, "one_plan", 0))
        if iterative is None or review is None:
            continue
        row["questions"] += 1
        if planned is not None:
            if planned["evidence"] == review["evidence"]:
                row["shared_planned_evidence"] += 1
            if planned["final"] is not None and planned["final"] == review.get("draft"):
                row["shared_planned_draft"] += 1
        if len(iterative["calls"]) != len(review["calls"]):
            continue
        if iterative["metrics"]["technical_failure"] or review["metrics"]["technical_failure"]:
            continue
        row["matched_calls"] += 1
        if questions[question_id]["reference"]["answers"]:
            row["matched_answerable"] += 1
            if iterative["metrics"]["answer_correct"]:
                row["iterative_answerable_correct"] += 1
            if review["metrics"]["answer_correct"]:
                row["review_answerable_correct"] += 1
        if iterative["metrics"]["answer_correct"]:
            row["iterative_correct"] += 1
        if review["metrics"]["answer_correct"]:
            row["review_correct"] += 1
        if iterative["metrics"]["support_complete"]:
            row["iterative_supported"] += 1
        if review["metrics"]["support_complete"]:
            row["review_supported"] += 1
    paired[str(budget)] = row

report = {
    "score_version": "graph-entity-proof-v3",
    "protocol_version": run.get("protocol_version"),
    "source_run": results_path, "scored_at": scored_at.isoformat(),
    "data_status": run["data_status"], "summary": summary, "paired_call_comparison": paired, "results": [],
    "note": "Confirmed graph-relative entity accuracy across every attempt. Names use unique normalized catalogue matches. Unresolved names and failures are unconfirmed. Evidence support requires a complete reference path and retrieved citations. Answer wording is not scored.",
}
for result in run["results"]:
    report["results"].append({
        "question_id": result["question_id"],
        "method": result["method"],
        "budget": result["budget"],
        "variant": result.get("variant"),
        "metrics": result["metrics"],
    })
with open(scores_path, "w" if len(sys.argv) == 3 else "x", encoding="utf-8") as file:
    json.dump(report, file, ensure_ascii=False, indent=2)
print("Scores:", scores_path)
