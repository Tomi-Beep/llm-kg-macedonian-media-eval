import json
import sys
import time
from datetime import datetime, timezone

from httpx import HTTPError
from ollama import Client, ResponseError

# Change these settings to choose the experiment.
model = "qwen3:4b-instruct-2507-q4_K_M"
budgets = [8, 16, 32]
plan_limit = max(budgets)
methods = ["iterative", "one_plan", "fixed_evidence_review", "question_only"]
context_tokens = 65536
output_tokens = 4096
started_at = datetime.now(timezone.utc)
results_path = "results/navigation-" + started_at.strftime("%Y%m%d-%H%M%S-%f") + ".json"
timeout_seconds = 900
client = Client(timeout=timeout_seconds)

batch_name = sys.argv[1] if len(sys.argv) > 1 else "screen-credits"
with open("data/evaluation-batches.json", encoding="utf-8") as file:
    batch = json.load(file)[batch_name]
graph = batch["graph"]
questions = batch["questions"]

# The initial catalogue contains names and types, but no connections.
catalogue = {}
for node_id, node in graph["nodes"].items():
    catalogue[node_id] = {
        "label": node["label"], "type": node["type"],
        "types": node["types"], "aliases": node["aliases"]
    }

# Edges shown to the model keep their graph structure.
edges = []
for edge in graph["edges"]:
    visible = {
        "id": edge["id"], "from": edge["from"],
        "relation": edge["relation"], "to": edge["to"],
    }
    contexts = []
    for assertion in edge["assertions"]:
        context = {}
        for key in ["qualifiers", "rank", "attributes", "attribute-credits", "attribute-values", "begin", "end", "ended", "direction"]:
            if key in assertion and assertion[key] not in [None, {}, [], ""]:
                context[key] = assertion[key]
        if context and context not in contexts:
            contexts.append(context)
    if contexts:
        visible["contexts"] = contexts
    edges.append(visible)
schema = {}
available_types = {node["type"] for node in catalogue.values()}
for relation, definition in graph["relations"].items():
    schema[relation] = {
        "meaning": definition["meaning"],
        "from_types": [kind for kind in definition["from_types"] if kind in available_types],
        "to_types": [kind for kind in definition["to_types"] if kind in available_types],
    }
catalogue_text = json.dumps(
    {"entities": catalogue, "relations": schema}, ensure_ascii=False
)
catalogue_prompt = "Каталог и шема:\n" + catalogue_text + "\n"

finish_instruction = """
Врати еден JSON објект, без дополнителен текст:
{"action":"finish","status":"answer","answer_entities":["ID или точно име"],
 "answer":"Кратка реченица на македонски.","evidence_ids":["ID на доказ"]}
Кога имаш каталог, користи ID за answer_entities. Инаку користи имиња.
За одговор со докази цитирај ги сите врски што го поврзуваат прашањето со одговорот.
Наведи само потребни докази, без повторување ID. Не го препишувај каталогот.
Доволен е еден прифатлив одговор со една целосна доказна патека за него.
За недоволни докази врати status="insufficient_evidence", answer_entities=[].
Во evidence_ids наведи само докази што навистина си ги добил.
"""
navigation_instruction = """
Одговори на прашањето со истражување на графот. Каталогот не ги содржи врските.
Во секој круг врати ЕДНА од следните акции како JSON:
{"action":"start","entities":["ID на ентитет спомнат во прашањето"]}
{"action":"expand","entity":"достигнат ID","relation":"тип на врска","direction":"out"}
За обратна насока користи direction="in". Не ја менувај насоката на самите докази.
Може да почнеш од повеќе ентитети и подоцна да додадеш друг почетен ентитет.
Користи ги веќе добиените докази и историјата на акции за да го избереш следниот чекор.
За повеќе чекори продолжи и од новодостигнатите ентитети. Повторено исто барање не додава нови докази.
Expand е дозволено само од избран почетен или веќе достигнат ентитет.
По секој резултат одлучи што ти треба следно. Заврши кога имаш доволно докази.
""" + finish_instruction
plan_instruction = """
Направи целосен план ПРЕД да ги видиш врските. Врати само JSON:
{"paths":[{"start":"ID","steps":[{"relation":"тип","direction":"out"}]}]}
Избери почетни ентитети спомнати во прашањето. За секој наведи низа чекори.
За обратна насока користи "in". За заеднички одговор можеш да планираш повеќе патеки.
Врати најмногу четири неопходни патеки, само за ова прашање.
Една патека може да има најмногу осум чекори.
Не ги набројувај сите ентитети или сите типови врски во каталогот.
Не давај одговор сега.
"""
plan_instruction += "\nМаксимален број планирани чекори: " + str(plan_limit)

string_list = {"type": "array", "items": {"type": "string"}, "maxItems": 20}
evidence_list = {"type": "array", "items": {"type": "string"}, "maxItems": 8}
finish_schema = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["finish"]},
        "status": {"type": "string", "enum": ["answer", "insufficient_evidence"]},
        "answer_entities": {"type": "array", "items": {"type": "string"}, "maxItems": 1},
        "answer": {"type": "string"},
        "evidence_ids": evidence_list,
    },
    "required": ["action", "status", "answer_entities", "answer", "evidence_ids"],
    "additionalProperties": False,
}
action_schema = {"anyOf": [
    {"type": "object", "properties": {"action": {"type": "string", "enum": ["start"]}, "entities": string_list}, "required": ["action", "entities"], "additionalProperties": False},
    {"type": "object", "properties": {"action": {"type": "string", "enum": ["expand"]}, "entity": {"type": "string"}, "relation": {"type": "string"}, "direction": {"type": "string", "enum": ["in", "out"]}}, "required": ["action", "entity", "relation", "direction"], "additionalProperties": False},
    finish_schema,
]}
plan_schema = {
    "type": "object",
    "properties": {"paths": {"type": "array", "maxItems": 4, "items": {
        "type": "object",
        "properties": {
            "start": {"type": "string"},
            "steps": {"type": "array", "maxItems": 8, "items": {
                "type": "object",
                "properties": {"relation": {"type": "string"}, "direction": {"type": "string", "enum": ["in", "out"]}},
                "required": ["relation", "direction"], "additionalProperties": False,
            }},
        },
        "required": ["start", "steps"], "additionalProperties": False,
    }}},
    "required": ["paths"], "additionalProperties": False,
}

def ask_model(prompt, response_schema):
    call = {
        "prompt": prompt, "raw_response": "", "reply": None, "error": None,
        "input_tokens": 0, "output_tokens": 0, "seconds": 0,
    }
    started = time.perf_counter()
    try:
        response = client.chat(
            model=model, messages=[{"role": "user", "content": prompt}],
            format=response_schema,
            options={
                "temperature": 0, "num_predict": output_tokens,
                "num_ctx": context_tokens,
            },
        )
    except (ConnectionError, HTTPError, ResponseError) as error:
        call["error"] = "model_error"
        call["error_message"] = str(error)
        call["seconds"] = time.perf_counter() - started
        return call

    call["raw_response"] = response.message.content
    call["input_tokens"] = response.prompt_eval_count
    call["output_tokens"] = response.eval_count
    call["done_reason"] = response.done_reason
    call["model_load_seconds"] = response.load_duration / 1_000_000_000
    if response.done_reason == "length":
        call["error"] = "output_limit"
        call["seconds"] = time.perf_counter() - started
        return call

    # Leave room for the answer; don't score a potentially truncated prompt.
    if response.prompt_eval_count + output_tokens >= context_tokens:
        call["error"] = "context_limit"
    else:
        try:
            reply = json.loads(response.message.content)
        except json.JSONDecodeError:
            call["error"] = "invalid_json_object"
        else:
            if isinstance(reply, dict):
                call["reply"] = reply
            else:
                call["error"] = "invalid_json_object"

    call["seconds"] = time.perf_counter() - started
    return call

# Follow one relationship; return real edges with their original direction.
def find_edges(entity, relation, direction):
    found = []
    for edge in edges:
        if edge["relation"] == relation:
            if direction == "out" and edge["from"] == entity:
                found.append(edge)
            if direction == "in" and edge["to"] == entity:
                found.append(edge)
    return found


# Show which relationship types are available around the reached entities.
def relation_menu(entities):
    menu = []
    for entity in entities:
        for edge in edges:
            if edge["from"] == entity:
                option = {"entity": entity, "relation": edge["relation"], "direction": "out"}
                if option not in menu:
                    menu.append(option)
            if edge["to"] == entity:
                option = {"entity": entity, "relation": edge["relation"], "direction": "in"}
                if option not in menu:
                    menu.append(option)
    return menu


model_digest = ""
for installed in client.list().models:
    if installed.model == model:
        model_digest = installed.digest

results = []
run = {
    "created_at": started_at.isoformat(),
    "completed": False, "protocol_version": "navigation-v4",
    "batch_name": batch_name, "batch_selection": batch["selection"],
    "model": model, "model_digest": model_digest,
    "context_tokens": context_tokens, "output_tokens": output_tokens,
    "timeout_seconds": timeout_seconds, "temperature": 0, "plan_limit": plan_limit,
    "budgets": budgets, "methods": methods,
    "data_status": graph["status"],
    "graph_snapshot": graph, "questions_snapshot": questions, "results": results,
}

# Create this run's file without overwriting an existing file.
with open(results_path, "x", encoding="utf-8") as file:
    json.dump(run, file, ensure_ascii=False, indent=2)

# Finish a method's questions together to reuse the common catalogue prefix.
for method in methods:
    for question in questions:
        # Only this string from the question file enters model prompts.
        question_text = "\nПрашање: " + question["question"]
        print("\nПрашање:", question["question"], flush=True)
        method_budgets = [0]
        if method in ["iterative", "fixed_evidence_review"]:
            method_budgets = budgets

        for budget in method_budgets:
            print("\nМетод:", method, "Буџет:", budget, flush=True)
            result = {
                "question_id": question["id"], "method": method, "budget": budget,
                "calls": [], "trace": [], "starts": [], "evidence": [],
                "final": None, "stop_reason": "", "invalid_actions": 0,
                "budget_exhausted": False,
            }
            evidence = result["evidence"]
            reached = []
            final = None
            answer_prompt = None
            answer_rounds = 1

            if method == "question_only":
                answer_prompt = finish_instruction + question_text
                answer_prompt += "\nОдговори според своето знаење. Користи имиња; evidence_ids=[]."

            # Predict the whole route once, then follow its steps in Python.
            if method in ["one_plan", "fixed_evidence_review"]:
                call = ask_model(catalogue_prompt + plan_instruction + question_text, plan_schema)
                result["calls"].append(call)
                plan = call["reply"]
                result["stop_reason"] = "plan_retrieved"
                if call["error"] is not None:
                    result["stop_reason"] = call["error"]
                valid_plan = isinstance(plan, dict)
                if valid_plan:
                    valid_plan = isinstance(plan.get("paths"), list)
                if valid_plan:
                    valid_plan = plan["paths"] != []
                planned_steps = 0
                if valid_plan:
                    for path in plan["paths"]:
                        if not isinstance(path, dict):
                            valid_plan = False
                            break
                        start = path.get("start")
                        steps = path.get("steps")
                        if not isinstance(start, str) or start not in catalogue:
                            valid_plan = False
                            break
                        if not isinstance(steps, list):
                            valid_plan = False
                            break
                        current = [start]
                        if start not in result["starts"]:
                            result["starts"].append(start)
                        for step in steps:
                            planned_steps += 1
                            if not isinstance(step, dict):
                                valid_plan = False
                                break
                            relation = step.get("relation")
                            direction = step.get("direction")
                            if not isinstance(relation, str) or relation not in graph["relations"]:
                                valid_plan = False
                                break
                            if direction not in ["in", "out"] or planned_steps > plan_limit:
                                valid_plan = False
                                break
                            next_entities = []
                            for entity in current:
                                found = find_edges(entity, relation, direction)
                                result["trace"].append({
                                    "action": "expand", "entity": entity,
                                    "relation": relation, "direction": direction,
                                    "returned": found,
                                })
                                for edge in found:
                                    if edge not in evidence:
                                        evidence.append(edge)
                                    neighbor = edge["to"]
                                    if direction == "in":
                                        neighbor = edge["from"]
                                    if neighbor not in next_entities:
                                        next_entities.append(neighbor)
                            current = next_entities
                        if not valid_plan:
                            break
                answer_rounds = 1
                if method == "fixed_evidence_review":
                    answer_rounds = 0
                    for previous in results:
                        if previous["question_id"] == question["id"] and previous["method"] == "iterative" and previous["budget"] == budget:
                            answer_rounds = len(previous["calls"]) - 1
                    result["control_target_calls"] = answer_rounds + 1
                if valid_plan and answer_rounds > 0:
                    answer_prompt = catalogue_prompt + finish_instruction
                    answer_prompt += question_text + "\nДобиени докази:\n"
                    answer_prompt += json.dumps(evidence, ensure_ascii=False)
                elif not valid_plan:
                    if call["error"] not in ["model_error", "context_limit", "output_limit"]:
                        result["stop_reason"] = "invalid_plan"
                        if call["error"] is not None:
                            result["stop_reason"] = call["error"]
                        result["invalid_actions"] += 1
                else:
                    result["stop_reason"] = "control_not_available"

            # Choose one action at a time, using the returned facts and action history.
            if method == "iterative":
                feedback = {}
                for round_number in range(budget + 1):
                    past_actions = []
                    for event in result["trace"]:
                        past_actions.append(event["action"])
                    state = {
                        "reached_entities": reached,
                        "available_relations": relation_menu(reached),
                        "evidence": evidence, "past_actions": past_actions, "last_result": feedback,
                    }
                    instruction = navigation_instruction
                    if round_number == budget:
                        result["budget_exhausted"] = True
                        instruction = finish_instruction + "\nБуџетот е исцрпен. Врати само finish."
                    prompt = catalogue_prompt + instruction + question_text
                    prompt += "\nКруг " + str(round_number + 1) + "; буџет " + str(budget)
                    prompt += "\nСостојба:\n" + json.dumps(state, ensure_ascii=False)
                    response_schema = finish_schema if round_number == budget else action_schema
                    call = ask_model(prompt, response_schema)
                    result["calls"].append(call)
                    if call["error"] in ["model_error", "context_limit", "output_limit"]:
                        result["stop_reason"] = call["error"]
                        break
                    action = call["reply"]
                    event = {"round": round_number + 1, "action": action}
                    result["trace"].append(event)
                    print("Акција:", json.dumps(action, ensure_ascii=False), flush=True)
                    action_name = None
                    if action is not None:
                        action_name = action.get("action")
                    if action_name == "finish":
                        valid_finish = True
                        if action.get("status") not in ["answer", "insufficient_evidence"]:
                            valid_finish = False
                        if not isinstance(action.get("answer_entities"), list):
                            valid_finish = False
                        if not isinstance(action.get("evidence_ids"), list):
                            valid_finish = False
                        if not isinstance(action.get("answer"), str):
                            valid_finish = False
                        if valid_finish:
                            for value in action["answer_entities"] + action["evidence_ids"]:
                                if not isinstance(value, str):
                                    valid_finish = False
                        if valid_finish:
                            final = action
                            result["stop_reason"] = "model_finished"
                            if round_number == budget:
                                result["stop_reason"] = "budget_exhausted"
                            break
                    if round_number == budget:
                        result["stop_reason"] = "invalid_final"
                        result["invalid_actions"] += 1
                        break
                    feedback = {"error": "Невалидна акција. Избери start, expand или finish."}
                    if action_name == "start":
                        entities = action.get("entities")
                        valid_start = isinstance(entities, list) and entities != []
                        if valid_start:
                            for entity in entities:
                                if not isinstance(entity, str) or entity not in catalogue:
                                    valid_start = False
                        if valid_start:
                            if result["starts"] == []:
                                result["starts"] = entities.copy()
                            for entity in entities:
                                if entity not in reached:
                                    reached.append(entity)
                            selected_nodes = {}
                            for entity in entities:
                                selected_nodes[entity] = catalogue[entity]
                            feedback = {"selected_entities": selected_nodes}
                    if action_name == "expand":
                        entity = action.get("entity")
                        relation = action.get("relation")
                        direction = action.get("direction")
                        valid_expand = isinstance(entity, str)
                        if valid_expand:
                            valid_expand = entity in reached
                        if not isinstance(relation, str):
                            valid_expand = False
                        elif relation not in graph["relations"]:
                            valid_expand = False
                        if direction not in ["in", "out"]:
                            valid_expand = False
                        if valid_expand:
                            found = find_edges(entity, relation, direction)
                            previous_count = len(evidence)
                            neighbors = {}
                            for edge in found:
                                if edge not in evidence:
                                    evidence.append(edge)
                                neighbor = edge["to"]
                                if direction == "in":
                                    neighbor = edge["from"]
                                neighbors[neighbor] = catalogue[neighbor]
                                if neighbor not in reached:
                                    reached.append(neighbor)
                            feedback = {
                                "edges": found, "neighbors": neighbors,
                                "new_edges": len(evidence) - previous_count,
                            }
                    event["result"] = feedback
                    if "error" in feedback:
                        result["invalid_actions"] += 1

            # All methods except iterative use this same final-answer step.
            if answer_prompt is not None:
                for review_round in range(answer_rounds):
                    prompt = answer_prompt
                    if review_round > 0:
                        prompt += "\nПровери го претходниот одговор со истите докази:\n"
                        prompt += json.dumps(final, ensure_ascii=False)
                    call = ask_model(prompt, finish_schema)
                    result["calls"].append(call)
                    final = call["reply"]
                    result["stop_reason"] = "direct_answer"
                    if method in ["one_plan", "fixed_evidence_review"]:
                        result["stop_reason"] = "plan_answer"
                    if call["error"] is not None:
                        result["stop_reason"] = call["error"]
                    if call["error"] in ["model_error", "context_limit", "output_limit"]:
                        break

            result["final"] = final

            result["metrics"] = {
                "model_calls": len(result["calls"]),
                "input_tokens": 0, "output_tokens": 0, "seconds": 0,
            }
            for call in result["calls"]:
                result["metrics"]["input_tokens"] += call["input_tokens"]
                result["metrics"]["output_tokens"] += call["output_tokens"]
                result["metrics"]["seconds"] += call["seconds"]
            results.append(result)
            with open(results_path, "w", encoding="utf-8") as file:
                json.dump(run, file, ensure_ascii=False, indent=2)
            print("Одговор:", final, flush=True)
            print("Метрики:", result["metrics"], flush=True)

run["completed"] = True
with open(results_path, "w", encoding="utf-8") as file:
    json.dump(run, file, ensure_ascii=False, indent=2)
print("\nРезултати:", results_path, flush=True)
