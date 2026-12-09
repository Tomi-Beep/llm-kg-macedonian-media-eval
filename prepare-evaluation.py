import hashlib
import json
from collections import defaultdict
from pathlib import Path

graph_path = Path('data/media-knowledge-graph-expanded.json')
master = json.loads(graph_path.read_text(encoding='utf-8'))
questions = json.loads(Path('data/media-questions-expanded.json').read_text(encoding='utf-8'))
master_hash = hashlib.sha256(graph_path.read_bytes()).hexdigest()
nodes = master['nodes']
original_ids = {n['original_id']: key for key, n in nodes.items()}
outgoing = defaultdict(list)
incoming = defaultdict(list)
for edge in master['edges']:
    outgoing[edge['from']].append(edge)
    incoming[edge['to']].append(edge)

max_nodes = 350
director = original_ids['wd:Q558481']
pianist = original_ids['wd:Q2003839']
films = sorted({e['from'] for e in incoming[director] if e['relation'] == 'directed_by'}, key=lambda key: nodes[key]['original_id'])[:6]
albums = sorted({e['to'] for e in outgoing[pianist] if e['relation'] == 'released'}, key=lambda key: nodes[key]['original_id'])[:4]
definitions = [
    ('screen-credits', director, films, ['2_hop', 'branching']),
    ('piano-recordings', pianist, albums, ['4_hop', 'missing_evidence']),
]
batches = {}


def answers_in_graph(question, adjacency):
    formal = question['reference']['query']
    branches = []
    for start in formal['starts']:
        frontier = [(start, [])]
        for relation, direction in formal['steps']:
            following = []
            for entity, proof in frontier:
                for neighbor, fact_id in adjacency.get((entity, relation, direction), []):
                    following.append((neighbor, proof + [fact_id]))
            frontier = following
        answers = {}
        for entity, proof in frontier:
            answers.setdefault(entity, [])
            if proof not in answers[entity]:
                answers[entity].append(proof)
        branches.append(answers)
    answers = branches[0]
    if formal['operator'] == 'intersection':
        second = branches[1]
        answers = {entity: [a + b for a in answers[entity] for b in second[entity]] for entity in answers.keys() & second.keys()}
    if formal['exclude_start']:
        answers = {entity: paths for entity, paths in answers.items() if entity not in formal['starts']}
    return answers


# Graph construction uses source identities and relationships, never questions or gold paths.
for name, root, seeds, categories in definitions:
    selected = {root, *seeds}
    queue = list(seeds)
    expanded = set()
    composers = {e['to'] for film in films for e in outgoing[film] if e['relation'] == 'music_by'} if name == 'screen-credits' else set()
    for depth in range(6):
        following = []
        for entity in queue:
            if entity in expanded:
                continue
            expanded.add(entity)
            kind = nodes[entity]['entity_kind']
            candidates = outgoing[entity]
            if kind == 'film':
                candidates = [e for e in candidates if e['relation'] in ['directed_by', 'music_by', 'cast_member']]
            elif entity in composers:
                candidates = [e for e in candidates if e['relation'] == 'released']
            elif kind == 'agent' or kind == 'credited_act':
                candidates = []
            candidates = sorted(candidates, key=lambda e: (e['relation'], nodes[e['to']]['original_id']))
            for edge in candidates:
                target = edge['to']
                if target in selected or len(selected) < max_nodes:
                    if target not in selected:
                        selected.add(target)
                        following.append(target)
        queue = following
    batch_nodes = {}
    for key in sorted(selected):
        n = nodes[key]
        batch_nodes[key] = {field: n[field] for field in ['label', 'type', 'types', 'aliases', 'entity_kind', 'original_id']}
    batch_edges = [e for e in master['edges'] if e['from'] in selected and e['to'] in selected]
    graph = {'status': master['status'], 'nodes': batch_nodes, 'relations': master['relations'], 'edges': batch_edges}
    graph_hash = hashlib.sha256(json.dumps(graph, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    adjacency = defaultdict(list)
    for edge in batch_edges:
        adjacency[(edge['from'], edge['relation'], 'out')].append((edge['to'], edge['id']))
        adjacency[(edge['to'], edge['relation'], 'in')].append((edge['from'], edge['id']))
    pool = defaultdict(list)
    for question in questions:
        reference = question['reference']
        if reference['split'] != 'development' or not set(reference['starts']) <= selected:
            continue
        answers = answers_in_graph(question, adjacency)
        # Select matching questions after freezing the graph. All global answers must remain valid.
        if set(answers) != {option['id'] for option in reference['answers']}:
            continue
        item = json.loads(json.dumps(question, ensure_ascii=False))
        item['id'] = name + ':' + question['id']
        item['reference']['source_question_id'] = question['id']
        item['reference']['graph_sha256'] = graph_hash
        item['reference']['answers'] = [{'id': entity, 'label': nodes[entity]['label'], 'fact_paths': paths} for entity, paths in sorted(answers.items())]
        pool[reference['category']].append(item)
    if name == 'piano-recordings' and not pool['missing_evidence']:
        owners = defaultdict(set)
        for entity, n in nodes.items():
            for label in [n['label']] + n['aliases']:
                owners[label.casefold()].add(entity)
        for entity in sorted(selected, key=lambda key: nodes[key]['original_id']):
            n = nodes[entity]
            development = int(hashlib.sha256(n['original_id'].encode()).hexdigest()[:8], 16) % 5 == 0
            has_vocal_credit = any(e['relation'] == 'vocal_performance_by' for e in outgoing[entity])
            if n['entity_kind'] != 'recording' or not development or has_vocal_credit or len(owners[n['label'].casefold()]) != 1:
                continue
            question = {'id': name + ':missing-vocal:' + entity, 'question': 'Само според овој граф, наведи артист со вокален кредит за „' + n['label'] + '“, или кажи дека нема доволно докази.', 'reference': {'structure': 'chain', 'fact_count': 0, 'starts': [entity], 'relations': ['vocal_performance_by'], 'directions': ['out'], 'answers': [], 'answerability': 'insufficient_in_graph', 'split': 'development', 'review_status': 'automatically_derived', 'annotation_method': 'Absence checked in both the master graph and fixed batch.', 'graph_sha256': graph_hash, 'query': {'starts': [entity], 'steps': [['vocal_performance_by', 'out']], 'operator': 'chain', 'exclude_start': False}, 'family': 'missing:vocal_performance_by', 'category': 'missing_evidence'}}
            pool['missing_evidence'].append(question)
            break
    chosen = []
    for category in categories:
        options = sorted(pool[category], key=lambda q: q['id'])
        if options:
            chosen.append(options[0])
    batches[name] = {'graph': graph, 'questions': chosen, 'selection': {'root': root, 'seeds': seeds, 'max_nodes': max_nodes, 'depth': 6, 'parent_graph_sha256': master_hash, 'graph_sha256': graph_hash, 'question_pool_counts': {key: len(value) for key, value in pool.items()}, 'purpose': 'Small development integration check; graph fixed before matching questions, shared across all methods.'}}
    print(name, len(batch_nodes), 'nodes', len(batch_edges), 'edges', len(chosen), 'questions', dict(batches[name]['selection']['question_pool_counts']))

with open('data/evaluation-batches.json', 'w', encoding='utf-8') as file:
    json.dump(batches, file, ensure_ascii=False, indent=2)
