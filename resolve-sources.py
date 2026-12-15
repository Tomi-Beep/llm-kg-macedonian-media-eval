import hashlib
import json
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

graph = json.loads(Path('data/media-knowledge-graph-expanded.json').read_text(encoding='utf-8'))
archive_path = Path('data/media-source-snapshots.zip')
with zipfile.ZipFile(archive_path) as archive:
    index = json.loads(archive.read('index.json'))

artists = set()
for node in graph['nodes'].values():
    if node['type'] == 'unspecified_agent':
        artists.update(node.get('external_ids', {}).get('musicbrainz_artists', []))
responses = {}
failures = []
cache = Path('.cache/type-lookups')
cache.mkdir(parents=True, exist_ok=True)
urls = ['https://musicbrainz.org/ws/2/artist/' + mbid + '?fmt=json' for mbid in sorted(artists)]
for node in graph['nodes'].values():
    if node['type'] == 'unspecified_agent' and node['original_id'].startswith('wd:'):
        urls.append('https://www.wikidata.org/w/api.php?' + urlencode({'action': 'wbgetentities', 'ids': node['original_id'][3:], 'props': 'claims|labels|aliases', 'languages': 'mk|en|sr', 'format': 'json'}))
audit = json.loads(Path('results/graph-quality/audit.json').read_text(encoding='utf-8'))
by_id = {edge['id']: edge for edge in graph['edges']}
for issue in audit['source_agreement']['non_full_pass_assertions']:
    if issue['status'] != 'not_verified_from_response':
        continue
    edge = by_id[issue['edge']]
    target = graph['nodes'][edge['to']]['original_id']
    if edge['relation'] == 'has_edition':
        urls.append('https://musicbrainz.org/ws/2/release/' + target.split(':')[-1] + '?inc=recordings+release-groups+artist-credits&fmt=json')
    if edge['relation'] == 'released':
        urls.append('https://musicbrainz.org/ws/2/release-group/' + target.split(':')[-1] + '?inc=artists&fmt=json')
urls = list(dict.fromkeys(urls))
for position, url in enumerate(urls):
    key = hashlib.sha256(url.encode()).hexdigest()
    if key in index['requests']:
        continue
    cached = cache / (key + '.json')
    metadata = cache / (key + '.meta.json')
    if cached.exists() and metadata.exists():
        responses[key] = cached.read_bytes()
        index['requests'][key] = json.loads(metadata.read_text(encoding='utf-8'))
        continue
    time.sleep(1.1)
    request = urllib.request.Request(url, headers={'User-Agent': 'MacedonianMediaResearch/0.3 (https://github.com/Tomi-Beep/llm-kg-macedonian-media-eval)', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
    except (urllib.error.URLError, TimeoutError) as error:
        failures.append({'url': url, 'error': str(error)})
        print('Source unavailable:', str(error), flush=True)
        continue
    json.loads(raw)
    responses[key] = raw
    index['requests'][key] = {'url': url, 'retrieved_at': datetime.now(timezone.utc).isoformat(), 'sha256': hashlib.sha256(raw).hexdigest()}
    cached.write_bytes(raw)
    metadata.write_text(json.dumps(index['requests'][key]), encoding='utf-8')
    if (position + 1) % 20 == 0:
        print('Source records checked:', position + 1, '/', len(urls), flush=True)

documents = {}
scope_pages = [
    ('foltin', 'https://foltin.mk/about', 'wd:Q5464876', 'band_from_Bitola'),
    ('petrit-ceku', 'https://ohridskoleto.com.mk/en/events/petri-ceku-guitar-kosovo-croatia/', 'wd:Q7178837', 'Ohrid_Summer_programme'),
]
for name, url, subject, criterion in scope_pages:
    if name in index.get('scope_documents', {}):
        continue
    request = urllib.request.Request(url, headers={'User-Agent': 'MacedonianMediaResearch/0.3'})
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
    documents[name] = raw
    index.setdefault('scope_documents', {})[name] = {'url': url, 'subject': subject, 'criterion': criterion, 'member': 'scope/' + name + '.html', 'sha256': hashlib.sha256(raw).hexdigest(), 'retrieved_at': datetime.now(timezone.utc).isoformat()}

temporary = archive_path.with_suffix('.zip.tmp')
with zipfile.ZipFile(archive_path) as old, zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as new:
    for member in old.namelist():
        if member not in ['index.json', 'question-membership.json']:
            new.writestr(member, old.read(member))
    for key, raw in responses.items():
        new.writestr('responses/' + key + '.json', raw)
    for name, raw in documents.items():
        new.writestr('scope/' + name + '.html', raw)
    for source_id in graph['sources']:
        if source_id.startswith(('source:expanded:', 'source:scope:')):
            continue
        source = index['legacy_sources'][source_id]
        member = 'legacy/' + source_id.replace(':', '-') + '.body'
        source['sha256'] = hashlib.sha256(old.read(member)).hexdigest()
        source['checksum_basis'] = 'archived_content'
    questions = json.loads(Path('data/media-questions-expanded.json').read_text(encoding='utf-8'))
    new.writestr('question-membership.json', json.dumps(questions, ensure_ascii=False, indent=2))
    index['type_lookup_failures'] = failures
    new.writestr('index.json', json.dumps(index, ensure_ascii=False, indent=2))
temporary.replace(archive_path)
print('Added source responses:', len(responses), 'Lookup failures:', len(failures), flush=True)
