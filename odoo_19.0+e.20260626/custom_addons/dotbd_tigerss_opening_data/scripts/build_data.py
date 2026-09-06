"""Regenerate the reviewable data file from the bundled client sources."""
import importlib.util
import json
from pathlib import Path
root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('source_data', root / 'source_data.py')
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)
data = source.read_sources(root)
(root / 'data' / 'opening_data.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(data['totals'], indent=2))
print('\n'.join(data['warnings']))
