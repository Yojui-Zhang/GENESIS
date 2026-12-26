"""Trusted post-exit host: copy the producer's single actual frame, never run the world."""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import resource
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from envelope import CAP, canonical, decode


def read_regular(path, cap):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        s = os.fstat(f.fileno())
        assert stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and 0 < s.st_size <= cap
        raw = f.read(cap + 1)
        assert len(raw) == s.st_size
        return raw


def save_once(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, 'wb') as f:
        assert f.write(raw) == len(raw)
        f.flush()
        os.fsync(f.fileno())
        assert stat.S_IMODE(os.fstat(f.fileno()).st_mode) == 0o400


def unique(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError('duplicate JSON key')
        d[k] = v
    return d


def bad_constant(_):
    raise ValueError('nonfinite JSON')


def from_log(log):
    # Logs are evidence, not programs. Fail closed on a partial or extra frame.
    lines = log.splitlines(keepends=True)
    assert all(v.endswith(b'\n') and len(v) <= 8192 for v in lines)
    assert lines[0].startswith(b'BOUNDARY: ') and lines[0].isascii()
    if lines[-1].startswith(b'peak_rss_kib='):
        lines.pop()
    rows = []
    for line in lines[1:]:
        row = json.loads(line.decode('ascii'), object_pairs_hook=unique, parse_constant=bad_constant)
        assert type(row) is dict and type(row.get('kind')) is str
        rows.append(row)
    kinds = [r['kind'] for r in rows]
    assert kinds.count('phase_close') == kinds.count('producer_verified') == kinds.count('producer_complete') == 1
    k = kinds.index('phase_close')
    close = rows[k]
    assert close['root'][0] == 'producer' and close['cut'] == 3 and close['predicted_match'] is True
    assert close['checkpoint_ready'] is True and close['next'] == 'UNEXECUTED_SUFFIX'
    i = kinds.index('producer_verified') + 1
    assert k < i - 1 and kinds[-1] == 'producer_complete'
    chunks = rows[i:-1]
    assert 1 <= len(chunks) <= 6 and kinds.count('checkpoint_chunk') == len(chunks)
    size = chunks[0]['bytes']
    digest = chunks[0]['sha256']
    assert CAP == 16384 and type(size) is int and 1 <= size <= CAP
    assert type(digest) is str and re.fullmatch('[0-9a-f]{64}', digest)
    assert len(chunks) == (size + 3071) // 3072
    parts = []
    for j, chunk in enumerate(chunks, 1):
        assert chunk.keys() == {'kind','index','count','bytes','sha256','data'} and chunk['kind'] == 'checkpoint_chunk'
        assert all(type(chunk[n]) is int for n in ('index','count','bytes'))
        assert (chunk['index'],chunk['count'],chunk['bytes'],chunk['sha256']) == (j,len(chunks),size,digest)
        data = chunk['data']
        assert type(data) is str and data.isascii() and len(data) <= 4096
        part = base64.b64decode(data, validate=True)
        assert len(part) == min(3072, size - (j-1)*3072)
        assert base64.b64encode(part).decode('ascii') == data
        parts.append(part)
    assert rows[-1]['result'] == 'E11_PREFIX_CUT3_ONLY' and rows[-1]['sha256'] == digest
    raw = b''.join(parts)
    assert len(raw) == size and sha256(raw).hexdigest() == digest
    parsed = decode(raw, digest)  # exact world and private data; no world projection
    assert canonical(parsed) == raw
    return raw, digest, len(parts)


def transfer(directory):
    assert __debug__ and os.sched_getaffinity(0) == {0}
    for res, n in ((resource.RLIMIT_AS,536870912),(resource.RLIMIT_FSIZE,524288),
                   (resource.RLIMIT_NPROC,0),(resource.RLIMIT_CORE,0)):
        assert resource.getrlimit(res) == (n,n)
    log = read_regular(directory/'producer.log', 81920)
    custody = read_regular(directory/'execution.txt', 4096).decode('ascii').splitlines()
    assert len(custody) == 5
    wait = re.fullmatch(r'(\d+) producer wait_exit=0 capture_exit=0 bytes=(\d+)', custody[-2])
    start = re.fullmatch(r'(\d+) extract start', custody[-1])
    assert wait and start and int(wait[2]) == len(log) and int(wait[1]) <= int(start[1])
    raw, digest, count = from_log(log)
    dest = directory/'checkpoint.json'
    save_once(dest, raw)
    assert stat.S_IMODE(dest.lstat().st_mode) == 0o400 and read_regular(dest, CAP) == raw
    receipt = dict(schema='E11-host-transfer-v1', bytes=len(raw), sha256=digest, chunks=count,
                   producer_log_bytes=len(log), producer_log_sha256=sha256(log).hexdigest(),
                   producer_wait_exit=0, producer_wait_ns=int(wait[1]), extract_start_ns=int(start[1]),
                   mode='0400', exact_readback=True)
    save_once(directory/'transfer.json', canonical(receipt)+b'\n')
    print(digest, flush=True)


if __name__ == '__main__':
    assert len(sys.argv) == 2
    transfer(Path(sys.argv[1]))
