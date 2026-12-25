"""One static audit of the exact signed T01 archive; no extraction or commands."""
import collections
import gzip
import hashlib
import json
import os
import signal
import stat
import struct
import sys
import tarfile
import time

INPUT_BYTES = 3722961
INPUT_SHA = 'b1382140c8e6c1b83d2aa7a1e2f1ea96d049110e9e75f79ea64af63ec0fa5a53'
EXPANDED_CAP = 32 * 1024**2
RECEIPT_CAP = 128 * 1024
ROWS_CAP = 88 * 1024
SELECTED_CAP = 8 * 1024**2
ELF_PATHS = {'sbin/apk', 'usr/sbin/apk', 'bin/apk', 'usr/bin/apk',
             'bin/busybox', 'usr/bin/busybox',
             'lib/ld-musl-x86_64.so.1', 'lib/libc.musl-x86_64.so.1',
             'usr/lib/ld-musl-x86_64.so.1', 'usr/lib/libc.musl-x86_64.so.1'}
TEXT_CAPS = {'lib/apk/db/installed': 512 * 1024, 'etc/apk/repositories': 16 * 1024,
             'etc/alpine-release': 4 * 1024}


def fail(message):
    raise ValueError(message)


def deadline(*_):
    fail('inner deadline')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stable(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def rowbytes(value):
    return len(json.dumps(value, ensure_ascii=True, separators=(',', ':')).encode())


def name(raw):
    if not raw or '\\' in raw or '\0' in raw or raw.startswith('/') or len(raw) > 512:
        fail('invalid member name')
    while raw.startswith('./'):
        raw = raw[2:]
    raw = raw.rstrip('/')
    if raw in ('', '.'):
        return ''
    if any(part in ('', '.', '..') for part in raw.split('/')):
        fail('ambiguous/traversal member name')
    return raw


def link_target(parent, target):
    if not target or '\\' in target or '\0' in target or len(target) > 512:
        fail('invalid link target')
    parts = [] if target.startswith('/') else parent.split('/') if parent else []
    for component in target.split('/'):
        if component in ('', '.'):
            continue
        if component == '..':
            if not parts:
                fail('link escapes prospective root')
            parts.pop()
        else:
            parts.append(component)
    return '/'.join(parts)


def key_path(path):
    return path.endswith('.pub') and path.startswith(('etc/apk/keys/', 'usr/share/apk/keys/'))


def elf_info(data):
    if len(data) < 64 or data[:6] != b'\x7fELF\x02\x01' or data[6] != 1:
        fail('not little-endian ELF64')
    fields = struct.unpack_from('<HHIQQQIHHHHHH', data, 16)
    etype, machine, version, entry, phoff, _, _, ehsize, phentsize, phnum, *_ = fields
    if version != 1 or ehsize != 64 or phentsize != 56 or not 1 <= phnum <= 128 or phoff + phentsize*phnum > len(data):
        fail('invalid ELF program-header geometry')
    interps = []
    for i in range(phnum):
        ptype, _, poff, _, _, filesz, _, _ = struct.unpack_from('<IIQQQQQQ', data, phoff+i*phentsize)
        if poff+filesz > len(data):
            fail('ELF file segment outside selected bytes')
        if ptype == 3:
            if not 2 <= filesz <= 512 or data[poff+filesz-1] != 0:
                fail('invalid ELF interpreter')
            interps.append(data[poff:poff+filesz-1].decode('ascii'))
    if len(interps) > 1:
        fail('multiple ELF interpreters')
    return {'sha256': digest(data), 'bytes': len(data), 'machine': machine,
            'type': etype, 'entry': entry, 'interpreter': interps[0] if interps else None}


def inspect_installed(data):
    packages = []
    text = data.decode('utf-8')
    for stanza in text.split('\n\n'):
        if not stanza.strip():
            continue
        pva = [[line[2:] for line in stanza.splitlines() if line.startswith(ch+':')] for ch in 'PVA']
        if any(len(values) != 1 or not values[0] or len(values[0]) > 128 for values in pva):
            fail('invalid installed package identity')
        packages.append([values[0] for values in pva])
    if len(packages) > 128 or len({x[0] for x in packages}) != len(packages):
        fail('ambiguous installed inventory')
    return sorted(packages)


def resolve(entries, start):
    path = start
    seen = set()
    for _ in range(64):
        if path in seen:
            fail('selected link cycle')
        seen.add(path)
        if path not in entries:
            fail('selected target absent')
        item = entries[path]
        if item[1] in ('file', 'contiguous'):
            return path
        if item[1] == 'symlink':
            path = link_target(path.rpartition('/')[0], item[6])
        elif item[1] == 'hardlink':
            path = name(item[6])
        else:
            fail('selected target is not regular data')
    fail('selected link-depth limit')


def run(src, result):
    if os.getuid() == 0 or os.getuid() != os.geteuid() or len(os.sched_getaffinity(0)) != 1:
        fail('require a single nonroot CPU')
    entries, selected = {}, {}
    rows_bytes, selected_bytes = 0, 0
    st0 = None
    fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, 'rb') as f:
        st0 = os.fstat(f.fileno())
        if not stat.S_ISREG(st0.st_mode) or st0.st_uid != os.getuid() or st0.st_mode & 0o077 or st0.st_size != INPUT_BYTES:
            fail('archive identity/mode/size')
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
        if h.hexdigest() != INPUT_SHA or stable(st0) != stable(os.fstat(f.fileno())):
            fail('retained input hash/identity mismatch')
        result['input_verified'] = True
        f.seek(0)
        with gzip.GzipFile(fileobj=f, mode='rb') as gz:
            def consume(n, keep=False):
                if n < 0 or result['expanded_bytes'] + n > EXPANDED_CAP:
                    fail('expanded stream cap')
                out = bytearray() if keep else None
                while n:
                    data = gz.read(min(n, 65536))
                    result['expanded_bytes'] += len(data)
                    if not data:
                        fail('truncated tar record')
                    if keep:
                        out.extend(data)
                    n -= len(data)
                return bytes(out) if keep else None

            # Strict basic tar headers only: explicit STOP on extended/sparse formats;
            # this is not a general-purpose archive extractor.
            while True:
                header = consume(512, True)
                if header == bytes(512):
                    if consume(512, True) != bytes(512):
                        fail('tar terminator requires two zero blocks')
                    while True:
                        left = EXPANDED_CAP - result['expanded_bytes']
                        if left <= 0:
                            fail('expanded cap before proven EOF')
                        data = gz.read(min(65536, left))
                        result['expanded_bytes'] += len(data)
                        if result['expanded_bytes'] > EXPANDED_CAP or any(data):
                            fail('nonzero trailer or expanded cap')
                        if not data:
                            break
                    break
                info = tarfile.TarInfo.frombuf(header, 'utf-8', 'strict')
                kind = {tarfile.REGTYPE: 'file', tarfile.AREGTYPE: 'file',
                        tarfile.DIRTYPE: 'dir', tarfile.SYMTYPE: 'symlink',
                        tarfile.LNKTYPE: 'hardlink'}.get(info.type, 'unsupported')
                path = name(info.name)
                row = [path or '.', kind, info.size, oct(info.mode), info.uid, info.gid,
                       info.linkname, info.type.hex(), info.uname, info.gname]
                rows_bytes += rowbytes(row) + 1
                if len(result['members']) >= 2048 or rows_bytes > ROWS_CAP or len(info.linkname) > 512:
                    fail('member inventory receipt cap')
                result['members'].append(row)
                if path in entries or kind == 'unsupported' or info.issparse() or info.size < 0:
                    fail('duplicate path, special/extended/sparse record or negative size')
                if not path and kind != 'dir':
                    fail('root entry not directory')
                entries[path] = row
                if kind != 'file' and info.size:
                    fail('non-regular member with payload')
                if kind == 'symlink':
                    link_target(path.rpartition('/')[0], info.linkname)
                if kind == 'hardlink':
                    name(info.linkname)
                if kind == 'file':
                    result['regular_payload_bytes'] += info.size
                cap = 4 * 1024**2 if path in ELF_PATHS else TEXT_CAPS.get(path, 16*1024 if key_path(path) else 0)
                if cap and kind == 'file':
                    if info.size > cap or selected_bytes+info.size > SELECTED_CAP:
                        fail('selected metadata cap')
                    selected_bytes += info.size
                    selected[path] = consume(info.size, True)
                else:
                    consume(info.size)
                if info.size % 512 and any(consume(512 - info.size % 512, True)):
                    fail('nonzero tar payload padding')
        if stable(st0) != stable(os.fstat(f.fileno())):
            fail('input changed during audit')

    # A symlink or non-directory ancestor of any stored member makes extraction uncertain.
    for path, row in entries.items():
        parent = path.rpartition('/')[0]
        while parent:
            if parent in entries and entries[parent][1] != 'dir':
                fail('stored member under non-directory ancestor')
            parent = parent.rpartition('/')[0]
        if row[1] == 'hardlink':
            resolve(entries, path)
    result['counts'] = dict(collections.Counter(row[1] for row in entries.values()))
    result['shape'] = 'BASIC_TAR_STATIC_SHAPE_ONLY'
    result['absolute_symlinks'] = [r[0] for r in entries.values() if r[1] == 'symlink' and r[6].startswith('/')]
    result['setid_members'] = [r[0] for r in entries.values() if int(r[3], 8) & 0o6000]
    result['selected'] = {p: {'sha256': digest(v), 'bytes': len(v)} for p, v in selected.items()}
    apks = [p for p in ('sbin/apk', 'usr/sbin/apk', 'bin/apk', 'usr/bin/apk') if p in entries]
    if not apks:
        fail('apk path absent')
    apk_targets = {resolve(entries, p) for p in apks}
    if len(apk_targets) != 1:
        fail('ambiguous apk targets')
    apk_target = next(iter(apk_targets))
    apk = elf_info(selected[apk_target])
    if apk['machine'] != 62 or apk['type'] not in (2, 3) or not apk['interpreter'] or not apk['interpreter'].startswith('/'):
        fail('apk architecture/interpreter not expected')
    loader_target = resolve(entries, name(apk['interpreter'][1:]))
    loader = elf_info(selected[loader_target])
    if loader['machine'] != 62 or loader['type'] != 3:
        fail('musl loader architecture/type not expected')
    result['apk_elf'] = {'paths': apks, 'target': apk_target, **apk}
    result['loader_elf'] = {'target': loader_target, **loader}
    busy_paths = [p for p in ('bin/busybox', 'usr/bin/busybox') if p in entries]
    busy_targets = {resolve(entries, p) for p in busy_paths}
    if len(busy_targets) != 1:
        fail('busybox target absent/ambiguous')
    busy_target = next(iter(busy_targets))
    busy = elf_info(selected[busy_target])
    if busy['machine'] != 62 or busy['type'] not in (2, 3):
        fail('busybox ELF architecture/type not expected')
    result['busybox_elf'] = {'paths': busy_paths, 'target': busy_target, **busy}
    result['packages'] = inspect_installed(selected['lib/apk/db/installed'])
    if not {'apk-tools', 'musl', 'busybox'}.issubset({p[0] for p in result['packages']}):
        fail('required package metadata absent')
    result['release'] = selected['etc/alpine-release'].decode('utf-8').strip()
    result['repositories'] = selected['etc/apk/repositories'].decode('utf-8').splitlines()
    if result['release'] != '3.25.1' or rowbytes(result['repositories']) > 16*1024:
        fail('release mismatch / repository receipt cap')
    keys = []
    for p in sorted(entries):
        if p.startswith('etc/apk/keys/') and key_path(p):
            target = resolve(entries, p)
            data = selected[target]
            if b'PRIVATE KEY' in data or not any(s in data for s in (b'BEGIN PUBLIC KEY', b'BEGIN RSA PUBLIC KEY')):
                fail('unexpected public repository-key syntax')
            keys.append({'path': p, 'target': target, 'bytes': len(data), 'sha256': digest(data)})
    if not keys or len(keys) > 64 or rowbytes(keys) > 12*1024:
        fail('public repository-key inventory absent/oversized')
    result['repository_key_files'] = keys
    result['disposition'] = 'STATIC_BASE_SHAPE_AND_TOOL_METADATA_ONLY'


def main():
    if len(sys.argv) != 3:
        fail('usage: base_audit.py retained-archive new-receipt')
    src, output = sys.argv[1:]
    parent = os.stat(os.path.dirname(os.path.abspath(output)), follow_symlinks=False)
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o077:
        fail('private receipt parent required')
    start = time.monotonic()
    rc = 1
    result = {'disposition': 'UNKNOWN_STOP', 'input_sha256': INPUT_SHA, 'input_bytes': INPUT_BYTES,
              'input_verified': False, 'expanded_bytes': 0, 'regular_payload_bytes': 0,
              'members': [], 'extracted': False, 'executed_payload': False}
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(27)
    try:
        run(src, result)
        rc = 0
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'[:512]
    signal.alarm(0)
    result['wall_s'] = time.monotonic() - start
    raw = json.dumps(result, ensure_ascii=True, separators=(',', ':')).encode() + b'\n'
    if len(raw) > RECEIPT_CAP:
        # Do not emit an over-budget partial JSON. Preserve a digest and compact
        # prefix of the observed rows, with original archive still intact.
        result = {'disposition': 'UNKNOWN_STOP', 'error': 'receipt cap', 'full_length': len(raw),
                  'full_sha256': digest(raw), 'inventory_prefix': result['members'][:64]}
        raw = json.dumps(result, ensure_ascii=True, separators=(',', ':')).encode() + b'\n'
        rc = 1
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb', buffering=0) as f:
        if f.write(raw) != len(raw):
            fail('short receipt write')
        os.fsync(f.fileno())
    return rc


if __name__ == '__main__':
    sys.exit(main())
