import gzip
import hashlib
import json
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

graph_path = Path('data/media-knowledge-graph-expanded.json')
graph = json.loads(graph_path.read_text(encoding='utf-8'))
questions = json.loads(Path('data/media-questions-expanded.json').read_text(encoding='utf-8'))
questions += json.loads(Path('data/search-check-questions.json').read_text(encoding='utf-8'))
proof_ids = set()
for question in questions:
    for answer in question['reference']['answers']:
        for path in answer['fact_paths']:
            proof_ids.update(path)
entities = {}
with zipfile.ZipFile('data/media-source-snapshots.zip') as archive:
    index = json.loads(archive.read('index.json'))
    for key, record in index['requests'].items():
        if 'wikidata.org' in record['url']:
            entities.update(json.loads(archive.read('responses/' + key + '.json')).get('entities', {}))
imdb_ids = defaultdict(set)
node_names = defaultdict(set)
film_years = defaultdict(set)
for node_id, node in graph['nodes'].items():
    for name in [node['label']] + node['aliases']:
        node_names[node_id].add(name.casefold())
    entity = entities.get(node['original_id'][3:], {}) if node['original_id'].startswith('wd:') else {}
    for label in entity.get('labels', {}).values():
        node_names[node_id].add(label['value'].casefold())
    for statement in entity.get('claims', {}).get('P1476', []):
        value = statement.get('mainsnak', {}).get('datavalue', {}).get('value', {})
        if isinstance(value, dict) and value.get('text'):
            node_names[node_id].add(value['text'].casefold())
    for statement in entity.get('claims', {}).get('P577', []):
        value = statement.get('mainsnak', {}).get('datavalue', {}).get('value', {})
        if isinstance(value, dict) and value.get('time'):
            film_years[node_id].add(value['time'].lstrip('+')[:4])
    for qid in node.get('external_ids', {}).get('wikidata', []):
        for statement in entities.get(qid, {}).get('claims', {}).get('P345', []):
            value = statement.get('mainsnak', {}).get('datavalue', {}).get('value')
            if statement.get('rank') != 'deprecated' and isinstance(value, str):
                imdb_ids[node_id].add(value)
    if node['original_id'].startswith('wd:'):
        for statement in entities.get(node['original_id'][3:], {}).get('claims', {}).get('P345', []):
            value = statement.get('mainsnak', {}).get('datavalue', {}).get('value')
            if statement.get('rank') != 'deprecated' and isinstance(value, str):
                imdb_ids[node_id].add(value)
queries = defaultdict(list)
eligible_edges = set()
title_nodes = defaultdict(set)
person_nodes = defaultdict(set)
for edge in graph['edges']:
    if edge['id'] not in proof_ids or edge['relation'] not in ['cast_member', 'directed_by', 'music_by']:
        continue
    titles = imdb_ids[edge['from']]
    people = imdb_ids[edge['to']]
    if len(titles) == 1 and len(people) == 1:
        title = next(iter(titles))
        person = next(iter(people))
        if title.startswith('tt') and person.startswith('nm'):
            queries[title].append((edge['relation'], person, edge['id'], edge['from'], edge['to']))
            title_nodes[title].add(edge['from'])
            person_nodes[person].add(edge['to'])
            eligible_edges.add(edge['id'])

cache = Path('.cache/imdb')
cache.mkdir(parents=True, exist_ok=True)
datasets = []
matches = defaultdict(set)
validated_titles = set()
validated_people = set()
for name in ['title.basics.tsv.gz', 'name.basics.tsv.gz', 'title.crew.tsv.gz', 'title.principals.tsv.gz']:
    path = cache / name
    metadata_path = cache / (name + '.json')
    url = 'https://datasets.imdbws.com/' + name
    if not path.exists():
        print('Downloading official research file:', name, flush=True)
        checksum = hashlib.sha256()
        temporary = path.with_suffix('.tmp')
        with urllib.request.urlopen(url, timeout=60) as response, temporary.open('wb') as file:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                checksum.update(chunk)
                file.write(chunk)
        temporary.replace(path)
        metadata = {'url': url, 'sha256': checksum.hexdigest(), 'retrieved_at': datetime.now(timezone.utc).isoformat()}
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
    datasets.append(metadata)
    examined = 0
    with gzip.open(path, 'rt', encoding='utf-8') as file:
        next(file)
        for line in file:
            title = line.split('\t', 1)[0]
            wanted = person_nodes if name == 'name.basics.tsv.gz' else title_nodes
            if title not in wanted:
                continue
            fields = line.rstrip('\n').split('\t')
            examined += 1
            if name == 'title.basics.tsv.gz':
                for node_id in title_nodes[title]:
                    same_title = fields[2].casefold() in node_names[node_id] or fields[3].casefold() in node_names[node_id]
                    if same_title and fields[5] in film_years[node_id]:
                        validated_titles.add(node_id)
                continue
            if name == 'name.basics.tsv.gz':
                for node_id in person_nodes[title]:
                    if fields[1].casefold() in node_names[node_id]:
                        validated_people.add(node_id)
                continue
            for relation, person, edge_id, film_node, person_node in queries[title]:
                if film_node not in validated_titles or person_node not in validated_people:
                    continue
                if name == 'title.crew.tsv.gz':
                    found = relation == 'directed_by' and person in fields[1].split(',')
                else:
                    category = fields[3]
                    expected = {'cast_member': ['actor', 'actress', 'self'], 'directed_by': ['director'], 'music_by': ['composer']}[relation]
                    found = person == fields[2] and category in expected
                if found:
                    matches[name].add(edge_id)
    print(name, 'matching-title rows examined:', examined, 'supported graph edges:', len(matches[name]), flush=True)

result = {
    'graph_sha256': hashlib.sha256(graph_path.read_bytes()).hexdigest(),
    'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    'datasets': datasets,
    'eligible_edges': sorted(eligible_edges),
    'validated_film_nodes': len(validated_titles),
    'validated_person_nodes': len(validated_people),
    'matches': {name: sorted(edge_ids) for name, edge_ids in matches.items()},
    'policy': 'Exact original title/person identifiers, matching title and release year, matching documented person-name alias and explicit credit category. Missing principal credits are not contradictions. These are comparison outcomes, not a redistribution of IMDb source rows. Known original IMDb citations are handled separately by verify-benchmark.py.',
    'attribution': 'Information courtesy of IMDb (https://www.imdb.com). Used with permission.',
    'human_review_required': False,
}
output = Path('results/graph-quality/film-id-checks.json')
output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('Saved comparison results:', output, flush=True)
