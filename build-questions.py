import hashlib
import json
import zipfile
from collections import defaultdict
from pathlib import Path

with zipfile.ZipFile('data/media-source-snapshots.zip') as archive:
    questions = json.loads(archive.read('question-membership.json'))
graph_path = Path('data/media-knowledge-graph-expanded.json')
graph_hash = hashlib.sha256(graph_path.read_bytes()).hexdigest()
graph = json.loads(graph_path.read_text(encoding='utf-8'))
connections = defaultdict(list)
all_connections = defaultdict(list)
for edge in graph['edges']:
    usable = any(not item.get('qualifiers') and item.get('rank') != 'deprecated' for item in edge['assertions'])
    for start, target, direction in [(edge['from'], edge['to'], 'out'), (edge['to'], edge['from'], 'in')]:
        key = (start, edge['relation'], direction)
        all_connections[key].append((target, edge['id']))
        if usable:
            connections[key].append((target, edge['id']))


def answers_for(formal, adjacency):
    branches = []
    for start in formal['starts']:
        paths = [(start, ())]
        for relation, direction in formal['steps']:
            next_paths = []
            for entity, proof in paths:
                for target, fact in adjacency[(entity, relation, direction)]:
                    next_paths.append((target, proof + (fact,)))
            paths = next_paths
        branches.append(paths)
    paths = branches[0]
    if formal['operator'] == 'intersection':
        paths = []
        for left, left_proof in branches[0]:
            for right, right_proof in branches[1]:
                if left == right:
                    paths.append((left, left_proof + right_proof))
    answers = defaultdict(set)
    for entity, proof in paths:
        if formal.get('exclude_start') and entity in formal['starts']:
            continue
        answers[entity].add(proof)
    return dict(answers)


for question in questions:
    # Use the same question wording for answerable and missing-evidence cases.
    wording = question['question'].removeprefix('Според графот, ').removeprefix('Само според овој граф, ')
    wording = wording.removesuffix(', или кажи дека нема доволно докази.')
    question['question'] = wording[0].upper() + wording[1:].rstrip('.') + '.'
    reference = question['reference']
    formal = reference['query']
    answers = answers_for(formal, connections)
    complete_answers = answers_for(formal, all_connections)
    if answers != complete_answers:
        raise ValueError('Question depends on qualified assertions: ' + question['id'])
    reference['answers'] = []
    for entity in sorted(answers):
        reference['answers'].append({'id': entity, 'label': graph['nodes'][entity]['label'], 'fact_paths': [list(path) for path in sorted(answers[entity])]})
    reference['graph_sha256'] = graph_hash
    reference['answerability'] = 'answerable' if answers else 'insufficient_in_graph'
    if reference['category'] == 'missing_evidence' and answers:
        reference['category'] = '1_hop'
        reference['fact_count'] = len(formal['steps'])
    elif not answers:
        reference['category'] = 'missing_evidence'
        reference['fact_count'] = 0

with open('data/media-questions-expanded.json', 'w', encoding='utf-8', newline='\r\n') as file:
    json.dump(questions, file, ensure_ascii=False, indent=2)
print('Rebuilt answers for', len(questions), 'fixed questions.')
