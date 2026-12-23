import hashlib
import json
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

archive_path = Path('data/media-source-snapshots.zip')
with zipfile.ZipFile(archive_path) as archive:
    index = json.loads(archive.read('index.json'))
    graph = json.loads(archive.read('pilot.json'))
    registry = json.loads(archive.read('identity-map.json'))
    eligible = json.loads(archive.read('eligible-artists.json'))
    film_rows = json.loads(archive.read('eligible-films.json'))['rows']
    links = json.loads(archive.read('musicbrainz-wikidata-mappings.json'))
    legacy_payloads = {}
    for sid in index['legacy_sources']:
        if sid.startswith('source:expanded:'):
            continue
        raw = archive.read('legacy/' + sid.replace(':', '-') + '.body')
        if raw.lstrip().startswith(b'{'):
            legacy_payloads[sid] = json.loads(raw)
    payloads = {}
    for key, record in index['requests'].items():
        raw = archive.read('responses/' + key + '.json')
        assert hashlib.sha256(raw).hexdigest() == record['sha256'], key
        payloads[key] = json.loads(raw)

for name, document in index.get('scope_documents', {}).items():
    source_id = 'source:scope:' + name
    graph['sources'][source_id] = {**document, 'snapshot': archive_path.as_posix(), 'provider': 'Official artist or festival website'}
    for record in graph['nodes'].values():
        if record['original_id'] == document['subject']:
            record.setdefault('documented_connections', []).append({'connection': document['criterion'], 'source_id': source_id})

pilot_ids = set(graph['nodes'])
for record in graph['nodes'].values():
    record['entity_kind'] = 'agent' if record['type'] == 'contributor' else record['type']
next_id = max(int(value[1:]) for value in registry.values()) + 1
original_ids = {n['original_id']: key for key, n in graph['nodes'].items()}
edge_index = {(e['from'], e['relation'], e['to']): e for e in graph['edges']}
observations = {}
wd = {}
hydrated_wd = set()
artist_info = {}
hydrated_artists = set()
mb_links = defaultdict(set)
artist_roles = {
    'composer': 'composed_by',
    'lyricist': 'lyrics_by',
    'writer': 'written_by',
    'arranger': 'arranged_by',
    'instrument': 'instrument_performance_by',
    'vocal': 'vocal_performance_by',
    'performer': 'performed_by',
    'performing orchestra': 'orchestra_performance_by',
    'producer': 'produced_by',
    'mix': 'mixed_by',
    'conductor': 'conducted_by',
    'orchestrator': 'orchestrated_by',
    'programming': 'programmed_by',
    'remixer': 'remixed_by',
    'recording': 'recording_engineered_by',
    'mastering': 'mastered_by',
    'editor': 'edited_by',
}
for row in links:
    mb_links[row['mbid']].add('wd:' + row['qid'])
for key, payload in payloads.items():
    sid = 'source:expanded:' + key[:20]
    graph['sources'][sid] = {**index['requests'][key], 'snapshot': archive_path.as_posix(), 'member': 'responses/' + key + '.json', 'license': 'CC0-1.0 (imported core fields)', 'provider': 'MusicBrainz' if 'musicbrainz.org' in index['requests'][key]['url'] else 'Wikidata'}
    if '/ws/2/artist/' in index['requests'][key]['url'] and 'id' in payload:
        artist_info.setdefault(payload['id'], []).append((payload, sid))
    for qid, entity in payload.get('entities', {}).items():
        if 'missing' in entity:
            continue
        item = wd.setdefault(qid, {'labels': {}, 'aliases': {}, 'claims': {}, 'sources': [], 'records': []})
        item['labels'].update(entity.get('labels', {}))
        item['aliases'].update(entity.get('aliases', {}))
        item['claims'].update(entity.get('claims', {}))
        item['sources'].append(sid)
        item['records'].append((entity, sid))
        for statement in entity.get('claims', {}).get('P434', []):
            if statement.get('rank') != 'deprecated' and statement['mainsnak'].get('snaktype') == 'value':
                mb_links[statement['mainsnak']['datavalue']['value']].add('wd:' + qid)
    stack = [payload]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            artists = item.get('artists', [])
            if isinstance(item.get('artist'), dict):
                artists = artists + [item['artist']]
            for record in artists:
                if 'id' in record:
                    artist_info.setdefault(record['id'], []).append((record, sid))
            stack.extend(value for value in item.values() if isinstance(value, (dict, list)))
        elif isinstance(item, list):
            stack.extend(item)

for sid, source in list(graph['sources'].items()):
    if not sid.startswith(('source:expanded:', 'source:scope:')):
        source['snapshot'] = archive_path.as_posix()
        source['member'] = 'legacy/' + sid.replace(':', '-') + '.body'
        source['sha256'] = index['legacy_sources'][sid]['sha256']
        source['checksum_basis'] = index['legacy_sources'][sid]['checksum_basis']
id_redirects = {}
for mbid, candidates in mb_links.items():
    if len(candidates) != 1:
        continue
    wd_original = next(iter(candidates))
    mb_original = 'mb:artist:' + mbid
    if wd_original not in registry and mb_original in registry:
        registry[wd_original] = registry[mb_original]
    if wd_original in registry and mb_original in registry and registry[wd_original] != registry[mb_original]:
        id_redirects[registry[mb_original]] = registry[wd_original]
for edge in graph['edges']:
    edge['assertions'] = [{'source_id': edge['source_id'], 'source_note': edge['source_note'], 'qualifiers': {}, 'origin': 'preserved_pilot'}]


def node(original, label, kind, source, fields=None, connection=None):
    global next_id
    if original not in original_ids:
        node_id = registry.get(original)
        if node_id is None:
            node_id = 'n' + str(next_id)
            next_id += 1
        original_ids[original] = node_id
        graph['nodes'][node_id] = {'label': label, 'type': kind, 'entity_kind': 'agent' if kind == 'unspecified_agent' else kind, 'aliases': [], 'original_id': original}
    node_id = original_ids[original]
    record = graph['nodes'][node_id]
    if label != record['label'] and label not in record['aliases']:
        record['aliases'].append(label)
    if connection and 'connection' not in record:
        record['connection'] = connection
    if fields:
        # Keep different source descriptions separately instead of overwriting them.
        identity = (node_id, json.dumps(fields, ensure_ascii=False, sort_keys=True))
        if identity not in observations:
            observation = {'fields': fields, 'source_ids': []}
            observations[identity] = observation
            record.setdefault('source_records', []).append(observation)
        if source not in observations[identity]['source_ids']:
            observations[identity]['source_ids'].append(source)
    return node_id


def edge(subject, relation, target, source, locator, details=None):
    graph['relations'].setdefault(relation, {'meaning': relation})
    triple = (subject, relation, target)
    assertion = {'source_id': source, 'source_note': locator, 'qualifiers': {}}
    if details:
        assertion.update(details)
    if triple not in edge_index:
        identity = graph['nodes'][subject]['original_id'] + '\0' + relation + '\0' + graph['nodes'][target]['original_id']
        record = {'id': 'fact:' + hashlib.sha256(identity.encode()).hexdigest()[:20], 'from': subject, 'relation': relation, 'to': target, 'source_id': source, 'source_note': locator, 'assertions': []}
        graph['edges'].append(record)
        edge_index[triple] = record
    record = edge_index[triple]
    if assertion not in record['assertions']:
        record['assertions'].append(assertion)


def wd_node(qid, kind, connection=None):
    if qid in hydrated_wd:
        return original_ids['wd:' + qid]
    hydrated_wd.add(qid)
    entity = wd.get(qid, {})
    label = qid
    for language in ['mk', 'en', 'sr'] + sorted(entity.get('labels', {})):
        if language in entity.get('labels', {}):
            label = entity['labels'][language]['value']
            break
    sources = entity.get('sources', [])
    result = node('wd:' + qid, label, kind, sources[0] if sources else None, None, connection)
    for raw, sid in entity.get('records', []):
        fields = {'provider': 'Wikidata', 'id': qid, 'labels': raw.get('labels', {}), 'aliases': raw.get('aliases', {}), 'claims': {p: raw.get('claims', {}).get(p, []) for p in ['P31', 'P106', 'P27', 'P434']}}
        node('wd:' + qid, label, kind, sid, fields, connection)
    for entry in entity.get('labels', {}).values():
        if entry['value'] != graph['nodes'][result]['label'] and entry['value'] not in graph['nodes'][result]['aliases']:
            graph['nodes'][result]['aliases'].append(entry['value'])
    for language in ['mk', 'en', 'sr']:
        for entry in entity.get('aliases', {}).get(language, []):
            if entry['value'] != graph['nodes'][result]['label'] and entry['value'] not in graph['nodes'][result]['aliases']:
                graph['nodes'][result]['aliases'].append(entry['value'])
    graph['nodes'][result]['entity_source_ids'] = sources
    graph['nodes'][result].setdefault('external_ids', {})['wikidata'] = [qid]
    return result


def artist(record, source, connection=None):
    mbid = record['id']
    original = 'mb:artist:' + mbid
    if len(mb_links[mbid]) == 1:
        original = next(iter(mb_links[mbid]))
        if original[3:] in wd:
            wd_node(original[3:], 'unspecified_agent', connection)
    label = record['name']
    for alias in record.get('aliases', []):
        if alias.get('locale') in ['mk', 'mk_MK'] and alias.get('primary'):
            label = alias['name']
            break
    result = node(original, label, 'unspecified_agent', source, None, connection)
    external = graph['nodes'][result].setdefault('external_ids', {}).setdefault('musicbrainz_artists', [])
    if mbid not in external:
        external.append(mbid)
    if len(mb_links[mbid]) == 1:
        graph['nodes'][result]['external_ids']['wikidata'] = [next(iter(mb_links[mbid]))[3:]]
    if mbid in hydrated_artists:
        return result
    hydrated_artists.add(mbid)
    for information, sid in artist_info.get(mbid, []) + [(record, source)]:
        fields = {k: v for k, v in information.items() if k not in ['tags', 'genres', 'score', 'rating', 'annotation']}
        node(original, information['name'], 'unspecified_agent', sid, fields)
        for alias in information.get('aliases', []):
            if alias['name'] != graph['nodes'][result]['label'] and alias['name'] not in graph['nodes'][result]['aliases']:
                graph['nodes'][result]['aliases'].append(alias['name'])
    return result


def release_group(record, source, connection):
    kind = {'Album': 'album', 'Single': 'single', 'EP': 'ep', 'Broadcast': 'broadcast'}.get(record.get('primary-type'), 'release_group')
    fields = {k: v for k, v in record.items() if k not in ['releases', 'score', 'count', 'tags']}
    result = node('mb:release-group:' + record['id'], record['title'], kind, source, fields, connection)
    for credit in record.get('artist-credit', []):
        if isinstance(credit, dict) and 'artist' in credit:
            target = artist(credit['artist'], source, connection)
            edge(target, 'released', result, source, '/release-groups/id=' + record['id'] + '/artist-credit', {'origin': 'MusicBrainz release-group artist-credit'})
    for edition in record.get('releases', []):
        edition_id = node('mb:release:' + edition['id'], edition['title'] + ' [' + edition['id'][:8] + ']', 'release', source, edition, connection)
        edge(result, 'has_edition', edition_id, source, '/release-groups/id=' + record['id'] + '/releases')
    return result


def release(record, source, connection):
    fields = {k: v for k, v in record.items() if k not in ['score', 'tags']}
    result = node('mb:release:' + record['id'], record['title'] + ' [' + record['id'][:8] + ']', 'release', source, fields, connection)
    group = record.get('release-group')
    group_id = release_group(group, source, connection) if group else None
    if group_id:
        edge(group_id, 'has_edition', result, source, '/releases/id=' + record['id'] + '/release-group')
    for credit in record.get('artist-credit', []):
        if isinstance(credit, dict) and 'artist' in credit:
            target = artist(credit['artist'], source, connection)
            edge(result, 'release_credited_to', target, source, '/releases/id=' + record['id'] + '/artist-credit')
    for medium in record.get('media', []):
        for track in medium.get('tracks', []):
            recording = track.get('recording')
            if recording and 'id' in recording:
                recording_id = node('mb:recording:' + recording['id'], recording.get('title', track['title']), 'recording', source, recording, connection)
                edge(result, 'contains_recording', recording_id, source, '/releases/id=' + record['id'] + '/tracks/id=' + track['id'], {'track': {k: v for k, v in track.items() if k != 'recording'}, 'medium': {k: v for k, v in medium.items() if k != 'tracks'}})
                for credit in recording.get('artist-credit', []):
                    if isinstance(credit, dict) and 'artist' in credit:
                        target = artist(credit['artist'], source, connection)
                        edge(recording_id, 'credited_to', target, source, '/releases/id=' + record['id'] + '/recording/artist-credit')
    return result


# Explicit eligibility seeds and film credits. Preserve qualifications on each assertion.
for mbid, item in eligible.items():
    sid = 'source:expanded:' + item['source_key'][:20]
    artist(item['artist'], sid, {'connection': 'musicbrainz_artist_country_MK', 'country': 'MK', 'source_id': sid})
film_connections = defaultdict(list)
for row in film_rows:
    film_connections[row['film']['value'].split('/')[-1]].append({'connection': row['connection']['value'], 'anchor': row['anchor']['value'].split('/')[-1], 'source_id': 'source:expanded:' + row['_source_key'][:20]})
for qid, connections in film_connections.items():
    film_id = wd_node(qid, 'film', connections[0])
    graph['nodes'][film_id]['documented_connections'] = connections
    for key, payload in payloads.items():
        entity = payload.get('entities', {}).get(qid, {})
        for prop, relation in [('P57', 'directed_by'), ('P86', 'music_by'), ('P161', 'cast_member')]:
            for statement in entity.get('claims', {}).get(prop, []):
                snak = statement.get('mainsnak', {})
                if statement.get('rank') == 'deprecated' or snak.get('snaktype') != 'value':
                    continue
                value = snak['datavalue']['value']
                if not isinstance(value, dict) or 'id' not in value:
                    continue
                sid = 'source:expanded:' + key[:20]
                target = wd_node(value['id'], 'unspecified_agent', {'connection': 'credited_on_eligible_film', 'via_entity': film_id, 'source_id': sid})
                edge(film_id, relation, target, sid, '/entities/' + qid + '/claims/' + prop + '/' + statement['id'], {'upstream_claim_id': statement['id'], 'qualifiers': statement.get('qualifiers', {}), 'rank': statement.get('rank'), 'references': statement.get('references', [])})

allowed_recordings = {original.split(':')[-1] for original in registry if original.startswith('mb:recording:')}
for key, payload in payloads.items():
    sid = 'source:expanded:' + key[:20]
    connection = {'connection': 'source_connected_to_eligible_media', 'source_id': sid}
    groups = payload.get('release-groups', [])
    if '/ws/2/release-group/' in index['requests'][key]['url'] and 'id' in payload:
        groups = [payload]
    for group in groups:
        if 'mb:release-group:' + group['id'] in original_ids or any(c.get('artist', {}).get('id') in eligible for c in group.get('artist-credit', []) if isinstance(c, dict)):
            release_group(group, sid, connection)
    editions = payload.get('releases', [])
    if '/ws/2/release/' in index['requests'][key]['url'] and 'id' in payload:
        editions = [payload]
    for edition in editions:
        if 'mb:release:' + edition['id'] in original_ids or (edition.get('country') == 'MK' and len(edition.get('release-events', [])) <= 1):
            edition_connection = {'connection': 'source_connected_to_existing_media', 'source_id': sid}
            if edition.get('country') == 'MK' and len(edition.get('release-events', [])) <= 1:
                edition_connection['connection'] = 'release_country_MK'
            release(edition, sid, edition_connection)
    recordings = payload.get('recordings', [])
    if '/ws/2/recording/' in index['requests'][key]['url'] and 'id' in payload:
        recordings = [payload]
    for recording in recordings:
        if recording['id'] not in allowed_recordings:
            continue
        fields = {k: v for k, v in recording.items() if k not in ['releases', 'relations', 'score', 'tags']}
        recording_id = node('mb:recording:' + recording['id'], recording['title'], 'recording', sid, fields, connection)
        for credit in recording.get('artist-credit', []):
            if isinstance(credit, dict) and 'artist' in credit:
                target = artist(credit['artist'], sid, connection)
                edge(recording_id, 'credited_to', target, sid, '/recordings/id=' + recording['id'] + '/artist-credit')
        for edition in recording.get('releases', []):
            edition_id = release(edition, sid, connection)
            edge(edition_id, 'contains_recording', recording_id, sid, '/recordings/id=' + recording['id'] + '/releases/id=' + edition['id'])
        # Work nodes remain distinct from the recording that performs the work.
        relation_queue = [(recording_id, recording.get('relations', []))]
        expanded_works = set()
        for subject, relationships in relation_queue:
            for relationship in relationships:
                target_type = relationship.get('target-type')
                raw_target = relationship.get(target_type, {})
                if target_type not in ['artist', 'work'] or 'id' not in raw_target:
                    continue
                upstream_type = relationship['type']
                if target_type == 'artist':
                    target = artist(raw_target, sid, connection)
                    relation = artist_roles.get(upstream_type, 'mb:artist:' + relationship['type-id'])
                else:
                    target = node('mb:work:' + raw_target['id'], raw_target['title'], 'music_work', sid, {k: v for k, v in raw_target.items() if k != 'relations'}, connection)
                    relation = 'recording_of' if upstream_type == 'performance' else 'mb:work:' + relationship['type-id']
                    context_key = (target, json.dumps(raw_target.get('relations', []), sort_keys=True))
                    if raw_target.get('relations') and context_key not in expanded_works:
                        expanded_works.add(context_key)
                        relation_queue.append((target, raw_target['relations']))
                details = {k: v for k, v in relationship.items() if k not in ['artist', 'work']}
                if relation.startswith('mb:'):
                    relation += ':' + relationship.get('direction', 'unspecified')
                details['origin'] = 'MusicBrainz relationship'
                edge(subject, relation, target, sid, '/recordings/id=' + recording['id'] + '/relations/' + relationship['type-id'], details)
                graph['relations'][relation]['upstream_type'] = upstream_type
                if relation.startswith('mb:'):
                    graph['relations'][relation]['meaning'] = 'MusicBrainz relationship: ' + upstream_type + ' (' + relationship.get('direction', 'unspecified') + ' from this entity to the target); attributes are retained on assertions.'

for key, payload in payloads.items():
    sid = 'source:expanded:' + key[:20]
    stack = [payload]
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(item)
            continue
        if not isinstance(item, dict):
            continue
        stack.extend(value for value in item.values() if isinstance(value, (dict, list)))
        work = item.get('work', {})
        original = 'mb:work:' + work.get('id', '')
        if original not in original_ids:
            continue
        subject = original_ids[original]
        for relationship in work.get('relations', []):
            target_type = relationship.get('target-type')
            raw_target = relationship.get(target_type, {})
            if target_type not in ['artist', 'work'] or 'id' not in raw_target:
                continue
            target_original = 'mb:' + target_type + ':' + raw_target['id']
            if target_type == 'artist' and len(mb_links[raw_target['id']]) == 1:
                target_original = next(iter(mb_links[raw_target['id']]))
            if target_original not in original_ids:
                continue
            target = original_ids[target_original]
            relation = artist_roles.get(relationship['type']) if target_type == 'artist' else None
            if relation is None:
                relation = 'mb:' + target_type + ':' + relationship['type-id'] + ':' + relationship['direction']
            details = {k: v for k, v in relationship.items() if k not in ['artist', 'work']}
            details['origin'] = 'MusicBrainz relationship'
            edge(subject, relation, target, sid, '/works/id=' + work['id'] + '/relations/' + relationship['type-id'], details)

legacy_contexts = {}
thin_sources = set()
for sid, payload in legacy_payloads.items():
    for qid, record in payload.get('entities', {}).items():
        for prop, relation in [('P57', 'directed_by'), ('P86', 'music_by'), ('P161', 'cast_member')]:
            for statement in record.get('claims', {}).get(prop, []):
                value = statement.get('mainsnak', {}).get('datavalue', {}).get('value', {})
                if not isinstance(value, dict) or 'id' not in value:
                    continue
                key = (sid, 'wd:' + qid, relation, 'wd:' + value['id'])
                context = {'qualifiers': statement.get('qualifiers', {}), 'rank': statement.get('rank'), 'references': statement.get('references', []), 'upstream_claim_id': statement['id']}
                legacy_contexts.setdefault(key, []).append(context)
    if 'release-groups' in payload and any('artist-credit' not in group for group in payload['release-groups']):
        thin_sources.add(sid)
    if '/ws/2/release/' in index['legacy_sources'][sid]['url'] and 'release-group' not in payload:
        thin_sources.add(sid)
    if '/ws/2/release/' in index['legacy_sources'][sid]['url'] and 'id' in payload:
        for medium in payload.get('media', []):
            for track in medium.get('tracks', []):
                recording = track.get('recording')
                if recording:
                    key = (sid, 'mb:release:' + payload['id'], 'contains_recording', 'mb:recording:' + recording['id'])
                    context = {'track': {k: v for k, v in track.items() if k != 'recording'}, 'medium': {k: v for k, v in medium.items() if k != 'tracks'}}
                    legacy_contexts.setdefault(key, []).append(context)
for record in graph['edges']:
    assertions = []
    has_expanded_source = any(a.get('origin') != 'preserved_pilot' for a in record['assertions'])
    for assertion in record['assertions']:
        key = (assertion['source_id'], graph['nodes'][record['from']]['original_id'], record['relation'], graph['nodes'][record['to']]['original_id'])
        if assertion.get('origin') == 'preserved_pilot' and key in legacy_contexts:
            for context in legacy_contexts[key]:
                enriched = dict(assertion)
                enriched.update(context)
                assertions.append(enriched)
        elif assertion.get('origin') == 'preserved_pilot' and assertion['source_id'] in thin_sources and record['relation'] in ['released', 'has_edition'] and has_expanded_source:
            record.setdefault('historical_assertions', []).append({'assertion': assertion, 'reason': 'Response lacks explicit relationship fields; retained in history after a richer source was added.'})
        else:
            assertions.append(assertion)
    record['assertions'] = assertions
    record['source_id'] = assertions[0]['source_id']
    record['source_note'] = assertions[0]['source_note']

# Select a useful primary type while retaining every source type assertion.
mb_types = {'Person': 'person', 'Group': 'music_group', 'Orchestra': 'orchestra', 'Choir': 'choir', 'Character': 'fictional_character', 'Other': 'other_artist'}
for node_id, record in graph['nodes'].items():
    types = []
    class_claims = []
    detailed_types = []
    for observation in record.get('source_records', []):
        fields = observation['fields']
        if record['entity_kind'] == 'agent' and fields.get('type') in mb_types and mb_types[fields['type']] not in types:
            types.append(mb_types[fields['type']])
        if record['entity_kind'] == 'music_work' and fields.get('type') and fields.get('provider') != 'Wikidata':
            work_type = 'music_work:' + fields['type']
            if work_type not in types:
                types.append(work_type)
        for secondary in fields.get('secondary-types', []):
            if secondary not in detailed_types:
                detailed_types.append(secondary)
        for statement in fields.get('claims', {}).get('P31', []):
            if statement.get('rank') == 'deprecated' or statement.get('mainsnak', {}).get('snaktype') != 'value':
                continue
            qid = statement['mainsnak']['datavalue']['value'].get('id')
            if qid:
                class_claims.append(statement)
                class_labels = wd.get(qid, {}).get('labels', {})
                class_label = class_labels.get('en', class_labels.get('mk', {'value': qid}))['value']
                if class_label not in detailed_types:
                    detailed_types.append(class_label)
                if qid == 'Q5' and 'person' not in types:
                    types.append('person')
    if types:
        record['type'] = types[0] if len(types) == 1 else 'multiple_source_types'
    elif record['type'] in ['contributor', 'unspecified_agent']:
        record['type'] = 'unspecified_agent'
        if class_claims:
            qid = class_claims[0]['mainsnak']['datavalue']['value']['id']
            label = wd.get(qid, {}).get('labels', {}).get('en', {}).get('value')
            if label:
                record['type'] = label
    if record['entity_kind'] == 'film' and detailed_types:
        specific_types = [value for value in detailed_types if value != 'film']
        record['type'] = specific_types[0] if specific_types else 'film'
    if types == ['music_group'] and detailed_types:
        record['type'] = detailed_types[0]
    record['types'] = list(dict.fromkeys([record['type']] + types + detailed_types))
    if class_claims:
        record['wikidata_type_assertions'] = class_claims

invalid_credit_targets = set()
for node_id, record in graph['nodes'].items():
    for statement in record.get('wikidata_type_assertions', []):
        value = statement['mainsnak'].get('datavalue', {}).get('value', {})
        if value.get('id') == 'Q13406463':
            invalid_credit_targets.add(node_id)
active_edges = []
graph['excluded_assertions'] = []
for record in graph['edges']:
    if record['relation'] in ['cast_member', 'directed_by', 'music_by'] and record['to'] in invalid_credit_targets:
        graph['excluded_assertions'].append({'edge': record, 'target_record': graph['nodes'][record['to']], 'reason': 'Wikimedia list article cannot be a film credit recipient.'})
    else:
        active_edges.append(record)
graph['edges'] = active_edges

used = {e['from'] for e in graph['edges']} | {e['to'] for e in graph['edges']}
graph['nodes'] = {key: value for key, value in graph['nodes'].items() if key in used or key in pilot_ids}
for relation, schema in graph['relations'].items():
    matching = [e for e in graph['edges'] if e['relation'] == relation]
    schema['from_types'] = sorted({graph['nodes'][e['from']]['type'] for e in matching})
    schema['to_types'] = sorted({graph['nodes'][e['to']]['type'] for e in matching})
graph['relations']['credited_to']['meaning'] = 'Снимка → артист наведен во recording artist-credit; не утврдува улога на изведувач или композитор.'
graph['relations']['released']['meaning'] = 'Артист → група изданија наведена во artist-credit; не утврдува кој е издавачот или датумот на издавање.'
graph['relations']['has_edition']['meaning'] = 'Група изданија (албум, сингл, EP...) → конкретно издание.'
for relation, meaning in {'recording_of': 'Снимка → музичко дело наведено како изведено во снимката.', 'release_credited_to': 'Конкретно издание → артист наведен во artist-credit на изданието.', 'vocal_performance_by': 'Снимка → артист со експлицитен вокален кредит.', 'instrument_performance_by': 'Снимка → артист со експлицитен инструментален кредит; инструментот е во атрибутите.', 'produced_by': 'Снимка → кредитиран продуцент.', 'mixed_by': 'Снимка → кредитиран автор на миксот.', 'written_by': 'Музичко дело → кредитиран автор без раздвојување на музика и текст.'}.items():
    if relation in graph['relations']:
        graph['relations'][relation]['meaning'] = meaning
graph['status'] = 'automatically_imported_source_assertions'
graph['collection'] = {
    'source_archive': archive_path.as_posix(),
    'source_archive_sha256': hashlib.sha256(archive_path.read_bytes()).hexdigest(),
    'scope': 'Documented Macedonian-connected film and music; country/language/credit evidence, official domestic artist origin and festival participation. Related works and contributors are retained through explicit source connections. Worldwide digital availability alone is excluded.',
    'human_review_required_for_import': False,
    'truth_policy': 'Assertions from frozen source records, not independent verification of real-world truth.',
    'qualification_policy': 'Qualifications, ranks, attributes, dates and separate source assertions are preserved. Generated questions use unqualified, non-deprecated evidence.',
    'specificity_policy': 'Preserve source entity types, multiple types, release-group subtypes, edition/medium/track metadata, artist-credit spelling and join phrases; works and recordings are distinct entities.',
    'identity_policy': 'Merge only through an unambiguous explicit Wikidata MusicBrainz artist ID. Keep original provider identifiers and redirect superseded local IDs.',
    'id_redirects': id_redirects,
    'identity_conflicts_not_merged': {mbid: sorted(values) for mbid, values in mb_links.items() if len(values) > 1},
    'rebuild': 'python build-graph.py',
    'failed_requests': index.get('failed_requests', []),
    'statistics': {
        'nodes': len(graph['nodes']),
        'edges': len(graph['edges']),
        'node_types': dict(Counter(n['type'] for n in graph['nodes'].values())),
        'edge_types': dict(Counter(e['relation'] for e in graph['edges'])),
    },
}
with open('data/media-knowledge-graph-expanded.json', 'w', encoding='utf-8', newline='\r\n') as file:
    # Retain newlines, but avoid extra indentation in this source-rich dataset.
    json.dump(graph, file, ensure_ascii=False, indent=0)
print(json.dumps(graph['collection']['statistics'], ensure_ascii=False, indent=2))
