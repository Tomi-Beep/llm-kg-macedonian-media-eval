import json
import hashlib
import os
import sys
import time
from copy import deepcopy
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
if len(sys.argv) > 1 and sys.argv[1] == "--settings":
    print(json.dumps({"model": model, "context_tokens": context_tokens, "methods": methods, "budgets": budgets}))
    raise SystemExit
diagnostic = os.environ.get("KG_DIAGNOSTIC") == "1"
if diagnostic:
    methods = ["iterative", "one_plan"]
    budgets = [16]
variants = ["raw", "menu"] if diagnostic else ["menu"]
started_at = datetime.now(timezone.utc)
started = time.perf_counter()
results_path = sys.argv[3] if len(sys.argv) > 3 else "results/navigation-" + started_at.strftime("%Y%m%d-%H%M%S-%f") + ".json"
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
node_details = {}
for node_id, node in graph["nodes"].items():
    catalogue[node_id] = {
        "label": node["label"], "type": node["type"],
        "types": node["types"], "aliases": node["aliases"]
    }
    node_details[node_id] = {"label": node["label"], "type": node["type"], "types": node["types"]}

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
descriptions = {
    "remixed_by": "Снимка → автор на ремиксот",
    "orchestra_performance_by": "Снимка → оркестар со експлицитен изведувачки кредит",
    "conducted_by": "Снимка → диригент",
    "orchestrated_by": "Музичко дело → автор на оркестрацијата",
    "recording_engineered_by": "Снимка → тонски инженер за снимањето",
    "edited_by": "Снимка → кредитиран уредувач",
}
for relation, meaning in descriptions.items():
    schema[relation]["meaning"] = meaning
oriented = {}
for relation, definition in schema.items():
    for direction in ["out", "in"]:
        key = relation + ":" + direction
        oriented[key] = {"relation": relation, "direction": direction,
                         "meaning": definition["meaning"],
                         "current_types": definition["from_types" if direction == "out" else "to_types"],
                         "next_types": definition["to_types" if direction == "out" else "from_types"]}
schema_prompt = "Насочени врски (current_types → next_types при следење):\n" + json.dumps(oriented, ensure_ascii=False) + "\n"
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
Избери ги конкретните имиња и наслови од прашањето што треба да се побараат во графот.
Препиши ја целата содржина на имињата во наводници, без надворешните наводници.
Задржи ги заградите и интерпункцијата во самиот наслов. Не преведувај ги насловите.
Заеднички одговор бара пребарување на сите именувани почетни ентитети.
Не пребарувај општи зборови како автор, артист или издание. Не измислувај ID или можни одговори.
Врати JSON со полето queries (листа на имиња за пребарување).
"""
select_instruction = """
Избери го ID на секој именуван ентитет од кој треба да почне пребарувањето.
Провери го и типот на ентитетот. Снимка, музичко дело, конкретно издание и група изданија
можат да имаат ист наслов, но се различни ентитети. Избери според улогата во прашањето.
Име што е дел од наслов не е посебен почетен ентитет. Не додавај неповрзани кандидати.
Врати action="start" и entities со ID од кандидатите. Ако нема соодветни кандидати, врати entities=[].
"""

finish_instruction = """
Врати JSON: action="finish", status, answer_entities, answer и evidence_ids.
За status="answer" наведи точно еден ентитет во answer_entities и кратка реченица на македонски во answer.
За status="insufficient_evidence" врати answer_entities=[] и една кратка реченица за причината.
Одговори на целото прашање, вклучувајќи ги сите услови. Еден соодветен одговор е доволен.
"""
graph_answer_instruction = finish_instruction + """
Одговорот мора да биде ID на ентитет од добиените врски и да биде од бараниот тип.
Провери дали доказите го поврзуваат одговорот со секој потребен именуван ентитет.
Снимка (recording) и музичко дело (music_work) со ист наслов се различни ентитети.
Конкретно издание (release) се разликува од албум или друга група изданија.
Обичен артистички кредит не е доказ за конкретна улога како вокал, композитор или продуцент.
Користи ја насоката и значењето на секоја врска. Во evidence_ids цитирај ги сите врски на
една целосна патека до одговорот, без повторување и без измислени ID. За пресек цитирај ги двете гранки.
Ако доказите се делумни, status="insufficient_evidence" е соодветен кога веќе не можеш да пребаруваш.
Непрегледана страница или неуспешно пребарување не докажува дека факт не постои.
"""
navigation_instruction = """
Во секој круг избери само една акција. Провери кои услови од прашањето сè уште се недокажани.
Продолжи од достигнатите ентитети низ врските што можат да го докажат следниот услов.
Не завршувај на посреден ентитет само затоа што името изгледа како одговор.
Ако има делумен доказ и релевантна непроверена врска или страница, продолжи со истражување.
Ако нема соодветен почетен ентитет, пребарај го повторно и избери кандидат.

search: text (име или алијас), offset (0 или next_offset од пребарувањето). Враќа до 20 кандидати.
start: entities (ID од кандидатите). Може да додадеш почетен ентитет подоцна.
check: entity (достигнат ID), step (насочена врска од шемата). Провери дали неприкажана врска постои; резултатот може да биде нула.
Користи ги достапните врски, нивните типови и веќе испратените барања. Не повторувај исто барање.
Најмногу 160 различни врски може да се добијат во еден обид.
stop: кога имаш целосен доказ или си ги исцрпил релевантните можности за пребарување. Одговорот ќе го дадеш во посебен чекор.
Секоја акција е еден JSON објект со поле action.
"""
plan_instruction = """
Пред да ги видиш фактите, состави патеки што ги покриваат сите услови од прашањето.
Внимавај на типот на почетниот, посредните и крајниот ентитет. Снимка, музичко дело,
конкретно издание и група изданија се различни типови. Користи ја конкретната барана улога.
За секој избран почетен ентитет испланирај само неопходни, последователни врски.
Користи ги точните имиња на врските од шемата. Не употребувај тип на ентитет како врска.
Првиот чекор мора да има смисла според достапните врски. Секој следен чекор продолжува од
ентитетите што ќе се добијат од претходниот. "out" следи from → to, "in" следи to → from.
За заеднички одговор планирај ги потребните гранки од двата именувани ентитета.
Python ќе ја следи првата страница (40 врски) за секој чекор, до 160 различни врски вкупно.
Врати JSON со paths, најмногу четири патеки. Секоја има start (избран ID) и steps
(листа од 1 до 8 насочени врски од шемата, на пример ["directed_by:in", "cast_member:out"]).
Може да испланираш врска што треба да се провери иако не е прикажана во почетното мени.
"""

string_list = {"type": "array", "items": {"type": "string"}, "maxItems": 20}
evidence_list = {"type": "array", "items": {"type": "string"}, "maxItems": 8}
finish_schema = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["finish"]},
        "status": {"type": "string", "enum": ["answer", "insufficient_evidence"]},
        "answer_entities": {"type": "array", "items": {"type": "string"}, "maxItems": 1},
        "answer": {"type": "string", "maxLength": 512},
        "evidence_ids": evidence_list,
    },
    "required": ["action", "status", "answer_entities", "answer", "evidence_ids"],
    "additionalProperties": False,
}
search_schema = {
    "type": "object",
    "properties": {
        "queries": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 4},
    },
    "required": ["queries"],
    "additionalProperties": False,
}
navigation_actions = [
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["search"]},
            "text": {"type": "string", "minLength": 1},
            "offset": {"type": "integer", "minimum": 0},
        },
        "required": ["action", "text", "offset"],
        "additionalProperties": False,
    },
    {
        "type": "object",
        "properties": {"action": {"type": "string", "enum": ["start"]}, "entities": string_list},
        "required": ["action", "entities"],
        "additionalProperties": False,
    },
    {
        "type": "object",
        "properties": {"action": {"type": "string", "enum": ["stop"]}},
        "required": ["action"], "additionalProperties": False,
    },
]
raw_expand_schema = {
    "type": "object", "properties": {
        "action": {"type": "string", "enum": ["expand"]},
        "entity": {"type": "string"}, "relation": {"type": "string", "enum": list(schema)},
        "direction": {"type": "string", "enum": ["in", "out"]},
        "offset": {"type": "integer", "minimum": 0},
    }, "required": ["action", "entity", "relation", "direction", "offset"], "additionalProperties": False,
}
plan_schema = {
    "type": "object",
    "properties": {"paths": {"type": "array", "maxItems": 4, "items": {
        "type": "object",
        "properties": {
            "start": {"type": "string"},
            "steps": {"type": "array", "minItems": 1, "maxItems": 8,
                      "items": {"type": "string", "enum": list(oriented)}},
        },
        "required": ["start", "steps"], "additionalProperties": False,
    }}},
    "required": ["paths"], "additionalProperties": False,
}

technical_errors = ["model_error", "context_limit", "output_limit"]


def finish_options(evidence=None):
    answer = deepcopy(finish_schema)
    answer["properties"]["status"]["enum"] = ["answer"]
    answer["properties"]["answer_entities"]["minItems"] = 1
    abstain = deepcopy(finish_schema)
    abstain["properties"]["status"]["enum"] = ["insufficient_evidence"]
    abstain["properties"]["answer_entities"]["maxItems"] = 0

    # Without graph access the model can only return names, without citations.
    if evidence is None:
        answer["properties"]["evidence_ids"]["maxItems"] = 0
        abstain["properties"]["evidence_ids"]["maxItems"] = 0
        return [answer, abstain]

    # With graph access, any endpoint of a returned edge is an eligible answer ID.
    answer_ids = []
    fact_ids = []
    for edge in evidence:
        fact_ids.append(edge["id"])
        for entity in [edge["from"], edge["to"]]:
            if entity not in answer_ids:
                answer_ids.append(entity)
    if not fact_ids:
        abstain["properties"]["evidence_ids"]["maxItems"] = 0
        return [abstain]
    answer["properties"]["answer_entities"]["items"]["enum"] = answer_ids
    answer["properties"]["evidence_ids"]["items"]["enum"] = fact_ids
    answer["properties"]["evidence_ids"]["minItems"] = 1
    abstain["properties"]["evidence_ids"]["items"]["enum"] = fact_ids
    return [answer, abstain]


def ask_model(prompt, response_schema):
    call = {
        "prompt": prompt, "response_schema": response_schema, "raw_response": "", "reply": None, "error": None,
        "input_tokens": 0, "output_tokens": 0, "seconds": 0, "reused": False,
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


def find_edges(entity, relation, direction, evidence, offset=0):
    found = connections.get((entity, relation, direction), [])
    page = []
    for edge in found[offset:offset + edge_page_size]:
        if edge not in evidence:
            if len(evidence) == evidence_limit:
                break
            evidence.append(edge)
        page.append(edge)
    next_offset = None
    if offset + len(page) < len(found):
        next_offset = offset + len(page)
    return {"edges": page, "total": len(found), "next_offset": next_offset}


def relation_menu(entities, pages):
    menu = {}
    for entity in entities:
        for option in menus.get(entity, []):
            key = (entity, option["relation"], option["direction"])
            offset = pages.get(key, 0)
            if offset is not None:
                step = option["relation"] + ":" + option["direction"]
                menu[len(menu) + 1] = dict(option, offset=offset, step=step,
                                           current=node_details[entity]["label"],
                                           next_types=oriented[step]["next_types"])
    return menu


def lookup_history(trace):
    lookups = []
    for event in trace:
        action = event["action"]
        outcome = event.get("result", {})
        if isinstance(action, dict) and action.get("action") == "expand" and "total" in outcome:
            lookups.append(dict(action, total=outcome["total"], next_offset=outcome["next_offset"]))
    return lookups


conditions = []
for variant in variants:
    for method in methods:
        method_budgets = budgets if method in ["iterative", "fixed_evidence_review"] else [0]
        for budget in method_budgets:
            conditions.append((variant, method, budget))

model_digest = ""
for installed in client.list().models:
    if installed.model == model:
        model_digest = installed.digest

results = []
run = {
    "created_at": started_at.isoformat(),
    "completed": False, "protocol_version": "full-graph-search-v3",
    "graph_sha256": graph_hash, "questions_path": questions_path, "split": split,
    "search_page_size": search_page_size, "edge_page_size": edge_page_size,
    "evidence_limit": evidence_limit,
    "budget_note": "After shared search and selection, iterative has at most budget navigation actions, including an optional stop call, followed by a common final answer call. Review matches total logical calls using the shared one-plan draft.",
    "cost_note": "Shared calls count in each method's logical metrics. Executed metrics count each actual model call once.",
    "model": model, "model_digest": model_digest,
    "context_tokens": context_tokens, "output_tokens": output_tokens,
    "timeout_seconds": timeout_seconds, "temperature": 0, "plan_limit": plan_limit,
    "budgets": budgets, "methods": methods, "diagnostic": diagnostic, "variants": variants,
    "parallel_questions": int(os.environ.get("KG_PARALLEL_QUESTIONS", "1")),
    "cluster_hardware": os.environ.get("KG_GPU_HARDWARE"),
    "data_status": graph["status"],
    "graph_snapshot": graph, "questions_snapshot": questions, "results": results,
}

# Save each completed trial. A partially written file cannot replace the previous checkpoint.
def save_run():
    temporary = results_path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as file:
        file.write(json.dumps(run, ensure_ascii=False, indent=0))
    os.replace(temporary, results_path)


with open(results_path, "x", encoding="utf-8") as file:
    file.write(json.dumps(run, ensure_ascii=False, indent=0))

for question in questions:
    question_text = "\nПрашање: " + question["question"]
    print(question_text, flush=True)

    # Search and select once per question, using only the question and graph.
    initial_calls = []
    initial_trace = []
    initial_candidates = {}
    initial_starts = []
    initial_errors = 0
    bootstrap_error = None
    search_groups = []
    if any(method != "question_only" for method in methods):
        call = ask_model(search_instruction + question_text, search_schema)
        initial_calls.append(call)
        if call["error"] in technical_errors:
            bootstrap_error = call["error"]
        elif call["reply"] is not None:
            queries = call["reply"].get("queries", [])
            if not isinstance(queries, list):
                queries = []
            for text in queries:
                if isinstance(text, str):
                    found = search_entities(text)
                    search_groups.append(found)
                    initial_candidates.update(found["candidates"])
                    initial_trace.append({"action": {"action": "search", "text": text, "offset": 0},
                                          "result": found, "stage": "initial_search"})
                else:
                    initial_errors += 1
        else:
            initial_errors += 1

        if bootstrap_error is None:
            selection_schema = {
                "type": "object", "additionalProperties": False,
                "properties": {"action": {"type": "string", "enum": ["start"]},
                               "entities": {"type": "array", "items": {"type": "string"}, "maxItems": 0}},
                "required": ["action", "entities"],
            }
            if initial_candidates:
                selection_schema["properties"]["entities"] = {
                    "type": "array", "maxItems": 20,
                    "items": {"type": "string", "enum": list(initial_candidates)},
                }
            prompt = select_instruction + question_text + "\nКандидати по пребарано име:\n" + json.dumps(search_groups, ensure_ascii=False)
            call = ask_model(prompt, selection_schema)
            initial_calls.append(call)
            if call["error"] in technical_errors:
                bootstrap_error = call["error"]
            selection = [] if call["reply"] is None else call["reply"].get("entities", [])
            if isinstance(selection, list) and all(isinstance(entity, str) and entity in initial_candidates for entity in selection):
                for entity in selection:
                    if entity not in initial_starts:
                        initial_starts.append(entity)
            else:
                initial_errors += 1
            if call["reply"] is None and bootstrap_error is None:
                initial_errors += 1
            initial_trace.append({"action": call["reply"], "stage": "initial_selection",
                                  "result": {"selected_entities": {entity: node_details[entity] for entity in initial_starts}}})

    task_text = question_text
    initial_used = False
    iterative_results = {}
    one_plan_result = None
    plan_answer_prompt = None
    plan_answer_schema = None

    for variant, method, budget in conditions:
        print("Метод:", method, "Буџет:", budget, flush=True)

        # Review starts with the very same plan, retrieved facts and first answer.
        if method == "fixed_evidence_review":
            result = deepcopy(one_plan_result)
            result["method"] = method
            result["budget"] = budget
            result["draft"] = deepcopy(one_plan_result["final"])
            target_calls = len(iterative_results[budget]["calls"])
            result["control_target_calls"] = target_calls
            for call in result["calls"]:
                call["reused"] = True

            if plan_answer_prompt is not None and result["stop_reason"] not in technical_errors:
                review_rounds = max(0, target_calls - len(result["calls"]))
                for review_round in range(review_rounds):
                    prompt = plan_answer_prompt
                    prompt += "\nПрегледај го претходниот одговор со истите докази. Провери ги типот, сите услови и целосноста на цитираната патека. Поправи го ако е потребно.\n"
                    prompt += json.dumps(result["final"], ensure_ascii=False)
                    call = ask_model(prompt, plan_answer_schema)
                    result["calls"].append(call)
                    result["final"] = call["reply"]
                    result["stop_reason"] = call["error"] or "plan_review_answer"
                    if call["error"] in technical_errors:
                        break

        else:
            result = {
                "question_id": question["id"], "method": method, "budget": budget, "variant": variant,
                "calls": [], "trace": [], "initial_starts": [], "starts": [], "evidence": [],
                "final": None, "stop_reason": "", "invalid_actions": 0,
                "budget_exhausted": False, "candidates": {}, "retrieval_limit_reached": False,
            }

            if method != "question_only":
                result["calls"] = deepcopy(initial_calls)
                for call in result["calls"]:
                    call["reused"] = initial_used
                initial_used = True
                result["trace"] = deepcopy(initial_trace)
                result["candidates"] = initial_candidates.copy()
                result["initial_starts"] = initial_starts.copy()
                result["starts"] = initial_starts.copy()
                result["invalid_actions"] = initial_errors

            evidence = result["evidence"]
            reached = result["starts"].copy()
            candidates = result["candidates"]

            if method == "question_only":
                prompt = finish_instruction + question_text
                prompt += "\nНемаш пристап до графот. Одговори според сопственото знаење. Во answer_entities користи едно точно име (не ID од графот), а evidence_ids=[]. Ако не знаеш, кажи дека немаш доволно информации."
                response_schema = {"anyOf": finish_options()}
                call = ask_model(prompt, response_schema)
                result["calls"].append(call)
                result["final"] = call["reply"]
                result["stop_reason"] = call["error"] or "direct_answer"

            elif bootstrap_error is not None:
                result["stop_reason"] = bootstrap_error

            elif method == "one_plan":
                prompt = plan_instruction + task_text + "\n" + schema_prompt
                prompt += "\nПочетни ентитети:\n" + json.dumps({entity: node_details[entity] for entity in reached}, ensure_ascii=False)
                prompt += "\nДостапни врски:\n" + json.dumps(relation_menu(reached, {}), ensure_ascii=False)
                response_schema = deepcopy(plan_schema)
                paths_schema = response_schema["properties"]["paths"]
                if reached:
                    paths_schema["items"]["properties"]["start"]["enum"] = reached.copy()
                    if variant == "menu":
                        paths_schema["minItems"] = 1
                        prompt += "\nПредложи најмалку една смислена патека."
                    else:
                        prompt += "\nАко не можеш да составиш план, врати paths=[]."
                else:
                    paths_schema["maxItems"] = 0
                    prompt += "\nАко нема почетен ентитет, врати paths=[]."
                call = ask_model(prompt, response_schema)
                result["calls"].append(call)
                paths = None if call["reply"] is None else call["reply"].get("paths")
                valid_plan = isinstance(paths, list) and len(paths) <= 4
                if reached and variant == "menu" and not paths:
                    valid_plan = False
                if valid_plan:
                    for path in paths:
                        if not isinstance(path, dict) or path.get("start") not in reached:
                            valid_plan = False
                            break
                        steps = path.get("steps")
                        if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
                            valid_plan = False
                            break
                        for step in steps:
                            if not isinstance(step, str) or step not in oriented:
                                valid_plan = False
                                break
                        if not valid_plan:
                            break
                result["plan_valid"] = valid_plan
                result["plan_missing_start"] = not reached
                if not valid_plan:
                    result["invalid_actions"] += 1
                    paths = []
                result["planned_paths"] = len(paths)

                # Follow only the paths chosen by the model, with a fixed evidence limit.
                if call["error"] in technical_errors:
                    result["stop_reason"] = call["error"]
                else:
                    for path in paths:
                        current = [path["start"]]
                        for step in path["steps"]:
                            relation = oriented[step]["relation"]
                            direction = oriented[step]["direction"]
                            next_entities = []
                            for entity in current:
                                lookup = find_edges(entity, relation, direction, evidence)
                                if lookup["next_offset"] is not None or len(evidence) == evidence_limit:
                                    result["retrieval_limit_reached"] = True
                                action = {"action": "expand", "entity": entity, "relation": relation, "direction": direction, "offset": 0}
                                result["trace"].append({"action": action, "result": lookup})
                                for edge in lookup["edges"]:
                                    neighbor = edge["to"] if direction == "out" else edge["from"]
                                    if neighbor not in next_entities:
                                        next_entities.append(neighbor)
                                    if neighbor not in reached:
                                        reached.append(neighbor)
                            current = next_entities

                    result["stop_reason"] = "plan_answer"

            elif method == "iterative":
                feedback = {"selected_entities": initial_starts}
                pages = {}
                for round_number in range(budget):
                    menu = relation_menu(reached, pages if variant == "menu" else {})
                    if len(evidence) == evidence_limit:
                        menu = {}
                    state = {
                        "candidates": {entity: node_details[entity] for entity in candidates},
                        "starts": result["starts"],
                        "reached_entities": {entity: node_details[entity] for entity in reached},
                        "available_relations": menu, "evidence": evidence,
                        "lookups": lookup_history(result["trace"]),
                        "last_result": feedback, "retrieval_limit_reached": result["retrieval_limit_reached"],
                    }
                    instruction = navigation_instruction
                    actions = deepcopy(navigation_actions)
                    if reached:
                        actions.append({"type": "object", "properties": {
                            "action": {"type": "string", "enum": ["check"]},
                            "entity": {"type": "string", "enum": reached},
                            "step": {"type": "string", "enum": list(oriented)}},
                            "required": ["action", "entity", "step"], "additionalProperties": False})
                    if variant == "raw":
                        instruction += "\nexpand: entity, relation, direction и offset. out следи from → to, in следи to → from."
                        actions.append(raw_expand_schema)
                    elif menu:
                        instruction += "\nexpand: option е број на една достапна врска или следна страница од менито."
                        actions.append({"type": "object", "properties": {
                            "action": {"type": "string", "enum": ["expand"]},
                            "option": {"type": "integer", "enum": list(menu)}},
                            "required": ["action", "option"], "additionalProperties": False})
                    response_schema = {"anyOf": actions}
                    prompt = task_text + "\n" + instruction + schema_prompt
                    prompt += "\nПреостанати навигациски акции: " + str(budget - round_number)
                    prompt += "\nСостојба:\n" + json.dumps(state, ensure_ascii=False)
                    call = ask_model(prompt, response_schema)
                    result["calls"].append(call)
                    if call["error"] in technical_errors:
                        result["stop_reason"] = call["error"]
                        break
                    action = call["reply"]
                    event = {"round": round_number + 1, "action": action}
                    result["trace"].append(event)
                    print("Акција:", action, flush=True)
                    action_name = None if action is None else action.get("action")

                    if action_name == "stop":
                        result["stop_reason"] = "model_finished"
                        break

                    feedback = {"error": "Невалидна акција. Избери search, start, expand, check или stop."}
                    if action_name == "search":
                        text = action.get("text")
                        offset = action.get("offset", 0)
                        if isinstance(text, str) and isinstance(offset, int) and offset >= 0:
                            feedback = search_entities(text, offset)
                            candidates.update(feedback["candidates"])
                    elif action_name == "start":
                        entities = action.get("entities")
                        if isinstance(entities, list) and entities and all(isinstance(entity, str) and entity in candidates for entity in entities):
                            for entity in entities:
                                if entity not in result["starts"]:
                                    result["starts"].append(entity)
                                if entity not in reached:
                                    reached.append(entity)
                            feedback = {"selected_entities": {entity: node_details[entity] for entity in entities}}
                    elif action_name in ["expand", "check"]:
                        lookup_action = action
                        if action_name == "check":
                            step = oriented.get(action.get("step"))
                            if step:
                                lookup_action = dict(step, entity=action.get("entity"), offset=0)
                        elif variant == "menu":
                            lookup_action = menu.get(action.get("option"), {})
                        entity = lookup_action.get("entity")
                        relation = lookup_action.get("relation")
                        direction = lookup_action.get("direction")
                        offset = lookup_action.get("offset", 0)
                        key = (entity, relation, direction)
                        if (entity in reached and isinstance(relation, str) and relation in schema
                                and direction in ["in", "out"] and isinstance(offset, int) and offset >= 0):
                            if action_name == "check" and (key in connections or key in pages):
                                feedback = {"error": "Избери достапна страница или провери друга непроверена врска."}
                            else:
                                previous_count = len(evidence)
                                lookup = find_edges(entity, relation, direction, evidence, offset)
                                pages[key] = lookup["next_offset"]
                                event["model_action"] = action
                                event["action"] = {"action": "expand", "entity": entity, "relation": relation,
                                                   "direction": direction, "offset": offset}
                                neighbors = {}
                                for edge in lookup["edges"]:
                                    neighbor = edge["to"] if direction == "out" else edge["from"]
                                    neighbors[neighbor] = node_details[neighbor]
                                    if neighbor not in reached:
                                        reached.append(neighbor)
                                feedback = {"edges": lookup["edges"], "neighbors": neighbors, "new_edges": len(evidence) - previous_count,
                                            "total": lookup["total"], "next_offset": lookup["next_offset"]}
                                if len(evidence) == evidence_limit:
                                    result["retrieval_limit_reached"] = True
                    event["result"] = feedback
                    if "error" in feedback:
                        result["invalid_actions"] += 1
                else:
                    result["budget_exhausted"] = True
                    result["stop_reason"] = "budget_exhausted"

            if method in ["iterative", "one_plan"] and result["stop_reason"] not in technical_errors:
                answer_prompt = graph_answer_instruction + task_text
                answer_prompt += "\nПочетни ID: " + json.dumps(result["starts"])
                answer_prompt += "\nДостигнати ентитети:\n" + json.dumps({entity: node_details[entity] for entity in reached}, ensure_ascii=False)
                answer_prompt += "\nДобиени докази:\n" + json.dumps(evidence, ensure_ascii=False)
                answer_prompt += "\nЗначења на добиените врски:\n" + json.dumps({edge["relation"]: schema[edge["relation"]] for edge in evidence}, ensure_ascii=False)
                answer_prompt += "\nПроверени врски:\n" + json.dumps(lookup_history(result["trace"]), ensure_ascii=False)
                answer_prompt += "\nПрибирањето е ограничено: " + str(result["retrieval_limit_reached"])
                answer_schema = {"anyOf": finish_options(evidence)}
                call = ask_model(answer_prompt, answer_schema)
                result["calls"].append(call)
                result["final"] = call["reply"]
                if call["error"]:
                    result["stop_reason"] = call["error"]
                if method == "one_plan":
                    plan_answer_prompt = answer_prompt
                    plan_answer_schema = answer_schema

        # Logical costs include common calls; executed costs count the calls actually made.
        result["metrics"] = {"model_calls": len(result["calls"]), "executed_model_calls": 0,
                             "parallel_questions": run["parallel_questions"],
                             "input_tokens": 0, "output_tokens": 0, "seconds": 0,
                             "executed_input_tokens": 0, "executed_output_tokens": 0, "executed_seconds": 0}
        for call in result["calls"]:
            for key in ["input_tokens", "output_tokens", "seconds"]:
                result["metrics"][key] += call[key]
                if not call["reused"]:
                    result["metrics"]["executed_" + key] += call[key]
            if not call["reused"]:
                result["metrics"]["executed_model_calls"] += 1

        if method == "iterative":
            iterative_results[budget] = result
        elif method == "one_plan":
            one_plan_result = result
        elif method == "fixed_evidence_review":
            result["control_matched"] = len(result["calls"]) == result["control_target_calls"]
            for call in result["calls"] + iterative_results[budget]["calls"]:
                if call["error"] in technical_errors:
                    result["control_matched"] = False
        results.append(result)
        save_run()
        print("Одговор:", result["final"], flush=True)
        print("Метрики:", result["metrics"], flush=True)

run["completed"] = True
run["wall_seconds"] = time.perf_counter() - started
save_run()
print("\nРезултати:", results_path, flush=True)
