import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# This script reads the frozen data. It never calls a model or changes the graph.
graph_path = Path('data/media-knowledge-graph-expanded.json')
archive_path = Path('data/media-source-snapshots.zip')
graph = json.loads(graph_path.read_text(encoding='utf-8'))
nodes = graph['nodes']
edges = graph['edges']
sources = graph['sources']
input_paths = [graph_path, archive_path]
for name in ['media-questions-expanded', 'search-check-questions', 'development-iteration', 'development-check', 'evaluation-splits']:
    input_paths.append(Path('data/' + name + '.json'))
input_hashes = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in input_paths}
report = {
    'input_sha256': input_hashes,
    'audit_code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    'method': 'Domain-specific test-driven quality checks adapted to JSON; independent frozen-source comparisons, not RDFUnit or a factual accuracy gold standard.',
    'references': {
        'construction_and_quality': 'https://doi.org/10.3390/info15080509',
        'test_driven_quality': 'https://doi.org/10.1145/2566486.2568002',
        'musicbrainz_entities': 'https://musicbrainz.org/doc/MusicBrainz_Entity',
        'musicbrainz_credits': 'https://musicbrainz.org/doc/Artist_Credits',
        'wikidata_model': 'https://www.wikidata.org/wiki/Wikidata:Data_model',
    },
    'issues': [],
}
issues = report['issues']

# 1. Basic structure and source archive integrity.
edge_ids = Counter(edge['id'] for edge in edges)
triples = Counter((edge['from'], edge['relation'], edge['to']) for edge in edges)
for edge in edges:
    if edge['from'] not in nodes or edge['to'] not in nodes:
        issues.append({'check': 'missing_endpoint', 'edge': edge['id']})
    if edge['relation'] not in graph['relations']:
        issues.append({'check': 'undefined_relation', 'edge': edge['id']})
    if not edge.get('assertions'):
        issues.append({'check': 'missing_assertions', 'edge': edge['id']})
    for assertion in edge.get('assertions', []):
        if assertion.get('source_id') not in sources:
            issues.append({'check': 'missing_source', 'edge': edge['id']})
for node_id, node in nodes.items():
    for field in ['label', 'type', 'entity_kind', 'original_id']:
        if not isinstance(node.get(field), str) or not node[field]:
            issues.append({'check': 'missing_node_field', 'node': node_id, 'field': field})
report['structure'] = {
    'nodes_examined': len(nodes), 'edges_examined': len(edges),
    'relations': len(graph['relations']),
    'duplicate_edge_ids': {key: count for key, count in edge_ids.items() if count > 1},
    'duplicate_triples': [list(key) + [count] for key, count in triples.items() if count > 1],
    'violations': len(issues),
}
payloads = {}
html_sources = {}
source_checks = {}
with zipfile.ZipFile(archive_path) as archive:
    index = json.loads(archive.read('index.json'))
    eligible_artists = json.loads(archive.read('eligible-artists.json'))
    film_rows = json.loads(archive.read('eligible-films.json'))['rows']
    mapping_rows = json.loads(archive.read('musicbrainz-wikidata-mappings.json'))
    pilot = json.loads(archive.read('pilot.json'))
    members = set(archive.namelist())
    for source_id, source in sources.items():
        member = source.get('member')
        checked = {'member': member, 'recorded_sha256': source.get('sha256')}
        if member not in members:
            checked['status'] = 'missing_member'
        else:
            raw = archive.read(member)
            checked['computed_sha256'] = hashlib.sha256(raw).hexdigest()
            checked['status'] = 'no_recorded_checksum'
            if source.get('sha256'):
                checked['status'] = 'matched' if checked['computed_sha256'] == source['sha256'] else 'checksum_mismatch'
                if checked['status'] == 'matched' and source.get('checksum_basis') == 'archived_content':
                    checked['status'] = 'matched_archived_baseline'
            if raw.lstrip().startswith((b'{', b'[')):
                payloads[source_id] = json.loads(raw)
            else:
                html_sources[source_id] = raw.decode('utf-8')
        source_checks[source_id] = checked
report['sources'] = {
    'examined': len(sources), 'checksum_status': dict(Counter(row['status'] for row in source_checks.values())),
    'json_sources': len(payloads),
    'missing_url': [key for key, source in sources.items() if not source.get('url')],
    'missing_retrieval_time': [key for key, source in sources.items() if not source.get('retrieved_at')],
    'retrieval_dates': sorted({source.get('retrieved_at', '')[:10] for source in sources.values()}),
    'collection_failed_requests': index.get('failed_requests', []),
    'type_lookup_failures': index.get('type_lookup_failures', []),
    'archive_matches_recorded_hash': input_hashes[str(archive_path)] == graph['collection']['source_archive_sha256'],
    'checks': source_checks,
    'note': 'A newly computed legacy checksum identifies current archived bytes; it does not retroactively verify the original download. Retrieval time is not fact verification time.',
}

# 2. Source identities and independent source facts.
# Keys use original provider IDs, not local n123 IDs or matching names.
owners = defaultdict(set)
node_names = defaultdict(set)
for node_id, node in nodes.items():
    owners[node['original_id']].add(node_id)
    for qid in node.get('external_ids', {}).get('wikidata', []):
        owners['wd:' + qid].add(node_id)
    for mbid in node.get('external_ids', {}).get('musicbrainz_artists', []):
        owners['mb:artist:' + mbid].add(node_id)
    for name in [node['label']] + node['aliases']:
        node_names[name.casefold()].add(node_id)
node_identifiers = defaultdict(set)
for original, node_ids in owners.items():
    for node_id in node_ids:
        node_identifiers[node_id].add(original)
raw_identity_links = defaultdict(set)
expected = defaultdict(list)
source_kinds = defaultdict(set)
raw_artist_types = defaultdict(set)
expected_types = defaultdict(set)
human_sources = defaultdict(set)
raw_mk_names = set()
mk_release_seeds = set()
list_article_sources = defaultdict(set)


def record_fact(source_id, subject, relation, target, context):
    key = (source_id, subject, relation, target)
    if context not in expected[key]:
        expected[key].append(context)


# This explicit mapping is the audit's domain rule, not imported from build-graph.py.
role_relations = {
    'vocal': 'vocal_performance_by', 'instrument': 'instrument_performance_by',
    'composer': 'composed_by', 'lyricist': 'lyrics_by', 'writer': 'written_by',
    'arranger': 'arranged_by', 'performer': 'performed_by',
    'performing orchestra': 'orchestra_performance_by', 'conductor': 'conducted_by',
    'producer': 'produced_by', 'mix': 'mixed_by', 'recording': 'recording_engineered_by',
    'mastering': 'mastered_by', 'editor': 'edited_by', 'remixer': 'remixed_by',
    'orchestrator': 'orchestrated_by', 'programming': 'programmed_by',
}
wd_relations = {'P57': 'directed_by', 'P86': 'music_by', 'P161': 'cast_member'}
collection_kinds = {'artists': 'artist', 'release-groups': 'release-group', 'releases': 'release', 'recordings': 'recording', 'works': 'work'}
for source_id, payload in payloads.items():
    url = sources[source_id]['url']
    for qid, item in payload.get('entities', {}).items():
        original = 'wd:' + qid
        for language, label in item.get('labels', {}).items():
            if language == 'mk':
                raw_mk_names.update(owners.get(original, set()))
        for statement in item.get('claims', {}).get('P434', []):
            snak = statement['mainsnak']
            if statement.get('rank') != 'deprecated' and snak.get('snaktype') == 'value':
                raw_identity_links[snak['datavalue']['value']].add(qid)
        for property_id, relation in wd_relations.items():
            for statement in item.get('claims', {}).get(property_id, []):
                snak = statement['mainsnak']
                if statement.get('rank') == 'deprecated' or snak.get('snaktype') != 'value':
                    continue
                target = snak.get('datavalue', {}).get('value', {})
                if isinstance(target, dict) and 'id' in target:
                    context = {'qualifiers': statement.get('qualifiers', {}), 'rank': statement.get('rank'), 'references': statement.get('references', [])}
                    record_fact(source_id, original, relation, 'wd:' + target['id'], context)
        for statement in item.get('claims', {}).get('P31', []):
            value = statement.get('mainsnak', {}).get('datavalue', {}).get('value', {})
            if statement.get('rank') != 'deprecated' and isinstance(value, dict):
                if value.get('id') in ['Q215380', 'Q2301325']:
                    source_kinds[original].add('artist')
                if value.get('id') == 'Q13406463':
                    list_article_sources[original].add(source_id)
            if statement.get('rank') != 'deprecated' and isinstance(value, dict) and value.get('id') == 'Q5':
                source_kinds[original].add('artist')
                expected_types[original].add('person')
                human_sources[(original, 'Wikidata')].add(source_id)
    match = re.search(r'/ws/2/(artist|recording|release-group|release|work)/[0-9a-f-]{36}', url)
    root_kind = match.group(1) if match else None
    queue = [(payload, root_kind)]
    while queue:
        record, kind = queue.pop()
        if not isinstance(record, dict):
            continue
        for field, child_kind in collection_kinds.items():
            for child in record.get(field, []):
                queue.append((child, child_kind))
        if not kind or 'id' not in record:
            continue
        original = 'mb:' + kind + ':' + record['id']
        source_kinds[original].add(kind)
        if kind == 'release' and record.get('country') == 'MK' and len(record.get('release-events', [])) <= 1:
            mk_release_seeds.update(owners.get(original, set()))
        if kind == 'artist':
            if record.get('type'):
                raw_artist_types[original].add(record['type'])
                type_name = {'Person': 'person', 'Group': 'music_group', 'Orchestra': 'orchestra', 'Choir': 'choir', 'Character': 'fictional_character', 'Other': 'other_artist'}.get(record['type'])
                if type_name:
                    expected_types[original].add(type_name)
                if record['type'] == 'Person':
                    human_sources[(original, 'MusicBrainz')].add(source_id)
            for alias in record.get('aliases', []):
                if alias.get('locale') in ['mk', 'mk_MK']:
                    raw_mk_names.update(owners.get(original, set()))
        if kind == 'work' and record.get('type'):
            expected_types[original].add('music_work:' + record['type'])
        for credit in record.get('artist-credit', []):
            if not isinstance(credit, dict) or 'artist' not in credit:
                continue
            artist = credit['artist']
            target = 'mb:artist:' + artist['id']
            queue.append((artist, 'artist'))
            if kind == 'recording':
                record_fact(source_id, original, 'credited_to', target, {})
            if kind == 'release':
                record_fact(source_id, original, 'release_credited_to', target, {})
            if kind == 'release-group':
                record_fact(source_id, target, 'released', original, {})
        if kind == 'release-group':
            for release in record.get('releases', []):
                record_fact(source_id, original, 'has_edition', 'mb:release:' + release['id'], {})
        if kind == 'release':
            group = record.get('release-group')
            if group:
                queue.append((group, 'release-group'))
                record_fact(source_id, 'mb:release-group:' + group['id'], 'has_edition', original, {})
            for medium in record.get('media', []):
                for track in medium.get('tracks', []):
                    recording = track.get('recording')
                    if recording:
                        queue.append((recording, 'recording'))
                        context = {'track': {key: value for key, value in track.items() if key != 'recording'}, 'medium': {key: value for key, value in medium.items() if key != 'tracks'}}
                        record_fact(source_id, original, 'contains_recording', 'mb:recording:' + recording['id'], context)
        if kind == 'recording':
            for release in record.get('releases', []):
                record_fact(source_id, 'mb:release:' + release['id'], 'contains_recording', original, {})
        if kind in ['recording', 'work']:
            for relationship in record.get('relations', []):
                target_kind = relationship.get('target-type')
                target = relationship.get(target_kind, {})
                if target_kind not in ['artist', 'work'] or 'id' not in target:
                    continue
                queue.append((target, target_kind))
                relation = role_relations.get(relationship['type']) if target_kind == 'artist' else None
                if target_kind == 'work' and relationship['type'] == 'performance':
                    relation = 'recording_of'
                if relation is None:
                    relation = 'mb:' + target_kind + ':' + relationship['type-id'] + ':' + relationship['direction']
                context = {key: value for key, value in relationship.items() if key not in ['artist', 'work']}
                record_fact(source_id, original, relation, 'mb:' + target_kind + ':' + target['id'], context)

# Mapping-table rows are checked against the actual SPARQL response, not trusted alone.
mapping_checks = []
for row in mapping_rows:
    source_id = 'source:expanded:' + row['source_key'][:20]
    bindings = payloads.get(source_id, {}).get('results', {}).get('bindings', [])
    supported = any(binding.get('artist', binding.get('item', {})).get('value', '').endswith('/' + row['qid']) and binding.get('mbid', {}).get('value') == row['mbid'] for binding in bindings)
    # The archived query may name its Wikidata variable differently.
    if not supported:
        supported = any(any(value.get('value', '').endswith('/' + row['qid']) for value in binding.values()) and any(value.get('value') == row['mbid'] for value in binding.values()) for binding in bindings)
    mapping_checks.append({'mbid': row['mbid'], 'qid': row['qid'], 'status': 'verified' if supported else 'unverified'})
    if supported:
        raw_identity_links[row['mbid']].add(row['qid'])
identity_issues = []
merged_checked = 0
for node_id, node in nodes.items():
    for mbid in node.get('external_ids', {}).get('musicbrainz_artists', []):
        qids = node.get('external_ids', {}).get('wikidata', [])
        if qids:
            merged_checked += 1
            if len(qids) != 1 or raw_identity_links[mbid] != set(qids):
                identity_issues.append({'node': node_id, 'mbid': mbid, 'claimed_wikidata': qids, 'source_wikidata': sorted(raw_identity_links[mbid])})
report['identity'] = {
    'merged_artist_identifiers_examined': merged_checked, 'unsupported_or_ambiguous_merges': identity_issues,
    'provider_ids_owned_by_multiple_nodes': {key: sorted(value) for key, value in owners.items() if len(value) > 1},
    'mapping_table_checks': dict(Counter(row['status'] for row in mapping_checks)),
    'unverified_mapping_rows': [row for row in mapping_checks if row['status'] != 'verified'],
    'note': 'Explicit identifiers only. Agreement with source identifiers is not independent proof of real-world identity.',
}
type_retention = []
type_retention_checked = set()
for original, source_types in expected_types.items():
    for node_id in owners.get(original, set()):
        type_retention_checked.add(node_id)
        missing_types = source_types - set(nodes[node_id]['types'])
        if missing_types:
            type_retention.append({'node': node_id, 'source_identity': original, 'missing_types': sorted(missing_types)})
report['specific_type_retention'] = {'nodes_examined': len(type_retention_checked), 'missing_source_types': type_retention, 'note': 'Checks explicit MusicBrainz artist/work types and Wikidata human (Q5) only. It is not full Wikidata subclass reasoning.'}
corroborated = []
type_conflicts = []
for node_id, node in nodes.items():
    wd_sources = set()
    mb_sources = set()
    mb_types = set()
    for original in node_identifiers[node_id]:
        wd_sources.update(human_sources[(original, 'Wikidata')])
        mb_sources.update(human_sources[(original, 'MusicBrainz')])
        mb_types.update(raw_artist_types[original])
    if wd_sources and mb_sources:
        corroborated.append({'node': node_id, 'claim': 'person', 'Wikidata': sorted(wd_sources), 'MusicBrainz': sorted(mb_sources)})
    elif wd_sources and mb_types and 'Person' not in mb_types:
        type_conflicts.append({'node': node_id, 'Wikidata': 'person', 'MusicBrainz': sorted(mb_types)})
report['cross_provider_agreement'] = {'corroborated_person_types': corroborated, 'type_conflicts': type_conflicts, 'note': 'Same identifier-linked entity and same person-type claim in two providers. Provider independence is not established; this is not corroboration of every film or music relationship.'}


def source_text(value):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', value)).split())


legacy_names = defaultdict(list)
for node_id, node in nodes.items():
    if node['original_id'].startswith(('makfest:', 'zamp:')):
        prefix = ':'.join(node['original_id'].split(':')[:2])
        legacy_names[(prefix, source_text(node['label']).casefold())].append(node['original_id'])
html_rows = []
html_seed_nodes = set()
scope_documents = []
for source_id, raw in html_sources.items():
    url = sources[source_id]['url']
    subject = None
    supported = False
    if url == 'https://foltin.mk/about':
        subject = 'wd:Q5464876'
        paragraphs = [source_text(p) for p in re.findall(r'<p\b[^>]*>(.*?)</p>', raw, re.S)]
        supported = any('Foltin is a music group from Bitola' in p for p in paragraphs)
    if url == 'https://ohridskoleto.com.mk/en/events/petri-ceku-guitar-kosovo-croatia/':
        subject = 'wd:Q7178837'
        headings = [source_text(h) for h in re.findall(r'<h1\b[^>]*>(.*?)</h1>', raw, re.S)]
        supported = any('Petri Çeku' in h and 'guitar' in h for h in headings) and 'Petrit Çeku' in source_text(raw) and 'Programme:' in source_text(raw)
    if subject:
        matched_nodes = owners.get(subject, set())
        scope_documents.append({'source': source_id, 'subject': subject, 'matched': supported and len(matched_nodes) == 1})
        if supported and len(matched_nodes) == 1:
            html_seed_nodes.update(matched_nodes)
    if sources[source_id]['url'] == 'https://www.makfest.mk/winners':
        for block in re.findall(r'<article\b.*?</article>', raw, re.S):
            year = source_text(re.search(r'<span[^>]*>(.*?)</span>', block, re.S)[1])
            performer = source_text(re.search(r'<h3[^>]*>(.*?)</h3>', block, re.S)[1])
            title = source_text(re.search(r'<p[^>]*>(.*?)</p>', block, re.S)[1])
            title = re.sub(r'^Песна\s*:\s*', '', title)
            works = legacy_names[('makfest:work', title.casefold())]
            acts = legacy_names[('makfest:credited-act', performer.casefold())]
            edition = 'makfest:edition:' + year
            matched = len(works) == 1 and len(acts) == 1 and edition in owners
            html_rows.append({'source': source_id, 'row': year, 'title': title, 'performer': performer, 'matched': matched})
            if not matched:
                continue
            record_fact(source_id, edition, 'winning_work', works[0], {})
            record_fact(source_id, works[0], 'performed_by', acts[0], {})
            source_kinds[edition].add('festival')
            source_kinds[works[0]].add('work')
            source_kinds[acts[0]].add('artist')
            html_seed_nodes.update(owners[edition])
    if 'zamp.mk/' in sources[source_id]['url']:
        domestic = 'Најкористени домашни дела' in source_text(raw)
        blocks = re.split(r'<div class="exad-flip-box">', raw)[1:]
        for position, block in enumerate(blocks):
            title = source_text(re.search(r'<h3[^>]*class="exad-flip-box-front-title"[^>]*>(.*?)</h3>', block, re.S)[1])
            title = re.sub(r'^\d+\.\s*', '', title)
            performer = source_text(re.search(r'<div[^>]*class="exad-flip-box-front-description"[^>]*>(.*?)</div>', block, re.S)[1])
            works = legacy_names[('zamp:work', title.casefold())]
            html_rows.append({'source': source_id, 'row': position + 1, 'title': title, 'performer': performer, 'matched': len(works) == 1})
            if len(works) != 1:
                continue
            work = works[0]
            source_kinds[work].add('work')
            if domestic:
                html_seed_nodes.update(owners[work])
            people = legacy_names[('zamp:credit', performer.casefold())]
            if len(people) == 1:
                record_fact(source_id, work, 'performed_by', people[0], {})
                source_kinds[people[0]].add('artist')
            credits = re.search(r'<div[^>]*class="exad-flip-box-back-description"[^>]*>(.*?)</div>', block, re.S)[1]
            for paragraph in re.findall(r'<p\b[^>]*>(.*?)</p>', credits, re.S):
                credit = source_text(paragraph)
                heading, name = credit.split(' - ', 1)
                people = legacy_names[('zamp:credit', name.casefold())]
                if len(people) != 1:
                    continue
                source_kinds[people[0]].add('artist')
                roles = {'Музика': ['composed_by'], 'Текст': ['lyrics_by'], 'Аранжман': ['arranged_by'], 'Музика/Текст': ['composed_by', 'lyrics_by']}[heading]
                for role in roles:
                    record_fact(source_id, work, role, people[0], {})
report['html_evidence'] = {'rows': html_rows, 'matched_rows': sum(row['matched'] for row in html_rows), 'note': 'Matches exact work and full credited-name fields inside winner cards or domestic-work credit boxes; combined music/text credits support both named roles. Ambiguous names are not merged.'}

# 3. Compare each stored assertion with the facts in its own frozen source.
assertion_counts = Counter()
by_relation = defaultdict(Counter)
verified_edges = set()
fully_verified_edges = set()
source_issues = []
context_fields = ['qualifiers', 'rank', 'references', 'attributes', 'attribute-credits', 'attribute-values', 'attribute-ids', 'begin', 'end', 'ended', 'direction', 'source-credit', 'target-credit', 'type-id', 'target-type', 'track', 'medium']


def check_assertion(edge, assertion):
    source_id = assertion.get('source_id')
    if source_id not in payloads and source_id not in html_sources:
        return 'uncheckable_html_or_missing_source'
    matches = []
    for subject in node_identifiers[edge['from']]:
        for target in node_identifiers[edge['to']]:
            matches.extend(expected.get((source_id, subject, edge['relation'], target), []))
    if not matches:
        return 'not_verified_from_response'
    for context in matches:
        same = True
        for field in context_fields:
            source_value = context.get(field)
            stored_value = assertion.get(field)
            if source_value in [None, '', [], {}] and stored_value in [None, '', [], {}]:
                continue
            if stored_value != source_value:
                same = False
        if same:
            return 'verified'
    return 'context_mismatch'


for edge in edges:
    for number, assertion in enumerate(edge.get('assertions', [])):
        source_id = assertion.get('source_id')
        status = check_assertion(edge, assertion)
        if status == 'verified':
            verified_edges.add(edge['id'])
        if status == 'verified':
            fully_verified_edges.add(edge['id'])
        else:
            source_issues.append({'edge': edge['id'], 'assertion_index': number, 'source': source_id, 'status': status})
        assertion_counts[status] += 1
        by_relation[edge['relation']][status] += 1
report['source_agreement'] = {
    'assertions_examined': sum(assertion_counts.values()), 'assertion_status': dict(assertion_counts),
    'edges_with_verified_triple': len(verified_edges),
    'edges_with_verified_triple_and_context': len(fully_verified_edges),
    'edges_without_verified_triple': [edge['id'] for edge in edges if edge['id'] not in verified_edges],
    'by_relation': {key: dict(value) for key, value in by_relation.items()},
    'non_full_pass_assertions': source_issues,
    'historical_assertions_excluded': sum(len(edge.get('historical_assertions', [])) for edge in edges),
    'note': 'Source agreement is an import-fidelity check, not independent factual accuracy. HTML credits must match fields within the same source row. Absent/empty context is equivalent, but fabricated nonempty context fails. Historical assertions are excluded from active evidence. Not verified does not mean contradicted.',
}
excluded_checks = []
for record in graph.get('excluded_assertions', []):
    edge = record['edge']
    subject = nodes[edge['from']]['original_id']
    target = record['target_record']['original_id']
    source_matches = any((a['source_id'], subject, edge['relation'], target) in expected for a in edge['assertions'])
    excluded_checks.append({'edge': edge['id'], 'from': subject, 'relation': edge['relation'], 'to': target, 'source_triple_present': source_matches, 'incompatible_type_sources': sorted(list_article_sources[target]), 'reason': record['reason']})
report['excluded_source_assertions'] = excluded_checks

# Small in-memory defects check the checker; they are never added to the dataset.
probe = next(edge for edge in edges if edge['relation'] == 'credited_to' and any(check_assertion(edge, assertion) == 'verified' for assertion in edge['assertions']))
probe_assertion = next(assertion for assertion in probe['assertions'] if check_assertion(probe, assertion) == 'verified')
wrong_role = dict(probe)
wrong_role['relation'] = 'vocal_performance_by'
invented_context = dict(probe_assertion)
invented_context['attributes'] = ['invented vocal credit']
reversed_edge = dict(probe)
reversed_edge['from'], reversed_edge['to'] = probe['to'], probe['from']
report['checker_self_tests'] = {
    'real_artist_credit_passes': check_assertion(probe, probe_assertion) == 'verified',
    'general_credit_cannot_become_vocal': check_assertion(wrong_role, probe_assertion) == 'not_verified_from_response',
    'fabricated_attributes_fail': check_assertion(probe, invented_context) == 'context_mismatch',
    'reversed_edge_fails': check_assertion(reversed_edge, probe_assertion) == 'not_verified_from_response',
}
assert all(report['checker_self_tests'].values())
html_probe = next(edge for edge in edges if edge['relation'] == 'winning_work')
wrong_winner = dict(html_probe)
wrong_winner['to'] = next(edge['to'] for edge in edges if edge['relation'] == 'winning_work' and edge['to'] != html_probe['to'])
report['checker_self_tests']['different_winner_row_fails'] = check_assertion(wrong_winner, html_probe['assertions'][0]) == 'not_verified_from_response'
assert report['checker_self_tests']['different_winner_row_fails']

# Report source-relative omissions only for represented subjects and endpoints.
# Other source records and unmapped relation types are outside this denominator.
stored = {(edge['from'], edge['relation'], edge['to']) for edge in edges}
eligible_expected = set()
expected_sources = defaultdict(set)
for (source_id, subject, relation, target) in expected:
    if relation not in graph['relations'] or len(owners[subject]) != 1 or len(owners[target]) != 1:
        continue
    subject_id = next(iter(owners[subject]))
    target_id = next(iter(owners[target]))
    eligible_expected.add((subject_id, relation, target_id))
    expected_sources[(subject_id, relation, target_id)].add(source_id)
omitted = sorted(eligible_expected - stored)
report['source_relative_coverage'] = {
    'comparable_unique_triples': len(eligible_expected),
    'represented': len(eligible_expected & stored),
    'omitted': [list(triple) for triple in omitted],
    'omitted_evidence': [{'triple': list(triple), 'source_ids': sorted(expected_sources[triple])} for triple in omitted],
    'note': 'Coverage of checked mappings between represented source identities only; not completeness of Macedonian media or of entire APIs.',
}

# 4. Domain/range rules are written independently of graph.relations.from_types.
families = defaultdict(set)
for original, kinds in source_kinds.items():
    for node_id in owners.get(original, set()):
        families[node_id].update(kinds)
for row in film_rows:
    for node_id in owners.get('wd:' + row['film']['value'].split('/')[-1], set()):
        families[node_id].add('film')
domain_rules = {
    'music_by': ({'film'}, {'artist'}), 'directed_by': ({'film'}, {'artist'}),
    'cast_member': ({'film'}, {'artist'}),
    'credited_to': ({'recording'}, {'artist'}),
    'release_credited_to': ({'release'}, {'artist'}),
    'released': ({'artist'}, {'release-group'}),
    'has_edition': ({'release-group'}, {'release'}),
    'contains_recording': ({'release'}, {'recording'}),
    'recording_of': ({'recording'}, {'work'}),
    'winning_work': ({'festival'}, {'work'}),
}
for relation in role_relations.values():
    domain_rules[relation] = ({'work', 'recording'}, {'artist'})
type_counts = Counter()
type_issues = []
for edge in edges:
    rule = domain_rules.get(edge['relation'])
    if edge['relation'].startswith('mb:'):
        rule = ({'work', 'recording'}, {edge['relation'].split(':')[1]})
    if not rule:
        type_counts['no_rule'] += 1
        continue
    status = 'passed'
    for node_id, allowed in [(edge['from'], rule[0]), (edge['to'], rule[1])]:
        if not families[node_id]:
            status = 'unknown_source_type' if status != 'violation' else status
        elif not families[node_id] & allowed:
            status = 'violation'
    type_counts[status] += 1
    if status != 'passed':
        type_issues.append({'edge': edge['id'], 'status': status, 'from_families': sorted(families[edge['from']]), 'to_families': sorted(families[edge['to']])})
report['type_consistency'] = {'edges_examined': len(edges), 'status': dict(type_counts), 'non_pass_edges': type_issues, 'rule_relations': sorted(set(edge['relation'] for edge in edges)), 'note': 'Families come from typed source records and film eligibility records. Unknown source typing is not declared inconsistent. No universal single-director, single-composer or single-artist constraint is imposed.'}

# 5. Eligibility evidence and explicitly bounded expansion through verified edges.
seed_nodes = html_seed_nodes | mk_release_seeds
seed_checks = Counter()
for mbid, row in eligible_artists.items():
    source_id = 'source:expanded:' + row['source_key'][:20]
    payload = payloads.get(source_id, {})
    records = payload.get('artists', [])
    supported = any(artist.get('id') == mbid and artist.get('country') == 'MK' for artist in records)
    seed_checks['artist_verified' if supported else 'artist_unverified'] += 1
    if supported:
        seed_nodes.update(owners.get('mb:artist:' + mbid, set()))
for row in film_rows:
    source_id = 'source:expanded:' + row['_source_key'][:20]
    bindings = payloads.get(source_id, {}).get('results', {}).get('bindings', [])
    query = parse_qs(urlparse(sources[source_id]['url']).query).get('query', [''])[0]
    # 'connection' was assigned from the query, not returned as a SPARQL binding.
    connection = row['connection']['value']
    query_matches = False
    if connection == 'production_country':
        query_matches = '?film wdt:P495 wd:Q221' in query
    if connection == 'original_language':
        query_matches = '?film wdt:P364 wd:Q9296' in query
    if connection == 'credit_citizenship':
        query_matches = '?anchor wdt:P27 wd:Q221' in query and '?film ?role ?anchor' in query
    supported = query_matches and any(all(binding.get(field) == row[field] for field in ['film', 'anchor']) for binding in bindings)
    seed_checks['film_evidence_verified' if supported else 'film_evidence_unverified'] += 1
    if supported:
        seed_nodes.update(owners.get('wd:' + row['film']['value'].split('/')[-1], set()))
admitted = set(seed_nodes)
agent_relations = set(role_relations.values()) | set(wd_relations.values()) | {'credited_to', 'release_credited_to'}
for edge in edges:
    if edge['id'] not in verified_edges:
        continue
    if edge['relation'] == 'released' and edge['from'] in seed_nodes:
        admitted.add(edge['to'])
    if edge['relation'] in agent_relations and edge['to'] in seed_nodes:
        admitted.add(edge['from'])
media_kinds = {'film', 'release-group', 'release', 'recording', 'work', 'festival'}
media_neighbors = defaultdict(list)
for edge in edges:
    relation = edge['relation']
    if edge['id'] in verified_edges and (relation in ['winning_work', 'has_edition', 'contains_recording', 'recording_of'] or relation.startswith('mb:work:')):
        if families[edge['from']] & media_kinds and families[edge['to']] & media_kinds:
            media_neighbors[edge['from']].append((edge['to'], edge['id']))
            media_neighbors[edge['to']].append((edge['from'], edge['id']))
queue = sorted(admitted)
connection_paths = {}
while queue:
    current = queue.pop()
    for target, fact in media_neighbors[current]:
        if target not in admitted:
            admitted.add(target)
            connection_paths[target] = {'via': current, 'edge': fact}
            queue.append(target)
for edge in edges:
    if edge['from'] in admitted and edge['id'] in verified_edges and (edge['relation'] in agent_relations or edge['relation'].startswith('mb:artist:')):
        admitted.add(edge['to'])
        connection_paths.setdefault(edge['to'], {'via': edge['from'], 'edge': edge['id']})
    if edge['to'] in admitted and edge['id'] in verified_edges and edge['relation'] == 'released':
        admitted.add(edge['from'])
        connection_paths.setdefault(edge['from'], {'via': edge['to'], 'edge': edge['id']})
scope_unresolved = sorted(set(nodes) - admitted)
report['domain_scope'] = {'seed_checks': dict(seed_checks), 'documentary_seed_checks': scope_documents, 'verified_seed_nodes': len(seed_nodes), 'bounded_source_supported_connection': len(admitted), 'unresolved_nodes': scope_unresolved, 'connection_paths': connection_paths, 'note': 'Source-verified media links connect eligible credits, editions, recordings, works and work parts. Explicit artist relationships also admit named dedicatees, publishers and other related agents as terminal nodes; their unrelated catalogues are not traversed. Official artist and festival documents add two individually specified eligibility anchors. This establishes a documented connection, not nationality.'}

# Descriptive statistics are warnings/context, not automatic deletion rules.
neighbors = defaultdict(set)
degree = Counter()
for edge in edges:
    neighbors[edge['from']].add(edge['to'])
    neighbors[edge['to']].add(edge['from'])
    degree[edge['from']] += 1
    degree[edge['to']] += 1
remaining = set(nodes)
component_sizes = []
while remaining:
    queue = [remaining.pop()]
    size = 0
    while queue:
        node_id = queue.pop()
        size += 1
        for other in neighbors[node_id]:
            if other in remaining:
                remaining.remove(other)
                queue.append(other)
    component_sizes.append(size)
ambiguous_names = {name: sorted(ids) for name, ids in node_names.items() if len(ids) > 1}
report['profile'] = {
    'primary_types': dict(Counter(node['type'] for node in nodes.values())),
    'relations': dict(Counter(edge['relation'] for edge in edges)),
    'unspecified_type_nodes': [key for key, node in nodes.items() if node['type'] == 'unspecified_agent'],
    'weak_components': len(component_sizes), 'largest_components': sorted(component_sizes, reverse=True)[:10],
    'isolated_nodes': sum(size == 1 for size in component_sizes),
    'highest_degree_nodes': degree.most_common(10),
    'documented_mk_label_or_alias_nodes': len(raw_mk_names),
    'cyrillic_primary_labels': sum(any('\u0400' <= character <= '\u04ff' for character in node['label']) for node in nodes.values()),
    'ambiguous_label_or_alias_count': len(ambiguous_names), 'ambiguous_names': ambiguous_names,
    'note': 'Cyrillic is not proof of Macedonian language. Latin-script foreign names are not errors; homonyms are not evidence for merging nodes. Multiple archive responses from one provider are not independent corroborating sources.',
}

# 6. Independent reference evaluation uses whole paths, not the generator helper.
adjacency = defaultdict(list)
unqualified = defaultdict(list)
by_id = {edge['id']: edge for edge in edges}
for edge in edges:
    for start, target, direction in [(edge['from'], edge['to'], 'out'), (edge['to'], edge['from'], 'in')]:
        key = (start, edge['relation'], direction)
        adjacency[key].append((target, edge['id']))
        if any(not assertion.get('qualifiers') and assertion.get('rank') != 'deprecated' for assertion in edge['assertions']):
            unqualified[key].append((target, edge['id']))


def reference_paths(formal, connections):
    branches = []
    for start in formal['starts']:
        paths = [(start, ())]
        for relation, direction in formal['steps']:
            next_paths = []
            for entity, proof in paths:
                for target, fact in connections[(entity, relation, direction)]:
                    next_paths.append((target, proof + (fact,)))
            paths = next_paths
        branches.append(set(paths))
    answers = branches[0]
    if formal['operator'] == 'intersection':
        answers = set()
        for left, left_proof in branches[0]:
            for right, right_proof in branches[1]:
                if left == right:
                    answers.add((left, left_proof + right_proof))
    if formal.get('exclude_start'):
        filtered = set()
        for entity, proof in answers:
            if entity not in formal['starts']:
                filtered.add((entity, proof))
        answers = filtered
    return answers


questions = json.loads(Path('data/media-questions-expanded.json').read_text(encoding='utf-8'))
seen_questions = {question['id'] for question in questions}
for question in json.loads(Path('data/search-check-questions.json').read_text(encoding='utf-8')):
    if question['id'] not in seen_questions:
        questions.append(question)
        seen_questions.add(question['id'])
question_counts = Counter()
question_issues = []
answerable_templates = set()
missing_templates = set()
for question in questions:
    reference = question['reference']
    wording = question['question']
    if wording.startswith(('Според графот, ', 'Само според овој граф, ')) or 'или кажи дека нема доволно докази' in wording:
        question_counts['answerability_wording_markers'] += 1
    # For one-step questions, compare wording with the quoted name removed.
    if len(reference['query']['steps']) == 1 and len(reference['starts']) == 1:
        template = wording[:wording.index('„')] + '<name>' + wording[wording.rindex('“') + 1:]
        if reference['answers']:
            answerable_templates.add(template)
        else:
            missing_templates.add(template)
    expected_paths = set()
    for answer in reference['answers']:
        for proof in answer['fact_paths']:
            expected_paths.add((answer['id'], tuple(proof)))
    actual_paths = reference_paths(reference['query'], adjacency)
    clean_paths = reference_paths(reference['query'], unqualified)
    errors = []
    if actual_paths != expected_paths:
        errors.append('answer_or_proof_mismatch')
    if clean_paths != actual_paths:
        errors.append('qualifier_sensitive')
    if reference['graph_sha256'] != input_hashes[str(graph_path)]:
        errors.append('stale_graph_hash')
    proof_edges = {fact for _, proof in expected_paths for fact in proof}
    unverified = sorted(proof_edges - verified_edges)
    incomplete_context = sorted(proof_edges - fully_verified_edges)
    question_nodes = set(reference['starts'])
    for fact in proof_edges:
        question_nodes.update([by_id[fact]['from'], by_id[fact]['to']])
    scope_unverified = sorted(question_nodes - admitted)
    if unverified:
        question_counts['with_unverified_source_proof'] += 1
    if incomplete_context:
        question_counts['without_full_context_verification'] += 1
    if scope_unverified:
        question_counts['with_unresolved_scope_nodes'] += 1
    if errors or unverified or incomplete_context or scope_unverified:
        question_issues.append({'question': question['id'], 'split': reference['split'], 'errors': errors, 'unverified_proof_edges': unverified, 'context_unverified_proof_edges': incomplete_context, 'scope_unresolved_nodes': scope_unverified})
    question_counts['examined'] += 1
    question_counts['reference_mismatch'] += bool(errors)
    question_counts['missing_evidence_questions'] += reference['answers'] == []
report['questions'] = {'counts': dict(question_counts), 'issues': question_issues,
                       'wording': {'answerability_markers': question_counts['answerability_wording_markers'],
                                   'missing_templates': len(missing_templates),
                                   'missing_templates_without_answerable_match': sorted(missing_templates - answerable_templates)},
                       'note': 'Checks graph-relative references and answerability wording markers. Linguistic fluency and exhaustive absence in upstream databases require separate evaluation.'}
example = defaultdict(list)
example[('s', 'r', 'out')] = [('middle', 'f1')]
example[('middle', 'r', 'out')] = [('answer', 'f2')]
example[('other', 'r', 'out')] = [('middle', 'f3')]
report['checker_self_tests']['two_hop_reference'] = reference_paths({'starts': ['s'], 'steps': [['r', 'out'], ['r', 'out']], 'operator': 'chain'}, example) == {('answer', ('f1', 'f2'))}
report['checker_self_tests']['intersection_reference'] = reference_paths({'starts': ['s', 'other'], 'steps': [['r', 'out']], 'operator': 'intersection'}, example) == {('middle', ('f1', 'f3'))}
report['checker_self_tests']['missing_reference'] = reference_paths({'starts': ['absent'], 'steps': [['r', 'out']], 'operator': 'chain'}, example) == set()
assert all(report['checker_self_tests'].values())

# Verify subset membership without changing either development or held-out data.
manifest = json.loads(Path('data/evaluation-splits.json').read_text(encoding='utf-8'))
stage_ids = []
stage_starts = []
for stage in manifest['stages'].values():
    subset = json.loads(Path(stage['questions_path']).read_text(encoding='utf-8'))
    subset = [question for question in subset if question['reference']['split'] == stage['runner_split']]
    ids = [question['id'] for question in subset]
    starts = set()
    for question in subset:
        for start in question['reference']['starts']:
            original = nodes[start]['original_id']
            wikidata = nodes[start].get('external_ids', {}).get('wikidata', [])
            starts.add('wd:' + wikidata[0] if len(wikidata) == 1 else original)
    stage_ids.append(set(ids))
    stage_starts.append(starts)
    if ids != stage['question_ids'] or len(ids) != len(set(ids)) or len(ids) != stage['count']:
        issues.append({'check': 'split_membership', 'path': stage['questions_path']})
report['splits'] = {'question_overlap': [len(stage_ids[i] & stage_ids[j]) for i in range(3) for j in range(i)], 'starting_identity_overlap': [len(stage_starts[i] & stage_starts[j]) for i in range(3) for j in range(i)], 'counts': [len(ids) for ids in stage_ids]}

# 7. Rebuild in a temporary folder. No generated input in this project is overwritten.
with tempfile.TemporaryDirectory(prefix='kg-quality-') as temporary:
    folder = Path(temporary)
    (folder / 'data').mkdir()
    shutil.copyfile(archive_path, folder / archive_path)
    for script in ['build-graph.py', 'build-questions.py', 'prepare-evaluation.py']:
        shutil.copyfile(script, folder / script)
        subprocess.run([sys.executable, script], cwd=folder, check=True, capture_output=True)
    comparisons = {}
    for path in input_paths:
        if path == archive_path:
            continue
        comparisons[str(path)] = hashlib.sha256((folder / path).read_bytes()).hexdigest() == input_hashes[str(path)]
report['reconstruction'] = {'byte_identical': comparisons}
for path in input_paths:
    assert hashlib.sha256(path.read_bytes()).hexdigest() == input_hashes[str(path)], 'Audit changed an input: ' + str(path)
report['inputs_unchanged'] = True
report['decision'] = {
    'larger_benchmark': 'not_run; no model calls are made by this audit',
    'follow_up': {
        'edges_without_source_triple_verification': len(edges) - len(verified_edges),
        'unverified_context_assertions': sum(count for status, count in assertion_counts.items() if status != 'verified'),
        'source_relative_omitted_triples': len(omitted),
        'unresolved_domain_nodes': len(scope_unresolved),
        'unspecified_primary_type_nodes': len(report['profile']['unspecified_type_nodes']),
    },
    'note': 'Unresolved or uncheckable is not a confirmed false fact. No arbitrary aggregate quality score is assigned.',
}
report['conclusion'] = 'Read the measured structural, source, type, scope and question checks separately. Unknown source types remain unresolved. Source agreement does not independently certify every real-world fact. This audit does not modify inputs or call a model.'
output = Path('results/graph-quality')
output.mkdir(parents=True, exist_ok=True)
(output / 'audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('Structure:', report['structure'])
print('Source assertions:', dict(assertion_counts))
print('Edges with source-supported triples:', len(verified_edges), '/', len(edges))
print('Independent type rules:', dict(type_counts))
print('Source-relative omitted triples:', len(omitted))
print('Questions:', dict(question_counts))
print('Reconstruction:', comparisons)
print('Report:', output / 'audit.json')
