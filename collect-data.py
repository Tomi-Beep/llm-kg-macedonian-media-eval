import hashlib
import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

# The archive is the frozen input to reconstruction, including the original pilot.
archive_path = Path('data/media-source-snapshots.zip')
cache = Path('.cache/media-specificity-2026-12-08')
cache.mkdir(parents=True, exist_ok=True)

with zipfile.ZipFile(archive_path) as archive:
    index = json.loads(archive.read('index.json'))
    graph = json.loads(archive.read('before-specificity.json'))
    eligible = json.loads(archive.read('eligible-artists.json'))
    domestic = set(json.loads(archive.read('domestic-release-ids.json')))
    saved = {key: json.loads(archive.read('responses/' + key + '.json')) for key in index['requests']}
last_mb = 0
headers = {'User-Agent': 'MacedonianMediaResearch/0.2 (https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval)', 'Accept': 'application/json'}


def fetch(url):
    global last_mb
    key = hashlib.sha256(url.encode()).hexdigest()
    if key in saved:
        return saved[key]
    path = cache / (key + '.json')
    meta = cache / (key + '.meta.json')
    if path.exists() and meta.exists():
        record = json.loads(meta.read_text(encoding='utf-8'))
        raw = path.read_bytes()
    else:
        for attempt in range(3):
            if 'musicbrainz.org' in url:
                time.sleep(max(0, 3.0 - (time.monotonic() - last_mb)))
                last_mb = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
                    raw = response.read()
                json.loads(raw)
                record = {'url': url, 'retrieved_at': datetime.now(timezone.utc).isoformat(), 'sha256': hashlib.sha256(raw).hexdigest(), 'snapshot': path.as_posix()}
                path.write_bytes(raw)
                meta.write_text(json.dumps(record), encoding='utf-8')
                break
            except (urllib.error.URLError, TimeoutError, http.client.IncompleteRead, json.JSONDecodeError) as error:
                print('Request failed:', attempt + 1, str(error), flush=True)
                if attempt == 2:
                    index['failed_requests'].append({'url': url, 'error': str(error)})
                    return None
                time.sleep(3 * (attempt + 1))
    index['requests'][key] = record
    saved[key] = json.loads(raw)
    return saved[key]


# Fetch explicit P31 types, occupations and other original claims for WD entities.
have_claims = set()
for payload in saved.values():
    for qid, entity in payload.get('entities', {}).items():
        if 'claims' in entity:
            have_claims.add(qid)
needed_qids = {n['original_id'][3:] for n in graph['nodes'].values() if n['original_id'].startswith('wd:')}
for payload in saved.values():
    for entity in payload.get('entities', {}).values():
        for prop in ['P57', 'P86', 'P161']:
            for statement in entity.get('claims', {}).get(prop, []):
                value = statement.get('mainsnak', {}).get('datavalue', {}).get('value', {})
                if isinstance(value, dict) and 'id' in value:
                    needed_qids.add(value['id'])
qids = sorted(needed_qids - have_claims)
for offset in range(0, len(qids), 50):
    url = 'https://www.wikidata.org/w/api.php?' + urllib.parse.urlencode({'action': 'wbgetentities', 'ids': '|'.join(qids[offset:offset + 50]), 'props': 'claims|labels|aliases', 'languages': 'mk|en|sr', 'format': 'json'})
    fetch(url)
    print('Wikidata types:', min(offset + 50, len(qids)), '/', len(qids), flush=True)

# Browse recordings by eligible artists; request actual roles and work-level roles.
recordings = {n['original_id'].split(':')[-1] for n in graph['nodes'].values() if n['type'] == 'recording'}
by_artist = {}
for edge in graph['edges']:
    if edge['relation'] == 'credited_to':
        for mbid in graph['nodes'][edge['to']].get('external_ids', {}).get('musicbrainz_artists', []):
            if mbid in eligible:
                by_artist.setdefault(mbid, set()).add(graph['nodes'][edge['from']]['original_id'].split(':')[-1])
covered = set()
tasks = [('artist', mbid, ids) for mbid, ids in sorted(by_artist.items())]
for _, _, ids in tasks:
    covered.update(ids)
for release_id in sorted(domestic):
    node_ids = [key for key, n in graph['nodes'].items() if n['original_id'] == 'mb:release:' + release_id]
    ids = {graph['nodes'][e['to']]['original_id'].split(':')[-1] for e in graph['edges'] if e['relation'] == 'contains_recording' and e['from'] in node_ids}
    if ids - covered:
        tasks.append(('release', release_id, ids))
        covered.update(ids)
for task_number, (link, mbid, _) in enumerate(tasks):
    offset = 0
    while True:
        url = 'https://musicbrainz.org/ws/2/recording?' + urllib.parse.urlencode({link: mbid, 'inc': 'artist-credits+artist-rels+work-rels+work-level-rels', 'limit': 100, 'offset': offset, 'fmt': 'json'})
        payload = fetch(url)
        if payload is None:
            break
        rows = payload['recordings']
        offset += len(rows)
        if not rows or offset >= payload['recording-count']:
            break
    print('Recording role sources:', task_number + 1, '/', len(tasks), flush=True)
for number, mbid in enumerate(sorted(recordings - covered)):
    fetch('https://musicbrainz.org/ws/2/recording/' + mbid + '?inc=artist-credits+artist-rels+work-rels+work-level-rels&fmt=json')
    print('Individual recording:', number + 1, '/', len(recordings - covered), flush=True)

# Keep all source entity types, including related artists newly named by role records.
artists = set()
known_artist_types = set()
classes = set()
for payload in list(saved.values()):
    stack = [payload]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if 'artist' in item and isinstance(item['artist'], dict) and 'id' in item['artist']:
                artists.add(item['artist']['id'])
                if item['artist'].get('type'):
                    known_artist_types.add(item['artist']['id'])
            for statement in item.get('claims', {}).get('P31', []):
                value = statement.get('mainsnak', {}).get('datavalue', {}).get('value', {})
                if isinstance(value, dict) and 'id' in value:
                    classes.add(value['id'])
            stack.extend(value for value in item.values() if isinstance(value, (dict, list)))
        elif isinstance(item, list):
            stack.extend(item)
artists.update(mbid for n in graph['nodes'].values() for mbid in n.get('external_ids', {}).get('musicbrainz_artists', []))
missing_types = sorted(artists - known_artist_types)
for offset in range(0, len(missing_types), 50):
    query = 'arid:(' + ' OR '.join(missing_types[offset:offset + 50]) + ')'
    fetch('https://musicbrainz.org/ws/2/artist?' + urllib.parse.urlencode({'query': query, 'limit': 100, 'fmt': 'json'}))
    print('Additional artist types:', min(offset + 50, len(missing_types)), '/', len(missing_types), flush=True)
for offset in range(0, len(classes), 50):
    fetch('https://www.wikidata.org/w/api.php?' + urllib.parse.urlencode({'action': 'wbgetentities', 'ids': '|'.join(sorted(classes)[offset:offset + 50]), 'props': 'labels', 'languages': 'mk|en', 'format': 'json'}))

# Replace the archive only after the new complete ZIP has been written.
temporary = archive_path.with_suffix('.zip.tmp')
with zipfile.ZipFile(archive_path) as old, zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as new:
    for member in old.namelist():
        if member != 'index.json' and not member.startswith('responses/'):
            new.writestr(member, old.read(member))
    for key, record in index['requests'].items():
        member = 'responses/' + key + '.json'
        raw = old.read(member) if member in old.namelist() else Path(record['snapshot']).read_bytes()
        new.writestr(member, raw)
    index['completed_at'] = datetime.now(timezone.utc).isoformat()
    new.writestr('index.json', json.dumps(index, ensure_ascii=False, indent=2))
temporary.replace(archive_path)
print('Saved frozen sources:', archive_path, 'requests:', len(index['requests']), flush=True)
