import hashlib
import html
import re
import sys
import unicodedata
import json
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

graph = json.loads(Path('data/media-knowledge-graph-expanded.json').read_text(encoding='utf-8'))
questions = json.loads(Path('data/media-questions-expanded.json').read_text(encoding='utf-8'))
questions += json.loads(Path('data/search-check-questions.json').read_text(encoding='utf-8'))
proof_ids = set()
for question in questions:
    for answer in question['reference']['answers']:
        for path in answer['fact_paths']:
            proof_ids.update(path)
proof_edges = [edge for edge in graph['edges'] if edge['id'] in proof_ids]
cache = Path('.cache/benchmark-evidence')
cache.mkdir(parents=True, exist_ok=True)
records = {}
failures = []
pages_only = len(sys.argv) > 1 and sys.argv[1] == 'pages'
archive_path = Path('data/benchmark-evidence.zip')
if pages_only:
    with zipfile.ZipFile(archive_path) as archive:
        previous = json.loads(archive.read('index.json'))
    records = previous['records']
    failures = previous['failures']


def download(url, purpose, pause):
    key = hashlib.sha256(url.encode()).hexdigest()
    body = cache / (key + '.body')
    metadata = cache / (key + '.json')
    if body.exists() and metadata.exists():
        record = json.loads(metadata.read_text(encoding='utf-8'))
        records[key] = record
        return body.read_bytes()
    for failure in failures:
        if failure['url'] == url:
            return None
    time.sleep(pause)
    request = urllib.request.Request(url, headers={'User-Agent': 'MacedonianMediaResearch/0.4 (https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval)'})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            final_url = response.url
    except (urllib.error.URLError, TimeoutError) as error:
        failures.append({'url': url, 'purpose': purpose, 'error': str(error)})
        return None
    record = {'url': url, 'final_url': final_url, 'purpose': purpose, 'sha256': hashlib.sha256(raw).hexdigest(), 'retrieved_at': datetime.now(timezone.utc).isoformat(), 'member': 'responses/' + key + '.body'}
    body.write_bytes(raw)
    metadata.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    records[key] = record
    return raw


def page_fields(raw, purpose):
    text = raw.decode('utf-8')
    text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    result = {'titles': [], 'years': [], 'credits': []}
    if purpose == 'external_film_bsf':
        heading = re.search(r'<h1\b[^>]*>(.*?)</h1>', text, re.S)
        title = re.search(r'<title>(.*?)</title>', text, re.S)
        if heading:
            result['titles'].append(plain_text(heading[1]))
        if title:
            result['years'] = re.findall(r'\((\d{4})\)', plain_text(title[1]))
        if 'id="index-cast"' in text:
            section = text.split('id="index-cast"', 1)[1].split('id="index-crew"', 1)[0]
            for name in re.findall(r'<a class="person-link"[^>]*>(.*?)</a>', section, re.S):
                result['credits'].append({'role': 'cast_member', 'name': plain_text(name)})
        if 'id="index-crew"' in text:
            section = text.split('id="index-crew"', 1)[1].split('id="index-organizations"', 1)[0]
            for row in re.findall(r'<div class="tw-py-2 tw-grow tw-list-item-grid">(.*?)<div class="list-episode-col-sm">', section, re.S):
                name = re.search(r'<a class="person-link"[^>]*>(.*?)</a>', row, re.S)
                role = re.search(r'<div class="tw-px-default sm:tw-col-span-3">(.*?)</div>', row, re.S)
                if name and role:
                    mapped = {'director': 'directed_by', 'music composer': 'music_by'}.get(plain_text(role[1]))
                    if mapped:
                        result['credits'].append({'role': mapped, 'name': plain_text(name[1])})
    if purpose == 'external_film_tuskanac':
        heading = re.search(r'<h2 class="large-heading left-margin">(.*?)</h2>', text, re.S)
        description = re.search(r'<h4 class="left-margin">(.*?)</h4>', text, re.S)
        if heading:
            result['titles'].append(plain_text(heading[1]))
        if description:
            result['years'] = re.findall(r'\b(?:19|20)\d{2}\b', plain_text(description[1]))
            result['titles'].append(plain_text(description[1]).split(',')[0])
        director = re.search(r'(?:REŽIJA|DIRECTOR)</span>\s*:\s*(.*?)</h4>', text, re.S)
        if director:
            for name in re.findall(r'<a\b[^>]*>(.*?)</a>', director[1], re.S):
                result['credits'].append({'role': 'directed_by', 'name': plain_text(name)})
        for heading, values in re.findall(r'<p class="uppercase"><strong>(.*?)</strong>(.*?)</p>', text, re.S):
            role = {'ULOGE:': 'cast_member', 'CAST:': 'cast_member', 'GLAZBA:': 'music_by', 'MUSIC:': 'music_by'}.get(plain_text(heading))
            if role:
                for name in re.split(r'<br\s*/?>', values):
                    name = re.sub(r'\([^)]*\)', '', plain_text(name)).strip(' ,')
                    if name:
                        result['credits'].append({'role': role, 'name': name})
    if purpose == 'external_label_avie':
        for heading, value in re.findall(r'<div class="label">(.*?)</div>\s*<div class="text">(.*?)</div>', text, re.S):
            heading = plain_text(heading)
            if heading in ['Title:', 'Cat No:']:
                result[heading] = plain_text(value)
            if heading == 'Artists:':
                result['artist_rows'] = []
                for paragraph in re.findall(r'<p\b[^>]*>(.*?)</p>', value, re.S):
                    for line in re.split(r'<br\s*/?>', paragraph):
                        result['artist_rows'].append(plain_text(line))
            if heading == 'Composer:':
                result['composers'] = [plain_text(name) for name in re.findall(r'<a\b[^>]*>(.*?)</a>', value, re.S)]
        if 'Tracklist:</h3>' in text:
            section = text.split('Tracklist:</h3>', 1)[1].split('</div>', 1)[0]
            lines = re.split(r'<br\s*/?>|</p>', section)
            result['track_lines'] = []
            result['production_rows'] = []
            for line in lines:
                line = plain_text(line)
                if re.match(r'^\d+\.', line):
                    result['track_lines'].append(line)
                if re.search(r'Producer:|Engineer:|Editor:|Mixing:', line):
                    result['production_rows'].append(line)
    if purpose == 'external_film_jsonld':
        result['movies'] = []
        for block in re.findall(r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', text, re.S):
            try:
                payload = json.loads(block)
            except json.JSONDecodeError:
                continue
            queue = payload if isinstance(payload, list) else [payload]
            while queue:
                item = queue.pop()
                if not isinstance(item, dict):
                    continue
                queue.extend(item.get('@graph', []))
                kinds = item.get('@type', [])
                if isinstance(kinds, str):
                    kinds = [kinds]
                if 'Movie' not in kinds:
                    continue
                movie = {'titles': [item.get('name', '')], 'years': [str(item.get('datePublished', ''))[:4]], 'credits': []}
                for field, role in [('director', 'directed_by'), ('actor', 'cast_member'), ('musicBy', 'music_by')]:
                    people = item.get(field, [])
                    if isinstance(people, dict):
                        people = [people]
                    for person in people:
                        if isinstance(person, dict) and person.get('name'):
                            movie['credits'].append({'role': role, 'name': person['name']})
                result['movies'].append(movie)
    if purpose == 'external_album_bandcamp':
        match = re.search(r'data-tralbum="(.*?)"', text, re.S)
        if match:
            payload = json.loads(html.unescape(match[1]))
            result['album_title'] = payload.get('current', {}).get('title')
            result['album_artist'] = payload.get('artist')
    return result


def plain_text(value):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', value)).split())


if not pages_only:
    release_ids = set()
    for edge in proof_edges:
        for node_id in [edge['from'], edge['to']]:
            if graph['nodes'][node_id]['original_id'].startswith('mb:release:'):
                release_ids.add(graph['nodes'][node_id]['original_id'].split(':')[-1])
    for position, release_id in enumerate(sorted(release_ids)):
        url = 'https://musicbrainz.org/ws/2/release/' + release_id + '?inc=recordings+artist-credits+release-groups+url-rels+labels&fmt=json'
        download(url, 'identifier_discovery_only', 1.1)
        if (position + 1) % 25 == 0:
            print('Release identifiers:', position + 1, '/', len(release_ids), flush=True)

    barcodes = set()
    isrcs = set()
    for node in graph['nodes'].values():
        for observation in node.get('source_records', []):
            fields = observation['fields']
            code = fields.get('barcode')
            if code and code.isdigit() and node['original_id'].split(':')[-1] in release_ids:
                barcodes.add(code)
    for record in list(records.values()):
        if record['purpose'] != 'identifier_discovery_only':
            continue
        payload = json.loads((cache / (hashlib.sha256(record['url'].encode()).hexdigest() + '.body')).read_bytes())
        code = payload.get('barcode')
        if code and code.isdigit():
            barcodes.add(code)
    for position, code in enumerate(sorted(barcodes)):
        download('https://api.deezer.com/album/upc:' + code, 'external_album', 0.25)
        if (position + 1) % 25 == 0:
            print('External album records:', position + 1, '/', len(barcodes), flush=True)

    recording_nodes = set()
    for edge in proof_edges:
        for node_id in [edge['from'], edge['to']]:
            if graph['nodes'][node_id]['original_id'].startswith('mb:recording:'):
                recording_nodes.add(node_id)
    for node_id in recording_nodes:
        for observation in graph['nodes'][node_id].get('source_records', []):
            isrcs.update(observation['fields'].get('isrcs', []))
    for position, code in enumerate(sorted(isrcs)):
        download('https://api.deezer.com/track/isrc:' + code, 'external_recording', 0.25)
        if (position + 1) % 25 == 0:
            print('External recording records:', position + 1, '/', len(isrcs), flush=True)

for record in list(records.values()):
    if record['purpose'] != 'external_album':
        continue
    payload = json.loads((cache / (hashlib.sha256(record['url'].encode()).hexdigest() + '.body')).read_bytes())
    next_page = payload.get('tracks', {}).get('next')
    if not next_page and payload.get('nb_tracks') != len(payload.get('tracks', {}).get('data', [])):
        next_page = payload.get('tracklist')
    while next_page:
        raw = download(next_page, 'external_album_tracks', 0.25)
        if raw is None:
            break
        next_page = json.loads(raw).get('next')

pages_path = Path('data/verification-pages.json')
pages = json.loads(pages_path.read_text(encoding='utf-8')) if pages_path.exists() else []
entities = {}
with zipfile.ZipFile('data/media-source-snapshots.zip') as archive:
    source_index = json.loads(archive.read('index.json'))
    for key, record in source_index['requests'].items():
        if 'wikidata.org' in record['url']:
            entities.update(json.loads(archive.read('responses/' + key + '.json')).get('entities', {}))
film_nodes = set()
for edge in proof_edges:
    if graph['nodes'][edge['from']]['entity_kind'] == 'film':
        film_nodes.add(edge['from'])
for url, purpose in [('https://bsf.si/sitemap-movie.xml', 'external_film_bsf'), ('https://kinotuskanac.hr/sitemap.xml', 'external_film_tuskanac')]:
    raw = download(url, 'catalogue_discovery_only', 0.5)
    if raw is None:
        continue
    links = {}
    for link in re.findall(r'<loc>(.*?)</loc>', raw.decode('utf-8')):
        if '/en/movie/' in link or '/movie/' in link:
            links[link.rstrip('/').split('/')[-1]] = link
    for node_id in sorted(film_nodes):
        node = graph['nodes'][node_id]
        entity = entities.get(node['original_id'][3:], {})
        names = [node['label']] + node['aliases']
        for label in entity.get('labels', {}).values():
            names.append(label['value'])
        for statement in entity.get('claims', {}).get('P1476', []):
            value = statement.get('mainsnak', {}).get('datavalue', {}).get('value', {})
            if isinstance(value, dict) and value.get('text'):
                names.append(value['text'])
        for name in names:
            letters = ''.join(c for c in unicodedata.normalize('NFKD', name) if not unicodedata.combining(c))
            slug = re.sub(r'[\W_]+', '-', letters.casefold()).strip('-')
            if slug in links:
                pages.append({'url': links[slug], 'purpose': purpose, 'subject': node_id})
                break
for node_id in sorted(film_nodes):
    entity = entities.get(graph['nodes'][node_id]['original_id'][3:], {})
    for statement in entity.get('claims', {}).get('P856', []):
        url = statement.get('mainsnak', {}).get('datavalue', {}).get('value')
        if isinstance(url, str) and url.startswith(('http://', 'https://')):
            pages.append({'url': url, 'purpose': 'external_film_jsonld', 'subject': node_id})
for record in list(records.values()):
    if record['purpose'] != 'identifier_discovery_only':
        continue
    payload = json.loads((cache / (hashlib.sha256(record['url'].encode()).hexdigest() + '.body')).read_bytes())
    for relation in payload.get('relations', []):
        url = relation.get('url', {}).get('resource', '')
        if '.bandcamp.com/album/' in url:
            pages.append({'url': url, 'purpose': 'external_album_bandcamp'})
pages.extend([
    {'url': 'https://www.avie-records.com/releases/concertos-nos-2-and-3-2/', 'purpose': 'external_label_avie'},
    {'url': 'https://www.avie-records.com/releases/piano-concertos-nos-1-and-4-rhapsodiy-on-a-theme-of-paganini/', 'purpose': 'external_label_avie'},
])
unique_pages = {}
for page in pages:
    unique_pages[(page['url'], page.get('subject'))] = page
pages = list(unique_pages.values())
pages_path.write_text(json.dumps(pages, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
for page in pages:
    download(page['url'], page['purpose'], 0.5)

archive_path = Path('data/benchmark-evidence.zip')
temporary = archive_path.with_suffix('.zip.tmp')
with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as archive:
    saved_records = {}
    for key, record in records.items():
        raw = (cache / (key + '.body')).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == record['sha256'], record['url']
        saved = dict(record)
        if record['purpose'] in ['catalogue_discovery_only', 'external_film_bsf', 'external_film_tuskanac', 'external_film_jsonld', 'external_label_avie', 'external_album_bandcamp']:
            fields = {} if record['purpose'] == 'catalogue_discovery_only' else page_fields(raw, record['purpose'])
            saved['response_status'] = 'credit_fields_extracted'
            if not fields.get('credits') and not fields.get('movies') and not fields.get('album_artist') and not fields.get('Cat No:'):
                saved['response_status'] = 'no_recognized_credit_fields'
            if b'<title>Client Challenge</title>' in raw:
                saved['response_status'] = 'access_challenge'
            raw = json.dumps(fields, ensure_ascii=False, indent=2).encode('utf-8')
            saved['snapshot_kind'] = 'extracted_credit_fields'
            saved['member'] = 'fields/' + key + '.json'
        saved['snapshot_sha256'] = hashlib.sha256(raw).hexdigest()
        archive.writestr(saved['member'], raw)
        saved_records[key] = saved
    remaining_failures = {}
    successful_urls = {record['url'] for record in records.values()}
    for failure in failures:
        if failure['url'] not in successful_urls:
            remaining_failures[failure['url']] = failure
    archive.writestr('index.json', json.dumps({'records': saved_records, 'failures': list(remaining_failures.values()), 'pages': pages, 'graph_sha256': hashlib.sha256(Path('data/media-knowledge-graph-expanded.json').read_bytes()).hexdigest(), 'collector_code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}, ensure_ascii=False, indent=2))
temporary.replace(archive_path)
print('Saved records:', len(records), 'Unavailable requests:', len(remaining_failures), flush=True)
