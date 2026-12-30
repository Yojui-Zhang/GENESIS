"""Frozen NC28-A source-only admission: no source execution or strategy."""
import collections
import hashlib
import json
import pathlib
import posixpath
import re
import subprocess
import sys

BASE = "892a4a1f1f98229acfd422ce8432944138fcebc6"
CAP = 262144
RAW_CAP = 64 * 1024 * 1024
EXCLUDED = {
    "third_party", "third-party", "vendor", "external", "generated", "build",
    "dist", "output", "outputs", "originals", "archive", "archives",
    "artifacts", "models", "model", "__pycache__",
}
DIRECTIVE = re.compile(rb"^[ \t\v\f]*\#[ \t\v\f]*include\b([^\r\n]*)")
QUOTED = re.compile(rb'^[ \t\v\f]*"([^"\r\n]+)"[ \t\v\f]*\r?$')
SYSTEM = re.compile(rb"^[ \t\v\f]*<[^>\r\n]+>[ \t\v\f]*\r?$")
RAW_DELIMITER = re.compile(rb'R"([^ ()\\\t\r\n\v\f]{0,16})\(')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def opaque(path):
    return sha(path.encode("utf-8"))[:16]


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def excluded(path, mode, typ):
    if not path.endswith((".cpp", ".hpp")):
        return "not_cpp_hpp"
    if typ != "blob" or mode not in ("100644", "100755"):
        return "not_regular_tracked_blob"
    if any(c.lower() in EXCLUDED or c.lower().endswith("_originals")
           for c in path.split("/")[:-1]):
        return "excluded_path_component"
    if path.lower().endswith((".generated.cpp", ".generated.hpp")):
        return "generated_like_suffix"
    return None


def strip_comments(raw):
    """Preserve every byte position/newline, quoted and raw string bytes intact.

    code marks only normal code; a # within a multiline raw string cannot
    become a directive. No splice/preprocessor/conditional simulation.
    """
    clean = bytearray(raw)
    code = bytearray(len(raw))
    n = len(raw)
    i = 0
    while i < n:
        if raw.startswith(b"//", i):
            end = raw.find(b"\n", i + 2)
            if end < 0:
                end = n
            clean[i:end] = b" " * (end - i)
            i = end
        elif raw.startswith(b"/*", i):
            end = raw.find(b"*/", i + 2)
            end = n if end < 0 else end + 2
            for k in range(i, end):
                if raw[k] not in (10, 13):
                    clean[k] = 32
            i = end
        elif raw.startswith(b'R"', i):
            m = RAW_DELIMITER.match(raw, i)
            if m is not None:
                terminator = b")" + m.group(1) + b'"'
                end = raw.find(terminator, m.end())
                i = n if end < 0 else end + len(terminator)
            else:
                code[i] = 1
                i += 1
        elif raw[i] in (34, 39):
            quote = raw[i]
            i += 1
            while i < n:
                c = raw[i]
                i += 1
                if c == 92 and i < n:
                    i += 1
                elif c == quote or c in (10, 13):
                    break
        else:
            code[i] = 1
            i += 1
    return clean, code


def directives(raw):
    clean, code = strip_comments(raw)
    off = 0
    for line, text in enumerate(clean.split(b"\n"), 1):
        m = DIRECTIVE.match(text)
        if m is not None:
            anchor = text.find(b"#", 0, m.end())
            if anchor >= 0 and code[off + anchor]:
                arg = m.group(1)
                q = QUOTED.fullmatch(arg)
                if q is not None:
                    try:
                        value = q.group(1).decode("utf-8")
                    except UnicodeDecodeError:
                        yield line, "invalid", None
                    else:
                        yield line, "quoted", value
                elif SYSTEM.fullmatch(arg):
                    yield line, "system", None
                else:
                    yield line, "nonliteral", None
        off += len(text) + 1


def normalize(path):
    p = posixpath.normpath(path)
    if p in ("", ".", "..") or p.startswith(("/", "../")):
        return None
    return p


def resolve(origin, literal, headers):
    p = literal.replace("\\", "/")
    if (not p or p.startswith("/") or re.match(r"^[A-Za-z]:", p)
            or any(ord(c) < 32 or ord(c) == 127 for c in p)):
        return "invalid", None
    relative = normalize(posixpath.join(posixpath.dirname(origin), p))
    if relative is None:
        return "outside", None
    if relative in headers:
        return "relative", relative
    root = normalize(p)
    if root in headers:
        return "root", root
    if root is not None:
        matches = [h for h in headers if h.endswith("/" + root)]
        if len(matches) == 1:
            return "suffix", matches[0]
        if len(matches) > 1:
            return "ambiguous", None
    return "unresolved", None


class Output:
    def __init__(self, out):
        self.dir = out
        out.mkdir(parents=True, exist_ok=True)
        self.bytes = 0
        self.data = out / "source_data"
        for name in ("SOURCE_CATALOG.tsv", "objects.tsv", "units.tsv", "requests.tsv",
                     "parse.jsonl", "ADMISSION.json", "source_data"):
            if (out / name).exists():
                raise RuntimeError("admission output already exists; no rerun")
        self.data.mkdir()

    def write(self, name, data, append=False):
        if isinstance(data, str):
            data = data.encode("utf-8")
        if self.bytes + len(data) > RAW_CAP - 16384:
            raise RuntimeError("source admission archival byte cap reached")
        with (self.dir / name).open("ab" if append else "xb") as f:
            f.write(data)
        self.bytes += len(data)

    def report(self, obj):
        data = (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8")
        if self.bytes + len(data) > RAW_CAP:
            raise RuntimeError("admission report exceeds archival cap")
        with (self.dir / "ADMISSION.json").open("xb") as f:
            f.write(data)


def encrow(values):
    return "\t".join(map(str, values)) + "\n"


def run(root, out):
    counts = collections.Counter()
    ex = collections.Counter()
    def diagnostic(kind, **fields):
        counts[kind] += 1
        out.write("parse.jsonl", json.dumps({"kind": kind, **fields}, sort_keys=True) + "\n", append=True)

    if git(root, "rev-parse", "--verify", BASE + "^{commit}").decode().strip() != BASE:
        raise RuntimeError("exact pinned commit unavailable")
    raw_tree = git(root, "ls-tree", "--full-tree", "-r", "-l", "-z", BASE, "--", "native", "research", "tests")
    meta = {}
    ids = {}
    for item in raw_tree.split(b"\0"):
        if not item:
            continue
        m, p = item.split(b"\t", 1)
        mode, typ, blob, size = m.decode("ascii").split()
        path = p.decode("utf-8")
        reason = excluded(path, mode, typ)
        if reason is not None:
            ex[reason] += 1
            if reason != "not_cpp_hpp":
                diagnostic("excluded", path=path, reason=reason)
            continue
        if any(ord(c) < 32 or ord(c) == 127 for c in path) or normalize(path) != path:
            raise RuntimeError("unrepresentable tracked source path")
        oid = opaque(path)
        if oid in ids:
            raise RuntimeError("opaque source ID collision")
        ids[oid] = path
        n = int(size)
        if not 0 <= n <= RAW_CAP:
            raise RuntimeError("tracked source blob exceeds static admission resource bound")
        meta[path] = {"size": n, "blob": blob, "id": oid}
    paths = sorted(meta)
    headers = [p for p in paths if p.endswith(".hpp")]
    header_set = set(headers)
    tus = [p for p in paths if p.endswith(".cpp")]
    deps = {}
    out.write("SOURCE_CATALOG.tsv", "path\tsize\tsha\tblob\n")
    for path in paths:
        m = meta[path]
        raw = git(root, "cat-file", "blob", m["blob"])
        if len(raw) != m["size"]:
            raise RuntimeError("pinned git blob size mismatch")
        m["sha"] = sha(raw)
        out.write("SOURCE_CATALOG.tsv", encrow((path, m["size"], m["sha"], m["blob"])), append=True)
        edges = []
        for line, kind, literal in directives(raw):
            if kind == "quoted":
                status, target = resolve(path, literal, header_set)
            else:
                status, target = kind, None
            diagnostic("include_" + status, path=path, line=line, literal=literal, target=target)
            if target is not None:
                edges.append((line, target))
        deps[path] = edges
    diagnostic("exclusion_summary", counts=dict(ex))

    out.write("units.tsv", "unit_id\tpath\tfamily\n")
    out.write("requests.tsv", "seq\tunit_id\tobject_id\n")
    demanded = collections.Counter()
    last = {}
    gaps_gt4 = gaps_ge4 = later_reuse = 0
    total_bytes = repeated_bytes = 0
    groups = set()
    seq = unit_count = 0
    for tu in tus:
        # Iterative pre-order DFS; fixed source directive order, first occurrence
        # wins. Cycle is diagnosed separately from within-TU duplicates.
        seen = set()
        active = {tu}
        stack = [(tu, iter(deps[tu]))]
        req = []
        while stack:
            origin, edges = stack[-1]
            item = next(edges, None)
            if item is None:
                active.remove(origin)
                stack.pop()
                continue
            line, target = item
            if target in active:
                diagnostic("cycle", unit=tu, path=origin, line=line, target=target)
            elif target in seen:
                diagnostic("within_tu_duplicate", unit=tu, path=origin, line=line, target=target)
            else:
                seen.add(target)
                req.append(target)
                active.add(target)
                stack.append((target, iter(deps[target])))
        if not req:
            diagnostic("tu_no_qualified_header", path=tu)
            continue
        family = "/".join(tu.split("/")[:-1][:2])
        groups.add(family)
        unit_count += 1
        uid = meta[tu]["id"]
        out.write("units.tsv", encrow((uid, tu, family)), append=True)
        for target in req:
            seq += 1
            m = meta[target]
            size = m["size"]
            oid = m["id"]
            total_bytes += size
            if oid in last:
                prior = last[oid]
                gap = sum(t > prior for t in last.values())
                gaps_gt4 += gap > 4
                gaps_ge4 += gap >= 4
                later_reuse += 1
                if 0 < size <= CAP:
                    repeated_bytes += size
            last[oid] = seq
            demanded[target] += 1
            out.write("requests.tsv", encrow((seq, uid, oid)), append=True)

    out.write("objects.tsv", "object_id\tpath\tsize\tsha\tblob\n")
    sizes = []
    repeated_all_bytes = 0
    source_bytes = 0
    for p in sorted(demanded):
        m = meta[p]
        raw = git(root, "cat-file", "blob", m["blob"])
        if len(raw) != m["size"] or sha(raw) != m["sha"]:
            raise RuntimeError("materialization blob mismatch")
        out.write("source_data/" + m["id"] + ".bin", raw)
        out.write("objects.tsv", encrow((m["id"], p, m["size"], m["sha"], m["blob"])), append=True)
        size = len(raw)
        sizes.append(size)
        source_bytes += size
        if demanded[p] > 1 and 0 < size <= CAP:
            repeated_all_bytes += size * demanded[p]

    storable = sum(0 < n <= CAP for n in sizes)
    repeated_share = repeated_bytes / total_bytes if total_bytes else 0.0
    metrics = {
        "eligible_cpp": len(tus), "eligible_hpp": len(headers),
        "qualified_tus": unit_count, "unique_objects": len(demanded),
        "unique_storable_headers": storable, "requests": seq,
        "repeated_objects": sum(n > 1 for n in demanded.values()),
        "later_tu_reuse_requests": later_reuse, "groups": len(groups),
        "group_names": sorted(groups), "reuse_gap_gt4": gaps_gt4, "reuse_gap_ge4": gaps_ge4,
        "total_requested_bytes": total_bytes,
        "already_seen_storable_repeated_bytes": repeated_bytes,
        "already_seen_storable_repeated_byte_share": repeated_share,
        "all_requests_repeated_retainable_bytes": repeated_all_bytes,
        "all_requests_repeated_retainable_byte_share": repeated_all_bytes / total_bytes if total_bytes else 0.0,
        "source_data_bytes": source_bytes,
        "size_distribution": {
            "empty": sum(n == 0 for n in sizes), "1_to_1024": sum(0 < n <= 1024 for n in sizes),
            "1025_to_4096": sum(1024 < n <= 4096 for n in sizes),
            "4097_to_16384": sum(4096 < n <= 16384 for n in sizes),
            "16385_to_65536": sum(16384 < n <= 65536 for n in sizes),
            "65537_to_262144": sum(65536 < n <= CAP for n in sizes),
            "oversize": sum(n > CAP for n in sizes), "min": min(sizes, default=0),
            "max": max(sizes, default=0), "sorted_bytes": sorted(sizes),
        },
        "excluded_counts": dict(ex), "diagnostic_counts": dict(counts),
        "admission_bytes_before_report": out.bytes,
    }
    gates = {
        "qualified_tus": unit_count >= 40, "unique_storable_headers": storable >= 12,
        "requests": seq >= 100, "repeated_objects": metrics["repeated_objects"] >= 8,
        "later_tu_reuse_requests": later_reuse >= 30, "groups": len(groups) >= 3,
        "reuse_gap_gt4": gaps_gt4 >= 10,
        "already_seen_storable_repeated_byte_share": repeated_share >= 0.20,
    }
    report = {"status": "PASS" if all(gates.values()) else "SOURCE_INSUFFICIENT",
              "base": BASE, "metrics": metrics, "gates": gates,
              "limits": {"workspace_bytes": CAP, "workspace_slots": 4, "admission_raw_bytes": RAW_CAP},
              "scope": "textual quoted header requests from pinned tracked Git blobs, no preprocessor"}
    out.report(report)
    print(json.dumps(report, sort_keys=True))


def main():
    if len(sys.argv) != 3 or sys.argv[1] != BASE:
        raise SystemExit("usage: scan_sources.py EXACT_BASE admission_originals")
    root = pathlib.Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"]).decode().strip())
    out = Output(pathlib.Path(sys.argv[2]))
    try:
        run(root, out)
    except Exception as e:
        out.report({"status": "ADMISSION_ERROR", "base": BASE, "reason": str(e),
                    "admission_bytes_before_report": out.bytes})
        raise


if __name__ == "__main__":
    main()
