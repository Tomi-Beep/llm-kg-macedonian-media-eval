import hashlib
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

graph_path = Path('data/media-knowledge-graph-expanded.json')
archive_path = Path('data/benchmark-evidence.zip')
if len(sys.argv) > 1:
    archive_path = Path(sys.argv[1])
graph = json.loads(graph_path.read_text(encoding='utf-8'))
nodes = graph['nodes']
questions = json.loads(Path('data/media-questions-expanded.json').read_text(encoding='utf-8'))
questions += json.loads(Path('data/search-check-questions.json').read_text(encoding='utf-8'))
unique_questions = {}
for question in questions:
    unique_questions[question['id']] = question
questions = list(unique_questions.values())
proof_ids = set()
for question in questions:
    for answer in question['reference']['answers']:
        for path in answer['fact_paths']:
            proof_ids.update(path)
edges = {edge['id']: edge for edge in graph['edges'] if edge['id'] in proof_ids}
by_subject = defaultdict(list)
for edge in edges.values():
    by_subject[edge['from']].append(edge)


def name_key(value):
    return ' '.join(value.casefold().split())


names = defaultdict(set)
node_names = defaultdict(set)
for node_id, node in nodes.items():
    for name in [node['label']] + node['aliases']:
        names[name_key(name)].add(node_id)
        node_names[node_id].add(name_key(name))
entities = {}
with zipfile.ZipFile('data/media-source-snapshots.zip') as archive:
    source_index = json.loads(archive.read('index.json'))
    for key, record in source_index['requests'].items():
        if 'wikidata.org' in record['url']:
            entities.update(json.loads(archive.read('responses/' + key + '.json')).get('entities', {}))
film_years = defaultdict(set)
for node_id, node in nodes.items():
    entity = entities.get(node['original_id'][3:], {}) if node['original_id'].startswith('wd:') else {}
    for label in entity.get('labels', {}).values():
        node_names[node_id].add(name_key(label['value']))
    for statement in entity.get('claims', {}).get('P1476', []):
        value = statement.get('mainsnak', {}).get('datavalue', {}).get('value', {})
        if isinstance(value, dict) and value.get('text'):
            node_names[node_id].add(name_key(value['text']))
    for statement in entity.get('claims', {}).get('P577', []):
        value = statement.get('mainsnak', {}).get('datavalue', {}).get('value', {})
        if isinstance(value, dict) and value.get('time'):
            film_years[node_id].add(value['time'].lstrip('+')[:4])

with zipfile.ZipFile(archive_path) as archive:
    index = json.loads(archive.read('index.json'))
    records = index['records']
    payloads = {}
    for key, record in records.items():
        raw = archive.read(record['member'])
        expected = record.get('snapshot_sha256', record['sha256'])
        assert hashlib.sha256(raw).hexdigest() == expected, record['url']
        payloads[key] = json.loads(raw)
supports = defaultdict(list)
upstream_matches = defaultdict(list)
candidate_issues = []


def add_support(edge_id, source_key, field, identity):
    edge = edges[edge_id]
    source = records[source_key]
    host = urlparse(source['url']).netloc.removeprefix('www.')
    if host == 'datasets.imdbws.com':
        host = 'imdb.com'
    original_hosts = set()
    for assertion in edge['assertions']:
        original = graph['sources'][assertion['source_id']]['url']
        original_hosts.add(urlparse(original).netloc.removeprefix('www.'))
        for reference in assertion.get('references', []):
            for snaks in reference.get('snaks', {}).values():
                for snak in snaks:
                    value = snak.get('datavalue', {}).get('value')
                    if isinstance(value, str) and value.startswith(('http://', 'https://')):
                        original_hosts.add(urlparse(value).netloc.removeprefix('www.'))
                        if 'imdb.com/' in value:
                            original_hosts.add('imdb.com')
                    if isinstance(value, dict) and value.get('id') == 'Q37312':
                        original_hosts.add('imdb.com')
    evidence = {'source': source_key, 'url': source['url'], 'field': field, 'identity': identity}
    if host in original_hosts:
        if evidence not in upstream_matches[edge_id]:
            upstream_matches[edge_id].append(evidence)
    elif evidence not in supports[edge_id]:
        supports[edge_id].append(evidence)


# A matching name elsewhere on a film page is insufficient; the credit role must match.
for page in index['pages']:
    if not page['purpose'].startswith('external_film_'):
        continue
    key = hashlib.sha256(page['url'].encode()).hexdigest()
    if key not in payloads:
        continue
    payload = payloads[key]
    candidates = payload.get('movies', [payload])
    node_id = page['subject']
    for film in candidates:
        title_matches = any(name_key(title) in node_names[node_id] for title in film['titles'])
        year_matches = bool(set(film['years']) & film_years[node_id])
        if not title_matches or not year_matches:
            candidate_issues.append({'source': key, 'node': node_id, 'reason': 'Film title/year identity not established.'})
            continue
        for credit in film['credits']:
            owners = names[name_key(credit['name'])]
            if len(owners) != 1:
                continue
            target = next(iter(owners))
            for edge in by_subject[node_id]:
                if edge['relation'] == credit['role'] and edge['to'] == target:
                    add_support(edge['id'], key, credit, 'Matching film title/year and unique documented credit-name alias.')

# MusicBrainz responses discover product identifiers; they never count as new evidence.
release_owners = defaultdict(set)
release_payloads = {}
recording_isrcs = defaultdict(set)
for node_id, node in nodes.items():
    for observation in node.get('source_records', []):
        for code in observation['fields'].get('isrcs', []):
            recording_isrcs[code].add(node_id)
original_owners = {}
for node_id, node in nodes.items():
    original_owners[node['original_id']] = node_id
    for artist_id in node.get('external_ids', {}).get('musicbrainz_artists', []):
        original_owners['mb:artist:' + artist_id] = node_id
for key, record in records.items():
    if record['purpose'] != 'identifier_discovery_only':
        continue
    payload = payloads[key]
    original = 'mb:release:' + payload.get('id', '')
    if original not in original_owners:
        continue
    node_id = original_owners[original]
    release_payloads[node_id] = payload
    barcode = payload.get('barcode')
    if barcode and barcode.isdigit():
        release_owners[barcode.lstrip('0')].add(node_id)

deezer_tracks = []
for key, record in records.items():
    if record['purpose'] == 'external_recording' and 'isrc' in payloads[key]:
        deezer_tracks.append((key, payloads[key]))
for key, track in deezer_tracks:
    for node_id in sorted(recording_isrcs[track['isrc']]):
        title = track.get('title_short', track.get('title', ''))
        if name_key(title) not in node_names[node_id]:
            candidate_issues.append({'source': key, 'node': node_id, 'reason': 'Matching ISRC but title identity not established.'})
            continue
        artist_names = []
        if track.get('artist', {}).get('name'):
            artist_names.append(track['artist']['name'])
        for contributor in track.get('contributors', []):
            if contributor.get('role') in ['Main', 'Featured']:
                artist_names.append(contributor['name'])
        for artist in artist_names:
            owners = names[name_key(artist)]
            if len(owners) != 1:
                continue
            for edge in by_subject[node_id]:
                if edge['relation'] == 'credited_to' and edge['to'] in owners:
                    add_support(edge['id'], key, {'isrc': track['isrc'], 'title': title, 'artist': artist}, 'Exact ISRC, matching title and unique artist alias; generic credit only.')

for key, source in records.items():
    if source['purpose'] != 'external_album':
        continue
    album = payloads[key]
    if not album.get('upc'):
        continue
    possible_releases = release_owners[album['upc'].lstrip('0')]
    if len(possible_releases) != 1:
        candidate_issues.append({'source': key, 'reason': 'UPC has no unique matching edition in the collected cohort.'})
        continue
    node_id = next(iter(possible_releases))
    release = release_payloads[node_id]
    if name_key(album.get('title', '')) != name_key(release['title']):
        candidate_issues.append({'source': key, 'node': node_id, 'reason': 'UPC matched but album title did not match.'})
        continue
    group_original = 'mb:release-group:' + release.get('release-group', {}).get('id', '')
    group_id = original_owners.get(group_original)
    artist_names = [album.get('artist', {}).get('name', '')]
    for contributor in album.get('contributors', []):
        if contributor.get('role') in ['Main', 'Featured']:
            artist_names.append(contributor['name'])
    album_artists = set()
    for artist in artist_names:
        if len(names[name_key(artist)]) == 1:
            album_artists.update(names[name_key(artist)])
    for edge in by_subject[node_id]:
        if edge['relation'] == 'release_credited_to' and edge['to'] in album_artists:
            add_support(edge['id'], key, {'upc': album['upc'], 'artist': nodes[edge['to']]['label']}, 'Unique UPC and matching album title and artist alias.')
    group_matches = group_id and name_key(album['title']) in node_names[group_id]
    if group_matches:
        for edge in by_subject[group_id]:
            if edge['relation'] == 'has_edition' and edge['to'] == node_id:
                add_support(edge['id'], key, {'upc': album['upc'], 'title': album['title']}, 'Unique UPC and matching edition/group title.')
        for artist_id in album_artists:
            for edge in by_subject[artist_id]:
                if edge['relation'] == 'released' and edge['to'] == group_id:
                    add_support(edge['id'], key, {'upc': album['upc'], 'title': album['title'], 'artist': nodes[artist_id]['label']}, 'Unique product identity and explicit album artist.')
    tracks = list(album.get('tracks', {}).get('data', []))
    for track_key, record in records.items():
        if record['purpose'] == 'external_album_tracks' and '/album/' + str(album['id']) + '/tracks' in record['url']:
            tracks.extend(payloads[track_key].get('data', []))
    if album.get('nb_tracks') != len(tracks):
        candidate_issues.append({'source': key, 'node': node_id, 'reason': 'External track listing is incomplete.'})
        continue
    local_tracks = []
    for medium in release.get('media', []):
        for track in medium.get('tracks', []):
            local_tracks.append(track)
    if len(local_tracks) != len(tracks):
        candidate_issues.append({'source': key, 'node': node_id, 'reason': 'Track count differs for the matched product.'})
        continue
    for local, external in zip(local_tracks, tracks):
        recording = local.get('recording', {})
        recording_id = original_owners.get('mb:recording:' + recording.get('id', ''))
        if not recording_id:
            continue
        title = external.get('title_short', external.get('title', ''))
        duration = local.get('length', recording.get('length'))
        same_duration = duration is not None and abs(duration / 1000 - external.get('duration', -100)) <= 2
        if name_key(title) not in node_names[recording_id] or not same_duration:
            continue
        for edge in by_subject[node_id]:
            if edge['relation'] == 'contains_recording' and edge['to'] == recording_id:
                add_support(edge['id'], key, {'upc': album['upc'], 'track_title': title, 'position': local['position'], 'duration_seconds': external['duration']}, 'Unique UPC, full track count, matching track order/title and duration within two seconds.')
        artist = external.get('artist', {}).get('name', '')
        if len(names[name_key(artist)]) == 1:
            for edge in by_subject[recording_id]:
                if edge['relation'] == 'credited_to' and edge['to'] in names[name_key(artist)]:
                    add_support(edge['id'], key, {'upc': album['upc'], 'track_title': title, 'artist': artist}, 'Matched product/track identity and explicit generic artist credit.')

# Publisher production credits apply only to tracks matched within the named catalogue item.
for key, source in records.items():
    if source['purpose'] != 'external_label_avie':
        continue
    fields = payloads[key]
    catalogue = fields.get('Cat No:')
    artist_roles = []
    album_artist_ids = set()
    for row in fields.get('artist_rows', []):
        parts = row.rsplit(',', 1)
        owners = names[name_key(parts[0].strip())]
        if len(owners) != 1:
            continue
        artist_id = next(iter(owners))
        album_artist_ids.add(artist_id)
        if len(parts) == 2 and parts[1].strip() in ['piano', 'conductor']:
            role = 'instrument_performance_by' if parts[1].strip() == 'piano' else 'conducted_by'
            artist_roles.append((role, artist_id, row))
    production_roles = []
    for row in fields.get('production_rows', []):
        for credit in row.split('|'):
            heading, name = credit.split(':', 1)
            role = {'Producer': 'produced_by', 'Engineer': 'mb:artist:5dcc52af-7064-4051-8d62-7d80f4c3c907:backward', 'Editor': 'edited_by', 'Post-Production & Mixing': 'mixed_by'}.get(heading.strip())
            owners = names[name_key(name.strip())]
            if role and len(owners) == 1:
                production_roles.append((role, next(iter(owners)), credit.strip()))
    for release_id, release in release_payloads.items():
        catalogues = [item.get('catalog-number') for item in release.get('label-info', [])]
        if catalogue not in catalogues:
            continue
        local_artists = set()
        for credit in release.get('artist-credit', []):
            original = 'mb:artist:' + credit.get('artist', {}).get('id', '')
            local_id = original_owners.get(original)
            if local_id:
                local_artists.add(local_id)
        if not local_artists & album_artist_ids:
            continue
        tracks = [track for medium in release.get('media', []) for track in medium.get('tracks', [])]
        if len(tracks) != len(fields.get('track_lines', [])):
            continue
        for position, (track, line) in enumerate(zip(tracks, fields['track_lines']), 1):
            match = re.match(r'^(\d+)\.\s*(.*?)\s*\(?(\d+):(\d{2})\)?$', line)
            if not match or int(match[1]) != position:
                continue
            duration = int(match[3]) * 60 + int(match[4])
            recording = track.get('recording', {})
            recording_id = original_owners.get('mb:recording:' + recording.get('id', ''))
            local_duration = track.get('length', recording.get('length'))
            if not recording_id or local_duration is None or abs(local_duration / 1000 - duration) > 2:
                continue
            local_title = re.sub(r'\W+', ' ', track['title'].rsplit(':', 1)[-1]).strip().casefold()
            source_title = re.sub(r'\W+', ' ', match[2]).strip().casefold()
            if local_title != source_title:
                continue
            for edge in by_subject[release_id]:
                if edge['relation'] == 'contains_recording' and edge['to'] == recording_id:
                    add_support(edge['id'], key, {'catalogue': catalogue, 'track': line}, 'Exact catalogue number, shared credited artist, full track count, track order, movement title and duration.')
            for edge in by_subject[recording_id]:
                if edge['relation'] == 'credited_to' and edge['to'] in album_artist_ids:
                    add_support(edge['id'], key, {'catalogue': catalogue, 'track': line, 'artist': nodes[edge['to']]['label']}, 'Matched catalogue item and track; explicit album-wide artist credit only.')
                for role, artist_id, credit in artist_roles + production_roles:
                    if edge['relation'] != role or edge['to'] != artist_id:
                        continue
                    if role == 'instrument_performance_by' and not any('piano' in a.get('attributes', []) for a in edge['assertions']):
                        continue
                    add_support(edge['id'], key, {'catalogue': catalogue, 'track': line, 'credit': credit}, 'Matched catalogue item and track; explicit album-wide role, without inferring unspecified instrument or vocal roles.')

for key, source in records.items():
    if source['purpose'] != 'external_album_bandcamp':
        continue
    fields = payloads[key]
    artist = fields.get('album_artist')
    title = fields.get('album_title')
    if not artist or not title or len(names[name_key(artist)]) != 1:
        continue
    artist_id = next(iter(names[name_key(artist)]))
    for edge in by_subject[artist_id]:
        if edge['relation'] == 'released' and name_key(title) in node_names[edge['to']]:
            add_support(edge['id'], key, {'album_title': title, 'album_artist': artist}, 'Publisher/artist album page with exact album title and unique documented artist alias.')

film_checks_path = Path('results/graph-quality/film-id-checks.json')
film_checks = json.loads(film_checks_path.read_text(encoding='utf-8'))
assert film_checks['graph_sha256'] == hashlib.sha256(graph_path.read_bytes()).hexdigest()
for dataset in film_checks['datasets']:
    filename = dataset['url'].split('/')[-1]
    key = 'imdb:' + filename
    records[key] = {**dataset, 'purpose': 'external_film_id_comparison'}
    for edge_id in film_checks['matches'].get(filename, []):
        if edge_id in edges:
            add_support(edge_id, key, {'comparison': 'Exact title/person identifiers and explicit credit category.', 'dataset_sha256': dataset['sha256']}, 'Unique documented provider identifiers; source rows are retained locally, not republished.')

fact_rows = []
relation_counts = defaultdict(Counter)
for edge_id, edge in edges.items():
    status = 'externally_supported' if supports[edge_id] else 'unconfirmed'
    relation_counts[edge['relation']][status] += 1
    fact_rows.append({
        'edge': edge_id,
        'from': edge['from'],
        'relation': edge['relation'],
        'to': edge['to'],
        'status': status,
        'evidence': supports[edge_id],
        'known_upstream_matches': upstream_matches[edge_id],
    })
question_rows = []
for question in questions:
    reference = question['reference']
    all_facts = set()
    verified_answers = 0
    for answer in reference['answers']:
        any_supported_path = False
        for path in answer['fact_paths']:
            all_facts.update(path)
            if all(supports[fact] for fact in path):
                any_supported_path = True
        if any_supported_path:
            verified_answers += 1
    status = 'unconfirmed'
    if not reference['answers']:
        status = 'graph_relative_absence_only'
    elif all(supports[fact] for fact in all_facts):
        status = 'all_reference_facts_supported'
    question_rows.append({
        'question': question['id'],
        'split': reference['split'],
        'category': reference['category'],
        'status': status,
        'accepted_answers': len(reference['answers']),
        'answers_with_external_proof': verified_answers,
        'all_answers_have_external_proof': bool(reference['answers']) and verified_answers == len(reference['answers']),
        'supported_facts': len([fact for fact in all_facts if supports[fact]]),
        'total_facts': len(all_facts),
    })
report = {
    'graph_sha256': hashlib.sha256(graph_path.read_bytes()).hexdigest(),
    'evidence_archive_sha256': hashlib.sha256(archive_path.read_bytes()).hexdigest(),
    'verification_code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    'film_comparison_sha256': hashlib.sha256(film_checks_path.read_bytes()).hexdigest(),
    'policy': 'Role-specific external evidence only. MusicBrainz discovery responses never count as independent support. Known original-source hosts/cited upstream hosts are reported separately. No match, missing credit, failed request or incomplete listing is not a contradiction. External publications may still share undocumented upstream sources.',
    'claim_scope': 'External checks corroborate the base relationship under the recorded identity rules, not every attached qualifier, timestamp or credit attribute. No claim of complete source independence or universal factual accuracy is made.',
    'human_review_required': False,
    'unconfirmed_policy': 'Final automatic status; excluded from claims of external factual confirmation. No review queue or guessed replacement facts.',
    'facts': fact_rows,
    'fact_status': dict(Counter(row['status'] for row in fact_rows)),
    'by_relation': {relation: dict(counts) for relation, counts in relation_counts.items()},
    'source_records_by_purpose': dict(Counter(record['purpose'] for record in records.values())),
    'page_response_status': dict(Counter(record['response_status'] for record in records.values() if 'response_status' in record)),
    'source_records': records,
    'facts_with_known_upstream_matches': len([edge_id for edge_id in edges if upstream_matches[edge_id]]),
    'questions': question_rows,
    'question_status': dict(Counter(row['status'] for row in question_rows)),
    'questions_with_all_answers_supported': sum(row['all_answers_have_external_proof'] for row in question_rows),
    'fully_supported_question_ids': [row['question'] for row in question_rows if row['status'] == 'all_reference_facts_supported'],
    'candidate_issues': candidate_issues,
    'unavailable_requests': index['failures'],
    'benchmark_run': False,
}
output = Path('results/graph-quality/benchmark-verification.json')
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('Facts:', report['fact_status'])
print('Questions:', report['question_status'])
print('Saved:', output)
