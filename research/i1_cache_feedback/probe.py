"""Offline service diagnostic. Pass the path of the compiled reader."""
import csv
import functools
import itertools
import subprocess
import sys

DISTANCES = (2, 1, 4, 2, 1, 4, 2, 2, 3, 3, 2, 3)


def session(binary, capacities):
    rows = []
    keys = itertools.count()
    with subprocess.Popen([binary], text=True, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, bufsize=1) as process:
        for capacity in capacities:
            service = functools.lru_cache(maxsize=capacity)(lambda key: key)
            for d in DISTANCES:
                start = service.cache_info()
                key = next(keys)
                service(key)
                for _ in range(d):
                    service(next(keys))
                before = service.cache_info()
                assert before.hits == start.hits and before.misses == start.misses + d + 1
                print(d, file=process.stdin, flush=True)
                predictions = tuple(map(int, process.stdout.readline().split()))
                assert len(predictions) == 4 and set(predictions) <= {-1, 0, 1}
                service(key)
                end = service.cache_info()
                hit = end.hits - before.hits
                assert hit == int(d < capacity) and end.misses - before.misses == 1 - hit
                print(hit, file=process.stdin, flush=True)
                rows.append((d, *predictions, 2*hit - 1))
        process.stdin.close()
        assert process.wait(timeout=2) == 0 and not process.stdout.read()
    return rows


def main(binary):
    traces = {pair: session(binary, pair) for pair in itertools.product((2, 4), repeat=2)}
    n = len(DISTANCES)
    for initial in (2, 4):
        a, b = traces[initial, 2], traces[initial, 4]
        assert a[:n] == b[:n] and a[n][:-1] == b[n][:-1] and a[n][-1] != b[n][-1]
    for i, d in enumerate(DISTANCES * 2):
        if d in (2, 3):
            assert sum(rows[i][-1] for rows in traces.values()) == 0
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow("initial later step distance clear last votes analytic truth".split())
    for pair, rows in traces.items():
        for step, row in enumerate(rows, 1):
            output.writerow((*pair, step, *row))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("checks required")
    main(sys.argv[1])
