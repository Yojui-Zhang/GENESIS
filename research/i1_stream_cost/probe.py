"""Offline, deterministic paired cost diagnostic. Run from the repository root."""
import csv
import string
import subprocess
import sys
import zlib

BASE = "1851d6af6f5027567d3fcf75ca3d85c16820dfc6"


def source(path):
    return subprocess.check_output(["git", "show", f"{BASE}:{path}"])


def writer():
    compressor = zlib.compressobj(6, wbits=-15)
    reader = zlib.decompressobj(-15)

    def send(block):
        encoded = compressor.compress(block) + compressor.flush(zlib.Z_SYNC_FLUSH)
        if reader.decompress(encoded) != block:
            raise ValueError("round trip failed")
        return len(encoded)
    return send


def forecast(fresh, saving):
    return max(0, fresh - saving)


def run(prefix, probe, target):
    if (len(prefix), len(probe), len(target)) != (2048, 512, 512):
        raise ValueError("unexpected block length")
    send = writer()
    priming = send(prefix)
    previous = send(probe)
    saving = writer()(probe) - previous
    fresh = writer()(target)
    keep = forecast(fresh, saving)
    clear = forecast(fresh, 0)
    # Separate full-history reference pays for all three blocks again.
    replay = writer()
    if replay(prefix) != priming or replay(probe) != previous:
        raise ValueError("prefix mismatch")
    full = replay(target)
    actual = send(target)
    if actual != full:
        raise ValueError("replay mismatch")
    return dict(previous=previous, saving=saving, keep=keep, clear=clear,
                full=full, actual=actual)


def main():
    letters = string.ascii_uppercase[1:25]
    docs = [source(f"docs/R4{k}.md") for k in letters]
    code = source("native/world/delayed_residual.hpp")[:2048]
    rows = []
    for i, doc in enumerate(docs):
        prefix = docs[i-2][:1024] + docs[i-1][:1024]
        pair = [run(p, doc[:512], doc[512:1024]) for p in (prefix, code)]
        for kind, row, other in zip(("docs", "code"), pair, pair[::-1]):
            swap = forecast(row["clear"], other["saving"])
            rows.append(dict(doc=letters[i], prefix=kind, **row, swap=swap))
    output = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    output.writeheader()
    output.writerows(rows)


if __name__ == "__main__":
    main()
