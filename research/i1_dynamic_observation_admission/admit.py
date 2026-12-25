"""DO-A01: one bounded all-root data acquisition. No predictor or external code."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import signal
import stat
import sys
import time
import urllib.error
import urllib.request

COMMIT = '79983ee498d4555f760271435656a5d2d811237c'
TREE = '5b58dafa276fff018dec5fa475a9f4ed5065b498'
MANIFEST_SHA = '28f497268810a273a6dad41e2973f7e06808742cfe930455a1a8ba2042c1de59'
REPO = 'cedricfoucault/infer-pred'
PRE = '9c18c8a390a06eff1c89804d214e40a38032a4b6'
CAP = 8192
RECEIPT_CAP = 65536
PATH = re.compile(r'data/change-point-env/sub-([A-Za-z0-9_.-]+)/infer-bet_sub-\1_block-1\.json\Z')
HEX40 = re.compile(r'[0-9a-f]{40}\Z')
FIELDS = {'trialIdx', 'betloc', 'betwid', 'obs', 'hmean', 'hsd', 'score', 'pounds'}


class GateError(Exception):
    """Fixed labels only; never echo participant fields/paths."""


def need(ok, reason):
    if not ok:
        raise GateError(reason)


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def bad_constant(_):
    raise GateError('nonfinite JSON constant')


def decode(raw):
    return json.loads(raw.decode('utf-8', errors='strict'), object_pairs_hook=unique,
                      parse_float=Decimal, parse_constant=bad_constant)


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def manifest(path, result):
    st = path.stat()
    need(stat.S_ISREG(st.st_mode) and st.st_mode & 0o777 == 0o600 and st.st_size == 5674,
         'private metadata file permission, type or size mismatch')
    raw = path.read_bytes()
    result['manifest_sha256'] = sha(raw)
    need(result['manifest_sha256'] == MANIFEST_SHA, 'immutable manifest SHA mismatch')
    m = decode(raw)
    need(set(m) == {'repository', 'commit', 'tree', 'scope', 'files', 'source_metadata'}
         and (m['repository'], m['commit'], m['tree'], m['scope']) ==
             (REPO, COMMIT, TREE, 'E1 first block each of all 30 roots'),
         'manifest identity mismatch')
    need(set(m['source_metadata']) == {'data/README.md', 'data/LICENSE'}, 'missing source documentation metadata')
    entries = m['files']
    need(type(entries) is list and len(entries) == 30, 'manifest count mismatch')
    roots, h, sizes = set(), set(), []
    for row in entries:
        need(set(row) == {'path', 'sha', 'size'}, 'manifest entry schema mismatch')
        match = PATH.fullmatch(row['path'])
        need(match is not None and match.group(1) not in ('.', '..'), 'manifest path not E1 block1')
        need(match.group(1) not in roots and HEX40.fullmatch(row['sha']) and row['sha'] not in h,
             'duplicate root or invalid/duplicate blob hash')
        roots.add(match.group(1))
        h.add(row['sha'])
        need(type(row['size']) is int and 0 < row['size'] <= CAP, 'manifest size invalid')
        sizes.append(row['size'])
    need(len(roots) == 30 and (sum(sizes), min(sizes), max(sizes)) == (200040, 6453, 6806),
         'manifest size aggregate mismatch')
    result['manifest_entries'] = len(entries)
    result['manifest_expected_bytes'] = sum(sizes)
    return sorted(entries, key=lambda row: row['path'])


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def fetch(row):
    """Exactly one approved official URL, no redirects/retries. Return only fixed error labels."""
    url = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/{row['path']}"
    req = urllib.request.Request(url, headers={'Accept': 'application/json', 'Accept-Encoding': 'identity'})
    status = 'unconfirmed'
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=10) as r:
            status = str(r.status)
            need(r.status == 200 and r.geturl() == url, 'unexpected HTTP response')
            need(r.headers.get('Content-Encoding', 'identity').strip().casefold() in ('', 'identity'),
                 'unexpected content encoding')
            length = r.headers.get('Content-Length')
            if length is not None:
                need(length.isdecimal() and int(length) == row['size'], 'announced size differs from immutable metadata')
            raw = r.read(min(CAP, row['size']) + 1)
        need(len(raw) == row['size'] and len(raw) <= CAP, 'raw size differs from immutable metadata')
        git_blob = hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()
        need(git_blob == row['sha'], 'raw Git blob mismatch')
        return status, None, raw
    except urllib.error.HTTPError as exc:
        # Never read response body or echo URL/path.
        return str(exc.code), 'official HTTP failure', None
    except Exception as exc:
        return status, str(exc) if isinstance(exc, GateError) else type(exc).__name__, None


def progress(out, receipt):
    # Checkpoint records completed prior batches and current scheduled/unconfirmed count.
    # If abruptly killed, actual sends/completions in the scheduled batch remain unknown.
    b = encoded(receipt)
    need(len(b) <= RECEIPT_CAP, 'checkpoint resource cap')
    tmp = out / 'progress.tmp'
    with tmp.open('xb') as f:
        f.write(b)
    os.replace(tmp, out / 'progress.json')


def acquire(entries, receipt, out):
    all_raw = []
    statuses, failures = Counter(), Counter()
    receipt.update(scheduled_requests=0, completed_requests=0, verified_blobs=0,
                   not_yet_scheduled=30, unconfirmed_scheduled=0, raw_bytes_verified=0)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for start in range(0, len(entries), 4):
            batch = entries[start:start + 4]
            receipt['scheduled_requests'] += len(batch)
            receipt['not_yet_scheduled'] = len(entries) - receipt['scheduled_requests']
            receipt['unconfirmed_scheduled'] = len(batch)
            progress(out, receipt)
            result = list(pool.map(fetch, batch))
            # Complete current in-flight batch; abort before submitting any later requests if failure.
            for status, error, raw in result:
                receipt['completed_requests'] += 1
                statuses[status] += 1
                if error is None:
                    all_raw.append(raw)
                    receipt['verified_blobs'] += 1
                    receipt['raw_bytes_verified'] += len(raw)
                else:
                    failures[error] += 1
            receipt['unconfirmed_scheduled'] = 0
            receipt['http_status_counts'] = dict(statuses)
            receipt['fetch_failures'] = dict(failures)
            progress(out, receipt)
            need(not failures, 'source batch failed; no new requests')
    need(len(all_raw) == 30 and receipt['raw_bytes_verified'] == 200040, 'incomplete raw denominator')
    return all_raw


def number(v, lo, hi):
    need(type(v) in (int, Decimal), 'required field not numeric')
    d = Decimal(v)
    need(d.is_finite() and lo <= d <= hi and len(d.as_tuple().digits) <= 50
         and abs(d.as_tuple().exponent) <= 50, 'numeric field out of contract')
    return d


def angle(v):
    d = number(v, 0, 360)
    return Decimal(0) if d in (0, 360) else d


def canon(d):
    # No rounding. Strip only exactly irrelevant decimal zeroes.
    s = format(d, 'f')
    return s.rstrip('0').rstrip('.') if '.' in s else s


def check_block(raw):
    block = decode(raw)
    need(type(block) is dict and set(block) == FIELDS, 'unknown/missing block fields')
    # Only check the documented scalar type/finite condition of these two inert fields.
    # Their values are never used, saved or emitted.
    need(all(type(block[key]) in (int, Decimal) and Decimal(block[key]).is_finite()
             for key in ('score', 'pounds')), 'invalid inert scalar metadata')
    for key in ('trialIdx', 'betloc', 'betwid', 'obs', 'hmean', 'hsd'):
        need(type(block[key]) is list and len(block[key]) == 100, 'unaligned field length/type')
    need(all(type(t) is int for t in block['trialIdx']) and block['trialIdx'] == list(range(100)), 'trial index mismatch')
    loc = [angle(x) for x in block['betloc']]
    width = [number(x, 60, 120) for x in block['betwid']]
    obs = [angle(x) for x in block['obs']]
    mean = [angle(x) for x in block['hmean']]
    sd = [number(x, 10, 30) for x in block['hsd']]
    need(len(loc) == 100 and all(x in (60, 120) for x in width)
         and all(x in (10, 30) for x in sd), 'unexpected width or variance state')
    # Hidden generative sequence and true observations are assessor checks only.
    # score/pounds passed only scalar finite checks; their values are not used or emitted.
    cm = [mean[t] != mean[t - 1] for t in range(1, 100)]
    cs = [sd[t] != sd[t - 1] for t in range(1, 100)]
    return {'obs_digest': sha(encoded([canon(a) for a in obs])),
            'schedule_digest': sha(encoded([[canon(a), canon(b)] for a, b in zip(mean, sd, strict=True)])),
            'mean_changes': sum(cm), 'sd_changes': sum(cs), 'both_changes': sum(a and b for a, b in zip(cm, cs, strict=True))}


def duplicates(values):
    cnt = Counter(values)
    return {'distinct_sequences': len(cnt), 'duplicate_groups': sum(n > 1 for n in cnt.values()),
            'roots_in_duplicate_groups': sum(n for n in cnt.values() if n > 1), 'max_group_size': max(cnt.values())}


def inspect(raws, receipt):
    checked = []
    for raw in raws:
        checked.append(check_block(raw))
        receipt['schema_valid_roots'] = len(checked)
        receipt['schema_valid_trials'] = 100 * len(checked)
    need(len(checked) == 30, 'schema root denominator')
    receipt['obs_sequence_overlap'] = duplicates(x['obs_digest'] for x in checked)
    receipt['hidden_schedule_overlap_assessor_only'] = duplicates(x['schedule_digest'] for x in checked)
    receipt['hidden_dynamics_assessor_only'] = {
        **{key: sum(x[key] for x in checked) for key in ('mean_changes', 'sd_changes', 'both_changes')},
        'roots_with_mean_change': sum(x['mean_changes'] > 0 for x in checked),
        'roots_with_sd_change': sum(x['sd_changes'] > 0 for x in checked)}
    receipt['neighbor_transitions_per_kind'] = 30 * 99
    receipt['root_independence_claim'] = False  # uniqueness of sequences is not proof of independent outcome seeds
    receipt['shared_obs_requires_cluster_design'] = receipt['obs_sequence_overlap']['duplicate_groups'] > 0


def retain(entries, raws, raw_digests, out, receipt):
    cache = out / 'verified-source'
    cache.mkdir(mode=0o700)
    made = []
    try:
        index = []
        for ordinal, (row, raw, digest) in enumerate(zip(entries, raws, raw_digests, strict=True), 1):
            file = cache / f'block-{ordinal:02}.json'
            with file.open('xb') as f:
                made.append(file)
                f.write(raw)
            need(file.stat().st_mode & 0o777 == 0o600 and sha(file.read_bytes()) == digest, 'private raw retention mismatch')
            index.append({'ordinal': ordinal, 'bytes': len(raw), 'git_blob_sha1': row['sha'], 'sha256': digest})
        b = encoded({'source_commit': COMMIT, 'source_tree': TREE, 'manifest_sha256': MANIFEST_SHA, 'entries': index})
        need(len(b) <= RECEIPT_CAP, 'private index resource cap')
        file = cache / 'index.json'
        with file.open('xb') as f:
            made.append(file)
            f.write(b)
        need(file.stat().st_mode & 0o777 == 0o600 and sha(file.read_bytes()) == sha(b), 'private index retention mismatch')
        receipt['private_index_sha256'] = sha(b)
        receipt['private_index_bytes'] = len(b)
        receipt['private_verified_source_retained'] = True
    except Exception:
        # Clean ONLY exclusive files created during this attempt, never original metadata.
        for file in made:
            file.unlink()
        cache.rmdir()
        raise


def main(manifest_path, out):
    start = time.monotonic()
    receipt = {'prereg': PRE, 'source_repository': REPO, 'source_commit': COMMIT, 'source_tree': TREE,
               'code_sha256': sha(Path(__file__).read_bytes()), 'expected_roots': 30, 'expected_trials': 3000,
               'admitted_protocol_source': False, 'private_verified_source_retained': False}
    try:
        receipt['stage'] = 'manifest'
        entries = manifest(manifest_path, receipt)
        receipt['stage'] = 'official_fetch'
        raws = acquire(entries, receipt, out)
        raw_digests = [sha(raw) for raw in raws]  # bind all exact blobs before any trial JSON parsing
        receipt['ordered_raw_digest_manifest_sha256'] = sha(encoded(raw_digests))
        receipt['stage'] = 'schema'
        inspect(raws, receipt)
        receipt['stage'] = 'private_retention'
        retain(entries, raws, raw_digests, out, receipt)
        receipt['scope'] = 'E1 first block; published protocol only; no ACK/time receipts; restricted obs-only future forecast'
        receipt['admitted_protocol_source'] = True
        receipt['stage'] = 'complete'
    except Exception as exc:
        receipt['failure'] = str(exc) if isinstance(exc, GateError) else type(exc).__name__
    finally:
        u = resource.getrusage(resource.RUSAGE_SELF)
        receipt['resources'] = {'cpu_affinity': sorted(os.sched_getaffinity(0)), 'cpu_limit_s': resource.getrlimit(resource.RLIMIT_CPU)[0],
                                'elapsed_s': time.monotonic() - start, 'rss_linux_kib': u.ru_maxrss, 'receipt_cap_bytes': RECEIPT_CAP}
        b = encoded(receipt)
        need(len(b) <= RECEIPT_CAP, 'final aggregate resource cap')
        with (out / 'receipt.json').open('xb') as f:
            f.write(b)
    return 0 if receipt['admitted_protocol_source'] else 1


if __name__ == '__main__':
    assert len(sys.argv) == 3 and sys.flags.isolated and sys.dont_write_bytecode
    os.umask(0o077)
    out = Path(sys.argv[2])
    out.mkdir(mode=0o700, exist_ok=False)
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    ceiling = min(90, *(n for n in resource.getrlimit(resource.RLIMIT_CPU) if n != resource.RLIM_INFINITY), 90)
    resource.setrlimit(resource.RLIMIT_CPU, (ceiling, ceiling))
    signal.alarm(90)
    sys.exit(main(Path(sys.argv[1]), out))
