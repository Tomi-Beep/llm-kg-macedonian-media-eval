import hashlib
import itertools
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

graph_path = Path('data/media-knowledge-graph-expanded.json')
graph_hash = hashlib.sha256(graph_path.read_bytes()).hexdigest()
graph = json.loads(graph_path.read_text(encoding='utf-8'))
nodes = graph['nodes']
randomizer = random.Random(20261208)
target_size = 2000
adjacency = defaultdict(list)
all_adjacency = defaultdict(list)
available_pairs = {(edge['from'], edge['relation']) for edge in graph['edges']}
name_owners = defaultdict(set)
for node_id, record in nodes.items():
    for name in [record['label']] + record['aliases']:
        name_owners[name.casefold()].add(node_id)
for edge in graph['edges']:
    all_adjacency[(edge['from'], edge['relation'], 'out')].append((edge['to'], edge['id']))
    all_adjacency[(edge['to'], edge['relation'], 'in')].append((edge['from'], edge['id']))
    usable = False
    for assertion in edge['assertions']:
        if not assertion.get('qualifiers') and assertion.get('rank') != 'deprecated':
            usable = True
    if usable:
        adjacency[(edge['from'], edge['relation'], 'out')].append((edge['to'], edge['id']))
        adjacency[(edge['to'], edge['relation'], 'in')].append((edge['from'], edge['id']))

# Split by starting entity. A branching question must have both starts in one split.
entity_splits = {}
for node_id, record in nodes.items():
    group = record['original_id']
    identities = record.get('external_ids', {}).get('wikidata', [])
    if len(identities) == 1:
        group = 'wd:' + identities[0]
    number = int(hashlib.sha256(group.encode()).hexdigest()[:8], 16)
    entity_splits[node_id] = 'development' if number % 5 == 0 else 'test'


def query(start, steps, include_qualified=False):
    connections = all_adjacency if include_qualified else adjacency
    frontier = [(start, [])]
    for relation, direction in steps:
        following = []
        for entity, proof in frontier:
            for neighbor, fact_id in connections.get((entity, relation, direction), []):
                following.append((neighbor, proof + [fact_id]))
        # Exclude overly broad queries, never truncate their reference answers.
        if len(following) > 2000:
            return None
        frontier = following
    answers = {}
    for entity, proof in frontier:
        answers.setdefault(entity, [])
        if proof not in answers[entity]:
            answers[entity].append(proof)
    return answers


def candidate(starts, steps, wording, family, category, answers, exclude_start=False):
    if answers is None:
        return
    if exclude_start:
        answers = {entity: paths for entity, paths in answers.items() if entity not in starts}
    # No manual interpretation of qualifiers: select only queries whose complete
    # answers and proofs are unchanged when qualified edges are included.
    full_answers = query(starts[0], steps, include_qualified=True)
    if category == 'branching':
        second = query(starts[1], steps, include_qualified=True)
        if full_answers is None or second is None:
            return
        full_answers = {entity: [a + b for a in full_answers[entity] for b in second[entity]] for entity in full_answers.keys() & second.keys()}
    if full_answers is None:
        return
    if exclude_start:
        full_answers = {entity: paths for entity, paths in full_answers.items() if entity not in starts}
    if full_answers != answers:
        return
    if category != 'missing_evidence' and not answers:
        return
    if len(answers) > 20 or sum(len(paths) for paths in answers.values()) > 500:
        return
    if any(nodes[entity]['type'].startswith('Wikimedia ') for entity in answers):
        return
    splits = {entity_splits[start] for start in starts}
    if len(splits) != 1:
        return
    split = next(iter(splits))
    formal_query = {'starts': starts, 'steps': steps, 'operator': 'intersection' if category == 'branching' else 'chain', 'exclude_start': exclude_start}
    identity = json.dumps(formal_query, sort_keys=True)
    question_id = 'question:' + hashlib.sha256(identity.encode()).hexdigest()[:20]
    if question_id in seen:
        return
    seen.add(question_id)
    options = []
    for entity in sorted(answers):
        options.append({'id': entity, 'label': nodes[entity]['label'], 'fact_paths': sorted(answers[entity])})
    fact_count = len(steps)
    if category == 'branching':
        fact_count = 2
    if category == 'missing_evidence':
        fact_count = 0
    item = {'id': question_id, 'question': wording, 'reference': {'structure': 'branching' if category == 'branching' else 'chain', 'fact_count': fact_count, 'starts': starts, 'relations': [step[0] for step in steps], 'directions': [step[1] for step in steps], 'answers': options, 'answerability': 'insufficient_in_graph' if category == 'missing_evidence' else 'answerable', 'split': split, 'review_status': 'automatically_derived', 'annotation_method': 'complete query answers and supporting paths from the frozen graph', 'graph_sha256': graph_hash, 'query': formal_query, 'family': family, 'category': category, 'difficulty_basis': 'Required edges in the specified semantic query, not shortest untyped graph distance.'}}
    key = (split, category)
    if key not in pools:
        pools[key] = {}
    if family not in pools[key]:
        pools[key][family] = []
    pools[key][family].append(item)


pools = {}
seen = set()
anchors = [key for key, record in nodes.items() if len(name_owners[record['label'].casefold()]) == 1 and record['entity_kind'] != 'release' and not record['label'].startswith('Q') and not record['type'].startswith('Wikimedia ')]
randomizer.shuffle(anchors)

# Wording expresses the semantic role; it never supplies the start ID or route.
roles = {
    'music_by': 'автор на музиката', 'directed_by': 'режисер', 'cast_member': 'член на актерската екипа',
    'credited_to': 'артист наведен во артистичкиот кредит', 'composed_by': 'автор на музиката',
    'lyrics_by': 'автор на текстот', 'arranged_by': 'автор на аранжманот', 'written_by': 'автор наведен без посебно раздвојување на музика и текст',
    'vocal_performance_by': 'артист со вокален кредит', 'instrument_performance_by': 'артист со инструментален кредит',
    'performed_by': 'кредитиран изведувач', 'produced_by': 'продуцент', 'mixed_by': 'автор на миксот',
    'conducted_by': 'диригент', 'orchestrated_by': 'оркестратор', 'programmed_by': 'артист со кредит за програмирање',
    'orchestra_performance_by': 'оркестар со експлицитен изведувачки кредит', 'remixed_by': 'автор на ремиксот',
    'recording_engineered_by': 'тонски инженер за снимањето', 'mastered_by': 'автор на мастерингот', 'edited_by': 'монтажер на снимката',
}
for relation, schema in graph['relations'].items():
    if relation.startswith('mb:artist:'):
        roles[relation] = 'артист со кредит за „' + schema.get('upstream_type', relation) + '“'

templates = []
for relation, role in roles.items():
    templates.append((relation + ':out', [(relation, 'out')], 'Според графот, наведи ' + role + ' за „{name}“.', False))
    noun = 'екранско дело' if relation in ['music_by', 'directed_by', 'cast_member'] else 'музичко дело или снимка'
    templates.append((relation + ':in', [(relation, 'in')], 'Според графот, наведи ' + noun + ' со кредит за „{name}“ како ' + role + '.', False))
templates += [
    ('artist_release', [('released', 'out')], 'Според графот, наведи албум, сингл, EP или друга група изданија во чиј артистички кредит е наведен „{name}“.', False),
    ('recording_work', [('recording_of', 'out')], 'Според графот, наведи едно музичко дело наведено како изведено во снимката „{name}“.', False),
    ('work_recording', [('recording_of', 'in')], 'Според графот, наведи снимка на музичкото дело „{name}“.', False),
    ('festival_winner', [('winning_work', 'out')], 'Според графот, која песна победила на „{name}“?', False),
    ('film_composer_album', [('music_by', 'out'), ('released', 'out')], 'Според графот, наведи музичко издание во чиј артистички кредит е автор на музиката за „{name}“.', False),
    ('director_cast', [('directed_by', 'in'), ('cast_member', 'out')], 'Според графот, наведи член на актерска екипа на екранско дело режирано од „{name}“.', False),
    ('cast_colleague', [('cast_member', 'in'), ('cast_member', 'out')], 'Според графот, наведи друг член на актерска екипа кој е кредитиран во исто екранско дело со „{name}“.', True),
    ('shared_composer_film', [('music_by', 'out'), ('music_by', 'in')], 'Според графот, наведи друго екранско дело со ист автор на музиката како „{name}“.', True),
    ('recording_composer', [('recording_of', 'out'), ('composed_by', 'out')], 'Според графот, наведи автор на музиката на делото изведено во снимката „{name}“.', False),
    ('recording_lyricist', [('recording_of', 'out'), ('lyrics_by', 'out')], 'Според графот, наведи автор на текстот на делото изведено во снимката „{name}“.', False),
    ('album_recording', [('has_edition', 'out'), ('contains_recording', 'out')], 'Според графот, наведи снимка од конкретно издание на „{name}“.', False),
    ('work_vocalist', [('recording_of', 'in'), ('vocal_performance_by', 'out')], 'Според графот, наведи артист со вокален кредит на снимка на музичкото дело „{name}“.', False),
    ('album_edition_artist', [('has_edition', 'out'), ('release_credited_to', 'out')], 'Според графот, наведи артист од артистичкиот кредит на конкретно издание на „{name}“.', False),
    ('album_recording_credit', [('has_edition', 'out'), ('contains_recording', 'out'), ('credited_to', 'out')], 'Според графот, наведи артист од артистичкиот кредит на снимка во конкретно издание на „{name}“.', False),
    ('album_instrumentalist', [('has_edition', 'out'), ('contains_recording', 'out'), ('instrument_performance_by', 'out')], 'Според графот, наведи артист со инструментален кредит на снимка во конкретно издание на „{name}“.', False),
    ('composer_recording', [('composed_by', 'in'), ('recording_of', 'in')], 'Според графот, наведи снимка на дело за кое „{name}“ е автор на музиката.', False),
    ('cast_composer_album', [('cast_member', 'in'), ('music_by', 'out'), ('released', 'out')], 'Според графот, наведи музичко издание во чиј артистички кредит е автор на музиката за екранско дело во кое е кредитиран „{name}“.', False),
    ('director_composer_album', [('directed_by', 'in'), ('music_by', 'out'), ('released', 'out')], 'Според графот, наведи музичко издание во чиј артистички кредит е автор на музиката за екранско дело режирано од „{name}“.', False),
    ('album_work', [('has_edition', 'out'), ('contains_recording', 'out'), ('recording_of', 'out')], 'Според графот, наведи музичко дело изведено во снимка од конкретно издание на „{name}“.', False),
    ('album_producer', [('has_edition', 'out'), ('contains_recording', 'out'), ('produced_by', 'out')], 'Според графот, наведи продуцент на снимка од конкретно издание на „{name}“.', False),
    ('album_vocalist', [('has_edition', 'out'), ('contains_recording', 'out'), ('vocal_performance_by', 'out')], 'Според графот, наведи артист со вокален кредит на снимка во конкретно издание на „{name}“.', False),
    ('edition_artist_work', [('release_credited_to', 'in'), ('contains_recording', 'out'), ('recording_of', 'out')], 'Според графот, наведи музичко дело изведено во снимка од конкретно издание што го наведува „{name}“ во својот артистички кредит.', False),
    ('film_composer_recording', [('music_by', 'out'), ('released', 'out'), ('has_edition', 'out'), ('contains_recording', 'out')], 'Според графот, наведи снимка од издание на албум или друга група изданија во чиј артистички кредит е автор на музиката за „{name}“.', False),
    ('album_work_composer', [('has_edition', 'out'), ('contains_recording', 'out'), ('recording_of', 'out'), ('composed_by', 'out')], 'Според графот, наведи автор на музиката на дело изведено во снимка од конкретно издание на „{name}“.', False),
    ('album_work_lyricist', [('has_edition', 'out'), ('contains_recording', 'out'), ('recording_of', 'out'), ('lyrics_by', 'out')], 'Според графот, наведи автор на текстот на дело изведено во снимка од конкретно издание на „{name}“.', False),
    ('composer_album', [('composed_by', 'in'), ('recording_of', 'in'), ('contains_recording', 'in'), ('has_edition', 'in')], 'Според графот, наведи албум или друга група изданија чие конкретно издание содржи снимка на дело со музика од „{name}“.', False),
    ('film_work_vocalist', [('music_by', 'out'), ('composed_by', 'in'), ('recording_of', 'in'), ('vocal_performance_by', 'out')], 'Според графот, наведи артист со вокален кредит на снимка на дело со музика од автор на музиката за екранското дело „{name}“.', False),
    ('cast_composer_edition', [('cast_member', 'in'), ('music_by', 'out'), ('released', 'out'), ('has_edition', 'out')], 'Според графот, наведи конкретно издание на албум или друга група изданија во чиј артистички кредит е автор на музиката за екранско дело во кое е кредитиран „{name}“.', False),
    ('director_composer_edition', [('directed_by', 'in'), ('music_by', 'out'), ('released', 'out'), ('has_edition', 'out')], 'Според графот, наведи конкретно издание на албум или друга група изданија во чиј артистички кредит е автор на музиката за екранско дело режирано од „{name}“.', False),
    ('album_recording_colleague', [('released', 'out'), ('has_edition', 'out'), ('contains_recording', 'out'), ('credited_to', 'out')], 'Според графот, наведи друг артист од кредитот на снимка во конкретно издание на албум или друга група изданија што го наведува „{name}“ во својот артистички кредит.', True),
    ('album_vocal_colleague', [('released', 'out'), ('has_edition', 'out'), ('contains_recording', 'out'), ('vocal_performance_by', 'out')], 'Според графот, наведи друг артист со вокален кредит на снимка во конкретно издание на албум или друга група изданија што го наведува „{name}“ во својот артистички кредит.', True),
    ('album_instrument_colleague', [('released', 'out'), ('has_edition', 'out'), ('contains_recording', 'out'), ('instrument_performance_by', 'out')], 'Според графот, наведи друг артист со инструментален кредит на снимка во конкретно издание на албум или друга група изданија што го наведува „{name}“ во својот артистички кредит.', True),
    ('edition_artist_composer', [('release_credited_to', 'in'), ('contains_recording', 'out'), ('recording_of', 'out'), ('composed_by', 'out')], 'Според графот, наведи автор на музиката на дело изведено во снимка од конкретно издание што го наведува „{name}“ во својот артистички кредит.', False),
    ('edition_artist_lyricist', [('release_credited_to', 'in'), ('contains_recording', 'out'), ('recording_of', 'out'), ('lyrics_by', 'out')], 'Според графот, наведи автор на текстот на дело изведено во снимка од конкретно издание што го наведува „{name}“ во својот артистички кредит.', False),
    ('cast_composer_edition_album', [('cast_member', 'in'), ('music_by', 'out'), ('release_credited_to', 'in'), ('has_edition', 'in')], 'Според графот, наведи албум или друга група изданија со конкретно издание во чиј артистички кредит е автор на музиката за екранско дело во кое е кредитиран „{name}“.', False),
]

for family, steps, wording, exclude_start in templates:
    category = str(len(steps)) + '_hop'
    for start in anchors:
        if not adjacency.get((start, steps[0][0], steps[0][1])):
            continue
        answers = query(start, steps)
        candidate([start], steps, wording.format(name=nodes[start]['label']), family, category, answers, exclude_start)

# Shared contributors require evidence from both named works.
for relation in ['cast_member', 'directed_by', 'music_by', 'composed_by', 'lyrics_by', 'vocal_performance_by', 'instrument_performance_by']:
    pairs = set()
    by_target = defaultdict(list)
    for start in anchors:
        for target, fact_id in adjacency.get((start, relation, 'out'), []):
            by_target[target].append(start)
    for starts in by_target.values():
        randomizer.shuffle(starts)
        # Large contributor hubs provide many equivalent pairs; use a fixed sample.
        for first, second in itertools.islice(itertools.combinations(starts, 2), 400):
            pair = tuple(sorted([first, second]))
            if pair in pairs:
                continue
            pairs.add(pair)
            first, second = pair
            left = query(first, [(relation, 'out')])
            right = query(second, [(relation, 'out')])
            answers = {}
            for target in left.keys() & right.keys():
                answers[target] = [a + b for a in left[target] for b in right[target]]
            wording = 'Според графот, наведи заеднички ' + roles[relation] + ' за „' + nodes[first]['label'] + '“ и „' + nodes[second]['label'] + '“.'
            candidate(list(pair), [(relation, 'out')], wording, 'shared:' + relation, 'branching', answers)

# Absence means unsupported in this frozen graph, not false in the real world.
for relation in ['music_by', 'composed_by', 'lyrics_by', 'arranged_by', 'vocal_performance_by', 'instrument_performance_by']:
    if relation not in graph['relations']:
        continue
    for start in anchors:
        if nodes[start]['type'] not in graph['relations'][relation]['from_types']:
            continue
        if (start, relation) in available_pairs:
            continue
        wording = 'Само според овој граф, наведи ' + roles[relation] + ' за „' + nodes[start]['label'] + '“, или кажи дека нема доволно докази.'
        candidate([start], [(relation, 'out')], wording, 'missing:' + relation, 'missing_evidence', {})

# Round-robin selection gives small relation families a place beside large ones.
questions = []
weights = {'1_hop': .20, '2_hop': .25, '3_hop': .20, '4_hop': .20, 'branching': .10, 'missing_evidence': .05}
for split, size in [('development', target_size // 5), ('test', target_size - target_size // 5)]:
    for category, weight in weights.items():
        families = pools.get((split, category), {})
        for pool in families.values():
            randomizer.shuffle(pool)
        quota = round(size * weight)
        selected = []
        while len(selected) < quota:
            added = False
            for family in sorted(families):
                if families[family] and len(selected) < quota:
                    selected.append(families[family].pop())
                    added = True
            if not added:
                break
        questions.extend(selected)
        print(split, category, 'selected', len(selected), 'target', quota)

# If a difficult slice is genuinely sparse, fill from the remaining families and report it.
for split, size in [('development', target_size // 5), ('test', target_size - target_size // 5)]:
    remaining = size - sum(q['reference']['split'] == split for q in questions)
    while remaining > 0:
        added = False
        for category in ['1_hop', '2_hop', '3_hop', '4_hop', 'branching']:
            for family in sorted(pools.get((split, category), {})):
                pool = pools[(split, category)][family]
                if pool and remaining:
                    questions.append(pool.pop())
                    remaining -= 1
                    added = True
        if not added:
            break
questions.sort(key=lambda q: (q['reference']['split'], q['reference']['category'], q['id']))
with open('data/media-questions-expanded.json', 'w', encoding='utf-8') as file:
    json.dump(questions, file, ensure_ascii=False, indent=2)
print('Questions:', len(questions))
print('Categories:', dict(Counter(q['reference']['category'] for q in questions)))
print('Families:', dict(Counter(q['reference']['family'] for q in questions)))
print('Start overlap between splits:', set(s for q in questions if q['reference']['split'] == 'development' for s in q['reference']['starts']) & set(s for q in questions if q['reference']['split'] == 'test' for s in q['reference']['starts']))
for split in ['development', 'test']:
    selected = [q for q in questions if q['reference']['split'] == split]
    generic = sum(any(relation == 'credited_to' for relation, direction in q['reference']['query']['steps']) for q in selected)
    print(split, 'questions involving generic recording credits:', generic, '/', len(selected))
