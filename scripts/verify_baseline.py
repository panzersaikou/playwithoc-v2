import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parents[1]/'baseline'
for entry in json.loads((root/'checksums.json').read_text()):
    data=(root/'original'/entry['path']).read_bytes()
    actual=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    if actual!=entry['blob_sha']:
        raise SystemExit('Baseline differs: '+entry['path'])
print('All 6 baseline files match the pinned GitHub blob checksums.')
