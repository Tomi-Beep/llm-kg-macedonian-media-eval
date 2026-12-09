import json
import hashlib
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

questions_path = sys.argv[1] if len(sys.argv) > 1 else "data/search-check-questions.json"
split = sys.argv[2] if len(sys.argv) > 2 else "development"
with open("data/media-knowledge-graph-expanded.json", encoding="utf-8") as file:
    graph = json.load(file)
with open("data/media-knowledge-graph-expanded.json", "rb") as file:
    graph_hash = hashlib.sha256(file.read()).hexdigest()
with open(questions_path, encoding="utf-8") as file:
    questions = json.load(file)
questions = [question for question in questions if question["reference"]["split"] == split]
search_page_size = 20
edge_page_size = 40
evidence_limit = 160

# Python keeps the full catalogue. The model sees only search results and reached nodes.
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
schema_prompt = "Шема на врски:\n" + json.dumps(schema, ensure_ascii=False) + "\n"
connections = {}
menus = {}
for edge in edges:
    for entity, direction in [(edge["from"], "out"), (edge["to"], "in")]:
        key = (entity, edge["relation"], direction)
        connections.setdefault(key, []).append(edge)
        option = {"entity": entity, "relation": edge["relation"], "direction": direction}
        menus.setdefault(entity, [])
        if option not in menus[entity]:
            menus[entity].append(option)
graph = {"status": graph["status"], "nodes": catalogue, "relations": schema, "edges": edges}

search_instruction = """
Прочитај го прашањето и избери имиња на ентитети што треба да се побараат во графот.
Врати {"queries":["име од прашањето","друго име ако е потребно"]}.
Не одговарај на прашањето. Не измислувај ID. Графот се пребарува по имиња и алијаси.
"""
select_instruction = """
Од резултатите од пребарувањето избери ги почетните ентитети за прашањето.
Врати action="start" и entities со вистинските ID од клучевите на кандидатите.
Избери ги ентитетите спомнати во прашањето од кои треба да почне пребарувањето.
Не треба веќе да го знаеш одговорот. Ако нема соодветни кандидати, врати entities=[].
"""

finish_instruction = """
Врати еден JSON објект, без дополнителен текст:
{"action":"finish","status":"answer","answer_entities":["ID или точно име"],
 "answer":"Кратка реченица на македонски.","evidence_ids":["ID на доказ"]}
Кога имаш добиени ентитети, користи нивни ID за answer_entities. Инаку користи имиња.
За одговор со докази цитирај ги сите врски што го поврзуваат прашањето со одговорот.
Наведи само потребни докази, без повторување ID. Не го препишувај каталогот.
Доволен е еден прифатлив одговор со една целосна доказна патека за него.
За недоволни докази врати status="insufficient_evidence", answer_entities=[].
Во evidence_ids наведи само докази што навистина си ги добил.
Ако прибирањето е ограничено, можеш да одговориш кога веќе имаш целосна доказна патека.
Непрегледана страница не докажува отсуство на факт.
"""
navigation_instruction = """
Одговори на прашањето со истражување на целиот граф.
Не го добиваш целиот каталог. Можеш да пребаруваш имиња и алијаси:
{"action":"search","text":"име","offset":0}
Search враќа кандидати, total и next_offset. За следна страница користи next_offset.
Избери start само меѓу кандидатите. Search сам по себе не избира почетен ентитет.
Во секој круг врати ЕДНА од следните акции како JSON:
{"action":"start","entities":["ID на ентитет спомнат во прашањето"]}
{"action":"expand","entity":"достигнат ID","relation":"тип на врска","direction":"out","offset":0}
За обратна насока користи direction="in". Не ја менувај насоката на самите докази.
Може да почнеш од повеќе ентитети и подоцна да додадеш друг почетен ентитет.
Користи ги веќе добиените докази и историјата на акции за да го избереш следниот чекор.
За повеќе чекори продолжи и од новодостигнатите ентитети. Повторено исто барање не додава нови докази.
Expand е дозволено само од избран почетен или веќе достигнат ентитет.
По секој резултат одлучи што ти треба следно. Заврши кога имаш доволно докази.
Expand враќа страници од врски. next_offset означува дека има уште резултати.
Не заклучувај дека нема факт само затоа што не си ги разгледал другите страници.
Во еден обид можеш да добиеш најмногу 160 различни врски.
""" + finish_instruction
plan_instruction = """
Направи целосен план ПРЕД да ги видиш врските. Врати само JSON:
{"paths":[{"start":"ID","steps":[{"relation":"тип","direction":"out"}]}]}
Избери само веќе избрани почетни ентитети. За секој наведи низа чекори.
Менито ги покажува типовите врски кај тие ентитети, без нивните одредишта.
Python ја следи првата страница (40 врски) за секое барање, до 160 добиени врски вкупно.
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
search_schema = {"type": "object", "properties": {"queries": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 4}}, "required": ["queries"], "additionalProperties": False}
action_schema = {"anyOf": [
    {"type": "object", "properties": {"action": {"type": "string", "enum": ["search"]}, "text": {"type": "string", "minLength": 1}, "offset": {"type": "integer", "minimum": 0}}, "required": ["action", "text", "offset"], "additionalProperties": False},
    {"type": "object", "properties": {"action": {"type": "string", "enum": ["start"]}, "entities": string_list}, "required": ["action", "entities"], "additionalProperties": False},
    {"type": "object", "properties": {"action": {"type": "string", "enum": ["expand"]}, "entity": {"type": "string"}, "relation": {"type": "string"}, "direction": {"type": "string", "enum": ["in", "out"]}, "offset": {"type": "integer", "minimum": 0}}, "required": ["action", "entity", "relation", "direction", "offset"], "additionalProperties": False},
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

def search_entities(text, offset=0):
    matches = []
    term = text.casefold()
    if term:
        for entity, node in catalogue.items():
            for name in [node["label"]] + node["aliases"]:
                if term == name.casefold():
                    matches.append(entity)
                    break
        if not matches:
            for entity, node in catalogue.items():
                for name in [node["label"]] + node["aliases"]:
                    if term in name.casefold():
                        matches.append(entity)
                        break
    candidates = {}
    for entity in matches[offset:offset + search_page_size]:
        candidates[entity] = catalogue[entity]
    next_offset = None
    if offset + search_page_size < len(matches):
        next_offset = offset + search_page_size
    return {"text": text, "candidates": candidates, "total": len(matches), "next_offset": next_offset}


def find_edges(entity, relation, direction, offset=0, remaining=160):
    found = connections.get((entity, relation, direction), [])
    size = min(edge_page_size, remaining)
    page = found[offset:offset + size]
    next_offset = None
    if offset + len(page) < len(found):
        next_offset = offset + len(page)
    return {"edges": page, "total": len(found), "next_offset": next_offset}


def relation_menu(entities):
    menu = []
    for entity in entities:
        menu.extend(menus.get(entity, []))
    return menu


model_digest = ""
for installed in client.list().models:
    if installed.model == model:
        model_digest = installed.digest

results = []
run = {
    "created_at": started_at.isoformat(),
    "completed": False, "protocol_version": "full-graph-search-v1",
    "graph_sha256": graph_hash, "questions_path": questions_path, "split": split,
    "search_page_size": search_page_size, "edge_page_size": edge_page_size,
    "evidence_limit": evidence_limit,
    "budget_note": "Navigation budget follows two initial calls: search terms and starting-entity selection. All calls count toward cost and fixed-review matching.",
    "model": model, "model_digest": model_digest,
    "context_tokens": context_tokens, "output_tokens": output_tokens,
    "timeout_seconds": timeout_seconds, "temperature": 0, "plan_limit": plan_limit,
    "budgets": budgets, "methods": methods,
    "data_status": graph["status"],
    "graph_snapshot": graph, "questions_snapshot": questions, "results": results,
}

# Create this run's file without overwriting an existing file.
with open(results_path, "x", encoding="utf-8") as file:
    json.dump(run, file, ensure_ascii=False, indent=0)

# Keep each method together. Reference answers never enter model prompts.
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
                "budget_exhausted": False, "candidates": {}, "retrieval_limit_reached": False,
            }
            evidence = result["evidence"]
            reached = []
            final = None
            answer_prompt = None
            answer_rounds = 1

            known = {}
            candidates = result["candidates"]
            bootstrap_error = None
            if method != "question_only":
                call = ask_model(search_instruction + question_text, search_schema)
                result["calls"].append(call)
                bootstrap_error = call["error"]
                queries = [] if call["reply"] is None else call["reply"].get("queries", [])
                for text in queries:
                    found = search_entities(text)
                    result["trace"].append({"action": {"action": "search", "text": text, "offset": 0}, "result": found, "stage": "initial_search"})
                    candidates.update(found["candidates"])
                known.update(candidates)
                if bootstrap_error is None:
                    selection_schema = {
                        "type": "object", "additionalProperties": False,
                        "properties": {
                            "action": {"type": "string", "enum": ["start"]},
                            "entities": {"type": "array", "items": {"type": "string"}, "maxItems": 0},
                        },
                        "required": ["action", "entities"],
                    }
                    if candidates:
                        selection_schema["properties"]["entities"] = {
                            "type": "array", "maxItems": 20,
                            "items": {"type": "string", "enum": list(candidates)},
                        }
                    prompt = select_instruction + question_text + "\nКандидати:\n" + json.dumps(candidates, ensure_ascii=False)
                    call = ask_model(prompt, selection_schema)
                    result["calls"].append(call)
                    bootstrap_error = call["error"]
                    selection = [] if call["reply"] is None else call["reply"].get("entities", [])
                    valid_selection = all(entity in candidates for entity in selection)
                    if valid_selection:
                        result["starts"] = selection.copy()
                        reached = selection.copy()
                        feedback = {"selected_entities": {entity: catalogue[entity] for entity in selection}, "available_relations": relation_menu(reached)}
                    else:
                        result["invalid_actions"] += 1
                        feedback = {"error": "Избери ID само од кандидатите."}
                    result["trace"].append({"action": call["reply"], "result": feedback, "stage": "initial_selection"})
            if bootstrap_error is not None:
                result["stop_reason"] = bootstrap_error

            if method == "question_only":
                answer_prompt = finish_instruction + question_text
                answer_prompt += "\nОдговори според своето знаење. Користи имиња; evidence_ids=[]."

            # Predict the whole route once, then follow its steps in Python.
            if method in ["one_plan", "fixed_evidence_review"] and bootstrap_error is None:
                prompt = schema_prompt + plan_instruction + question_text
                prompt += "\nПочетни ентитети:\n" + json.dumps({entity: catalogue[entity] for entity in result["starts"]}, ensure_ascii=False)
                prompt += "\nДостапни врски:\n" + json.dumps(relation_menu(result["starts"]), ensure_ascii=False)
                call = ask_model(prompt, plan_schema)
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
                        if not isinstance(start, str) or start not in result["starts"]:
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
                                lookup = find_edges(entity, relation, direction, remaining=max(0, evidence_limit - len(evidence)))
                                found = lookup["edges"]
                                if lookup["next_offset"] is not None or len(evidence) >= evidence_limit:
                                    result["retrieval_limit_reached"] = True
                                result["trace"].append({
                                    "action": "expand", "entity": entity,
                                    "relation": relation, "direction": direction,
                                    "returned": found, "lookup": lookup,
                                })
                                for edge in found:
                                    if edge not in evidence:
                                        evidence.append(edge)
                                    neighbor = edge["to"]
                                    if direction == "in":
                                        neighbor = edge["from"]
                                    known[neighbor] = catalogue[neighbor]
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
                            answer_rounds = len(previous["calls"]) - len(result["calls"])
                    result["control_target_calls"] = answer_rounds + len(result["calls"])
                if valid_plan and answer_rounds > 0:
                    answer_prompt = finish_instruction + "\nПознати ентитети:\n" + json.dumps(known, ensure_ascii=False)
                    answer_prompt += question_text + "\nДобиени докази:\n"
                    answer_prompt += json.dumps(evidence, ensure_ascii=False)
                    answer_prompt += "\nПрибирањето е ограничено: " + str(result["retrieval_limit_reached"])
                elif not valid_plan:
                    if call["error"] not in ["model_error", "context_limit", "output_limit"]:
                        result["stop_reason"] = "invalid_plan"
                        if call["error"] is not None:
                            result["stop_reason"] = call["error"]
                        result["invalid_actions"] += 1
                else:
                    result["stop_reason"] = "control_not_available"

            # Choose one action at a time, using the returned facts and action history.
            if method == "iterative" and bootstrap_error is None:
                for round_number in range(budget + 1):
                    past_actions = []
                    for event in result["trace"]:
                        past_actions.append(event["action"])
                    state = {
                        "reached_entities": reached, "known_entities": known,
                        "available_relations": relation_menu(reached),
                        "evidence": evidence, "past_actions": past_actions, "last_result": feedback,
                        "retrieval_limit_reached": result["retrieval_limit_reached"],
                    }
                    instruction = navigation_instruction
                    if round_number == budget:
                        result["budget_exhausted"] = True
                        instruction = finish_instruction + "\nБуџетот е исцрпен. Врати само finish."
                    prompt = schema_prompt + instruction + question_text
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
                    feedback = {"error": "Невалидна акција. Избери search, start, expand или finish."}
                    if action_name == "search":
                        text = action.get("text")
                        offset = action.get("offset", 0)
                        if isinstance(text, str) and isinstance(offset, int) and offset >= 0:
                            feedback = search_entities(text, offset)
                            candidates.update(feedback["candidates"])
                            known.update(feedback["candidates"])
                    if action_name == "start":
                        entities = action.get("entities")
                        valid_start = isinstance(entities, list) and entities != []
                        if valid_start:
                            for entity in entities:
                                if not isinstance(entity, str) or entity not in candidates:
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
                            offset = action.get("offset", 0)
                            lookup = find_edges(entity, relation, direction, offset, max(0, evidence_limit - len(evidence)))
                            found = lookup["edges"]
                            if len(evidence) >= evidence_limit:
                                result["retrieval_limit_reached"] = True
                            previous_count = len(evidence)
                            neighbors = {}
                            for edge in found:
                                if edge not in evidence:
                                    evidence.append(edge)
                                neighbor = edge["to"]
                                if direction == "in":
                                    neighbor = edge["from"]
                                neighbors[neighbor] = catalogue[neighbor]
                                known[neighbor] = catalogue[neighbor]
                                if neighbor not in reached:
                                    reached.append(neighbor)
                            feedback = {
                                "edges": found, "neighbors": neighbors,
                                "new_edges": len(evidence) - previous_count,
                                "total": lookup["total"], "next_offset": lookup["next_offset"],
                            }
                            if len(evidence) >= evidence_limit:
                                result["retrieval_limit_reached"] = True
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
                json.dump(run, file, ensure_ascii=False, indent=0)
            print("Одговор:", final, flush=True)
            print("Метрики:", result["metrics"], flush=True)

run["completed"] = True
with open(results_path, "w", encoding="utf-8") as file:
    json.dump(run, file, ensure_ascii=False, indent=0)
print("\nРезултати:", results_path, flush=True)
