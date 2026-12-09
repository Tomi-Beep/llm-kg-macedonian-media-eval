import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
names = ['run-benchmark.py', 'score-results.py', 'requirements.txt', 'data/search-check-questions.json']
buffer = io.BytesIO()
with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
    for name in names:
        archive.writestr(name, (root / name).read_bytes())
encoded = base64.b64encode(buffer.getvalue()).decode()
path = root / 'kaggle/kg-navigation-check.ipynb'
notebook = json.loads(path.read_text(encoding='utf-8'))
for cell in notebook['cells']:
    if cell.get('id') == 'input-bundle':
        cell['source'] = ['INPUT_BUNDLE = ' + repr(encoded)]
notebook['metadata']['input_sha256'] = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names}
path.write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print('Updated notebook inputs:', len(buffer.getvalue()), 'compressed bytes')
