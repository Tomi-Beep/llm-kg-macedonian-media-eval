import base64
import hashlib
import io
import json
import subprocess
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
graph_name = 'data/media-knowledge-graph-expanded.json'
subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--', graph_name], cwd=root, check=True)
graph_revision = subprocess.check_output(['git', 'log', '-1', '--format=%H', '--', graph_name], cwd=root, text=True).strip()
graph_hash = hashlib.sha256((root / graph_name).read_bytes()).hexdigest()
graph_url = 'https://raw.githubusercontent.com/Tomi-Beep/llm-kg-macedonian-media-eval/' + graph_revision + '/' + graph_name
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
    if cell.get('id') == 'setup':
        for position, line in enumerate(cell['source']):
            if 'raw.githubusercontent.com/Tomi-Beep/llm-kg-macedonian-media-eval/' in line:
                cell['source'][position] = "subprocess.run(['curl', '-fsSL', '--max-time', '180', " + repr(graph_url) + ", '-o', str(graph_path)], check=True, timeout=190)\n"
            if line.startswith("assert inputs['data/media-knowledge-graph-expanded.json'] =="):
                cell['source'][position] = "assert inputs['data/media-knowledge-graph-expanded.json'] == " + repr(graph_hash) + '\n'
notebook['metadata']['input_sha256'] = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names}
path.write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
print('Updated notebook inputs:', len(buffer.getvalue()), 'compressed bytes')
