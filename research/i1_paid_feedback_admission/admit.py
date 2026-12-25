"""PF-A01: a single bounded fetch and read-only source integrity gate. No learning."""
import collections
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import resource
import signal
import stat
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

URL = 'https://zenodo.org/records/7983239/files/finalversionALL36.xlsx?download=1'
MD5 = 'f21e0e085332670f34557dd68fd387e5'
DOWNLOAD_CAP = 256 * 1024
XML_CAP = 4 * 1024 * 1024
RECEIPT_CAP = 65536
REQUIRED = {'id', 'version', 'trial', 'rgb', 'choice', 'points', 'dist', 'nice'}
INERT = {'baserate', 'meangood', 'meanbad', 'discrim', 'nid', 'pTS', 'pSOFT', 'pGREEDY',
         'pMID', 'pMID5', 'pSDT', 'pUCB', 'vaccept'}
ALLOWED = REQUIRED | {'bout'} | INERT
S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
P = '{http://schemas.openxmlformats.org/package/2006/relationships}'
LABEL = {'GOOD': 1, 'NICE': 1, 'BAD': -1}

class GateError(Exception):
    """Fixed messages never include personal or individual-cell values."""

def require(ok, reason):
    if not ok:
        raise GateError(reason)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # no alternate endpoints, retry, login, or bypass

def fetch(receipt):
    opener = urllib.request.build_opener(NoRedirect())
    request = urllib.request.Request(URL, headers={'Accept': 'application/octet-stream',
                                                   'Accept-Encoding': 'identity'})
    try:
        with opener.open(request, timeout=20) as response:
            receipt['http_status'] = response.status
            require(response.status == 200 and response.geturl() == URL, 'unexpected HTTP response')
            require(response.headers.get('Content-Encoding', 'identity').strip().casefold() in ('', 'identity'),
                    'unexpected content encoding')
            size = response.headers.get('Content-Length')
            if size is not None:
                require(size.isdecimal() and 0 < int(size) <= DOWNLOAD_CAP, 'invalid announced length')
                receipt['announced_bytes'] = int(size)
            raw = response.read(DOWNLOAD_CAP + 1)
    except urllib.error.HTTPError as exc:
        receipt['http_status'] = exc.code  # do not read/copy remote error body
        raise GateError('official fetch HTTP failure') from None
    require(0 < len(raw) <= DOWNLOAD_CAP, 'download cap or empty response')
    receipt['source_bytes'] = len(raw)
    if size is not None:
        require(len(raw) == int(size), 'response length does not match announced metadata')
    receipt['source_md5'] = hashlib.md5(raw).hexdigest()
    receipt['source_sha256'] = hashlib.sha256(raw).hexdigest()
    require(receipt['source_md5'] == MD5, 'official checksum mismatch')
    require(226350 <= len(raw) < 226450, 'size inconsistent with official 226.4 kB')
    return raw

def xml(z, name):
    data = z.read(name)
    upper = data.upper()
    require(b'\x00' not in data and b'<!DOCTYPE' not in upper and b'<!ENTITY' not in upper, 'unsafe XML encoding/DTD/entity')
    return ET.fromstring(data.decode('utf-8-sig', errors='strict'))

def safe_zip(raw, receipt):
    z = zipfile.ZipFile(io.BytesIO(raw), 'r')
    infos = z.infolist()
    total = sum(i.file_size for i in infos)
    receipt['zip_metadata'] = {'entries': len(infos), 'uncompressed_bytes': total}
    require(0 < len(infos) <= 128 and total <= XML_CAP, 'ZIP resource cap exceeded')
    names = {i.filename for i in infos}
    require(len(names) == len(infos), 'duplicate ZIP member')
    for info in infos:
        name = info.filename
        path = PurePosixPath(name)
        require(not path.is_absolute() and '\\' not in name and '..' not in path.parts
                and ':' not in name and '\x00' not in info.orig_filename, 'unsafe ZIP path')
        require(not (info.flag_bits & 1) and not stat.S_ISLNK(info.external_attr >> 16), 'encrypted/symlink ZIP member')
        folded = name.casefold()
        require(not any(x in folded for x in ('vbaproject', 'macrosheet', 'activex', '/embeddings/', 'externallinks', 'customui')),
                'macro/embedded/external package')
        if folded.endswith(('.xml', '.rels')):
            tree = xml(z, name)  # no extraction to disk; validates all XML
            if folded.endswith('.rels'):
                for item in tree:
                    require(item.get('TargetMode', '').casefold() != 'external'
                            and not re.match(r'(?i)^(?:[a-z][a-z0-9+.-]*:|//)', item.get('Target', '')),
                            'external relationship')
            if name == '[Content_Types].xml':
                for item in tree:
                    typ = item.get('ContentType', '').casefold()
                    require(not any(x in typ for x in ('macroenabled', 'vbaproject', 'oleobject', 'activex', 'externallink')),
                            'unsafe content type')
    require({'[Content_Types].xml', 'xl/workbook.xml', 'xl/_rels/workbook.xml.rels'} <= names, 'missing workbook files')
    receipt['package_safety_checks'] = 'PASS'
    return z

def shared_strings(z):
    if 'xl/sharedStrings.xml' not in z.namelist():
        return []
    return [''.join(t.text or '' for t in item.iter(S + 't')) for item in xml(z, 'xl/sharedStrings.xml')]

def cell_value(cell, strings):
    require(cell.find(S + 'f') is None, 'formula in required cell')
    typ = cell.get('t', 'n')
    val = cell.findtext(S + 'v')
    if typ == 'inlineStr':
        return ''.join(t.text or '' for t in cell.iter(S + 't'))
    require(val is not None, 'missing cell value')
    if typ == 's':
        require(val.isdecimal() and int(val) < len(strings), 'invalid shared string reference')
        return strings[int(val)]
    require(typ in ('n', 'str', 'b'), 'unsupported cell type')
    return val

def populated(cell):
    return any(cell.find(S + child) is not None for child in ('v', 'is', 'f'))

def cells(row):
    present = {}
    for cell in row.findall(S + 'c'):
        if not populated(cell):
            continue
        match = re.fullmatch(r'([A-Z]+)([1-9][0-9]*)', cell.get('r', ''))
        require(match is not None and match.group(2) == row.get('r'), 'invalid cell position')
        col = match.group(1)
        require(col not in present, 'duplicate cell position')
        present[col] = cell
    return present

def worksheet(z, receipt):
    wb = xml(z, 'xl/workbook.xml')
    rels = xml(z, 'xl/_rels/workbook.xml.rels')
    relmap = {node.get('Id'): node for node in rels.findall(P + 'Relationship')}
    sheet_paths = []
    sheets = wb.find(S + 'sheets')
    require(sheets is not None, 'no worksheet metadata')
    for item in sheets.findall(S + 'sheet'):
        rid = item.get(R + 'id')
        rel = relmap.get(rid)
        require(rel is not None and rel.get('Type', '').endswith('/worksheet'), 'ambiguous worksheet type')
        target = rel.get('Target', '')
        path = target.lstrip('/') if target.startswith('/') else 'xl/' + target
        require(re.fullmatch(r'xl/worksheets/[^/]+\.xml', path) is not None and path in z.namelist(), 'unresolved worksheet path')
        sheet_paths.append(path)
    require(len(sheet_paths) == len(set(sheet_paths)) and sheet_paths, 'invalid worksheet mapping')
    receipt['worksheets'] = len(sheet_paths)
    strings = shared_strings(z)
    opts = []
    for path in sheet_paths:
        root = xml(z, path)
        data = root.find(S + 'sheetData')
        require(data is not None, 'missing worksheet data')
        rows = data.findall(S + 'row')
        first = next((r for r in rows if cells(r)), None)
        if first is None:
            continue  # empty worksheet, no raw values
        require(first.get('r') == '1', 'unrecognized header row')
        hdr = {col: cell_value(c, strings).strip() for col, c in cells(first).items()}
        # Do not log unknown header strings or look at cells in an unrecognized table.
        require(len(set(hdr.values())) == len(hdr) and REQUIRED <= set(hdr.values()) <= ALLOWED,
                'undocumented, duplicate or missing header')
        opts.append((rows, hdr))
    require(len(opts) == 1, 'ambiguous number of documented data worksheets')
    data_rows, hdr = opts[0]
    receipt['documented_headers'] = sorted(hdr.values())
    receipt['bout_available'] = 'bout' in hdr.values()
    read_hdr = {col: name for col, name in hdr.items() if name not in INERT}
    receipt['inert_header_count'] = len(hdr) - len(read_hdr)
    records = []
    for row in data_rows:
        if row.get('r') == '1':
            continue
        row_cells = cells(row)
        if not row_cells:
            continue
        require(set(read_hdr) <= set(row_cells) <= set(hdr), 'missing or extra nonempty required cell')
        # Inert author columns may be absent, posthoc, or formula cells; never decode those values.
        records.append({name: cell_value(row_cells[col], strings) for col, name in read_hdr.items()})
        receipt['parsed_rows'] = len(records)
        require(len(records) <= 1800, 'extra data rows')
    receipt['parsed_rows'] = len(records)
    return records

def dec(value):
    require(len(value) <= 64, 'invalid numeric field length')
    try:
        n = Decimal(value)
    except InvalidOperation:
        raise GateError('invalid numeric field') from None
    require(n.is_finite() and abs(n.adjusted()) <= 30 and abs(n.as_tuple().exponent) <= 30, 'invalid numeric magnitude')
    return n

def integer(value, lo, hi):
    n = dec(value)
    require(n == n.to_integral_value() and lo <= n <= hi, 'invalid integer field')
    return int(n)

def label(value):
    return LABEL.get(value.strip().upper())

def overlap(rows, include_t):
    groups = collections.defaultdict(list)
    for ident, trial, rgb, prior, actual in rows:
        key = (rgb, trial, prior) if include_t else (rgb, prior)
        groups[key].append((ident, actual))
    crossed, opposite, pairs, roots = 0, 0, 0, set()
    for group in groups.values():
        crossed += len({i for i, _ in group}) > 1
        positives = [i for i, x in group if x == 1]
        negatives = [i for i, x in group if x == -1]
        count = 0
        for a in positives:
            for b in negatives:
                if a != b:
                    roots.update((a, b))
                    count += 1
        pairs += count
        opposite += count > 0
    return {'rows': len(rows), 'unique_projection_keys': len(groups),
            'keys_with_multiple_roots': crossed, 'keys_with_opposing_paid_outcome': opposite,
            'cross_root_opposite_row_pairs': pairs, 'number_of_roots_in_opposite_pairs': len(roots)}

def integrity(records, receipt):
    all_counts = collections.Counter()
    errors = collections.Counter()
    require(len(records) == 1800, 'data row count differs from protocol')
    candidates = [key for key in ('dist', 'nice') if all(label(r[key]) is not None for r in records)]
    receipt['self_describing_label_columns'] = candidates
    require(candidates, 'no fully documented literal class mapping; polarity unknown')
    chosen = candidates[0]  # fixed assessor-only priority, not based on rewards
    by_root = collections.defaultdict(dict)
    root_versions = collections.defaultdict(set)
    for r in records:
        ident = integer(r['id'], 1, 36)
        version = integer(r['version'], 1, 4)
        t = integer(r['trial'], 1, 50)
        rgb = dec(r['rgb'])
        require(0 <= rgb <= 255, 'grey cue out of documented bounds')
        choice = r['choice'].strip().upper()
        require(choice in ('ACCEPT', 'REJECT'), 'choice lacks documented literal encoding')
        point = integer(r['points'], -1000000, 1000000)
        y = label(r[chosen])
        for key in ('dist', 'nice'):
            other = label(r[key])
            if other is not None and other != y:
                errors['label_disagreement'] += 1
        if 'bout' in r and integer(r['bout'], 0, 1) != int(choice == 'ACCEPT'):
            errors['bout_disagreement'] += 1
        root_versions[ident].add(version)
        all_counts[choice.lower()] += 1
        if t in by_root[ident]:
            errors['duplicate_trial'] += 1
        else:
            by_root[ident][t] = (rgb, choice, point, y)
    receipt['root_count'] = len(by_root)
    receipt['choice_counts'] = dict(all_counts)
    receipt['first_baseline_unknown'] = 36
    receipt['versions_root_counts'] = sorted(collections.Counter(next(iter(v)) for v in root_versions.values() if len(v) == 1).values())
    errors['version_changes'] = sum(len(v) != 1 for v in root_versions.values())
    errors['missing_trials'] = sum(50 - len(by_root.get(i, {})) for i in range(1, 37))
    require(len(by_root) == 36, 'root count differs from protocol')
    require(receipt['versions_root_counts'] == [8, 8, 10, 10], 'version root counts differ from protocol')
    receipt['integrity_errors'] = dict(errors)
    require(not any(errors.values()), 'root/treatment/label/bout integrity failed')
    projected = []
    counts = collections.Counter()
    for ident, history in by_root.items():
        for t in range(2, 51):
            rgb, choice, point, y = history[t]
            prior = history[t - 1][2]
            delta = point - prior
            if choice == 'ACCEPT':
                if delta not in (-1, 1):
                    errors['invalid_accept_delta'] += 1
                elif delta != y:
                    errors['accepted_delta_label_mismatch'] += 1
                else:
                    counts['accept_positive' if delta == 1 else 'accept_negative'] += 1
                actual = delta if delta in (-1, 1) else None
            else:
                if delta != 0:
                    errors['invalid_reject_delta'] += 1
                counts['reject_label_unobserved'] += 1
                actual = None
            projected.append((ident, t, rgb, prior, actual))
    receipt['adjacent_rows'] = len(projected)
    receipt['adjacent_outcomes'] = dict(counts)
    receipt['integrity_errors'] = dict(errors)
    require(len(projected) == 1764 and not any(errors.values()), 'adjacent feedback integrity failed')
    receipt['same_restricted_projection'] = overlap(projected, False)
    receipt['same_restricted_projection_with_t_audit'] = overlap(projected, True)
    receipt['scope'] = 'protocol order only; no individual receipt or ACK; t1, full UI/tier/phrase unknown; realized accept outcomes only'
    receipt['admitted_protocol_source'] = True

def main(out):
    start = time.monotonic()
    receipt = {'prereg': '7790426212fa3285715b225fe58c17629a3a6223', 'url': URL, 'version': 'v1 2023-05-29',
               'CC0_metadata': True, 'dataset_doi': '10.5061/dryad.h44j0zpr3', 'pinned_md5': MD5,
               'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               'expected_roots': 36, 'expected_rows': 1800, 'admitted_protocol_source': False}
    local = out / 'verified-source.xlsx'
    created = False
    try:
        receipt['stage'] = 'fetch'
        raw = fetch(receipt)
        receipt['stage'] = 'safe_package'
        with safe_zip(raw, receipt) as workbook:
            receipt['stage'] = 'schema'
            records = worksheet(workbook, receipt)
        receipt['stage'] = 'integrity'
        integrity(records, receipt)
        # Only a fully admitted source may be retained for the next separately authorized study.
        receipt['stage'] = 'private_retention'
        with local.open('xb') as f:
            created = True
            f.write(raw)
        require((local.stat().st_mode & 0o777) == 0o600
                and hashlib.sha256(local.read_bytes()).hexdigest() == receipt['source_sha256'], 'private raw retention check failed')
        receipt['private_source_retained'] = True
        receipt['stage'] = 'complete'
    except Exception as exc:
        receipt['admitted_protocol_source'] = False
        # Never retain a partial or unadmitted copy. This file, if created, belongs to this new directory.
        if created:
            local.unlink()
        receipt['private_source_retained'] = False
        # Never save untrusted response content, spreadsheet values, or exception messages containing those.
        receipt['failure'] = str(exc) if isinstance(exc, GateError) else type(exc).__name__
    finally:
        u = resource.getrusage(resource.RUSAGE_SELF)
        receipt['resources'] = {'cpu_affinity': sorted(os.sched_getaffinity(0)), 'cpu_limit_s': resource.getrlimit(resource.RLIMIT_CPU)[0],
                                'elapsed_s': time.monotonic() - start, 'rss_linux_kib': u.ru_maxrss, 'receipt_cap_bytes': RECEIPT_CAP}
        b = (json.dumps(receipt, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
        require(len(b) <= RECEIPT_CAP, 'result receipt cap')
        with (out / 'receipt.json').open('xb') as f:
            f.write(b)
    return 0 if receipt['admitted_protocol_source'] else 1

if __name__ == '__main__':
    assert len(sys.argv) == 2 and sys.flags.isolated and sys.dont_write_bytecode
    out = Path(sys.argv[1])
    os.umask(0o077)
    out.mkdir(mode=0o700, exist_ok=False)
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    upper = min(90, *(n for n in resource.getrlimit(resource.RLIMIT_CPU) if n != resource.RLIM_INFINITY), 90)
    resource.setrlimit(resource.RLIMIT_CPU, (upper, upper))
    signal.alarm(90)
    sys.exit(main(out))
