"""Download the text teacher only, with a pinned revision and LFS digest."""
import hashlib
import json
import subprocess
from pathlib import Path
from fetch_qwen import ranges

repo = 'heterodoxin/qwen4-35b-a3b-uncensored-gguf'
revision = '742cc732c21aa9d389079cec8be18b1370aada7f'
root = Path('models/qwen4-35b-a3b-uncensored')
root.mkdir(exist_ok=True, parents=True)
curl = ['curl', '-fsSL', '--retry', '4', '--connect-timeout', '20']
manifest = root / 'snapshot.json'
if not manifest.exists():
    manifest.write_bytes(subprocess.check_output(curl + [
        f'https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true']))
meta = json.loads(manifest.read_text())
if meta['id'] != repo or meta['sha'] != revision:
    raise ValueError('wrong snapshot')
for name in ['README.md', 'qwen4-35b-a3b-uncensored-NU-IQ2_XS.gguf']:
    item = next(f for f in meta['siblings'] if f['rfilename'] == name)
    path = root / name
    tmp = path if path.exists() else root / (name + '.partial')
    url = f'https://huggingface.co/{repo}/resolve/{revision}/{name}'
    if not path.exists():
        if 'lfs' in item:
            ranges(url, tmp, item['size'], curl, workers=16)
        else:
            subprocess.run(curl + ['-o',str(tmp),url], check=True)
    h = hashlib.sha256() if 'lfs' in item else hashlib.sha1(f'blob {item["size"]}\0'.encode())
    with tmp.open('rb') as src:
        for block in iter(lambda: src.read(4194304), b''):
            h.update(block)
    expected = item['lfs']['sha256'] if 'lfs' in item else item['blobId']
    if h.hexdigest() != expected or tmp.stat().st_size != item['size']:
        raise ValueError(f'hash mismatch {tmp}')
    tmp.replace(path)
    print(path, 'verified', expected, flush=True)
