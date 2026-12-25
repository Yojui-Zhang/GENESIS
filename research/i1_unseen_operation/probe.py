"""Fixed development diagnostic. Only the service sees its Decimal mode."""
import csv
import decimal
import subprocess
import sys

MODES = ("FLOOR", "CEILING", "DOWN", "UP", "HALF_UP", "HALF_DOWN")
TRAIN = [s * x for x in range(5, 86, 20) for s in (1, -1)]
TEST = [x for x in range(-99, 100) if x and x not in TRAIN]


def rule(mode, x):
    sign = 1 if x > 0 else -1
    return {"FLOOR": -1, "CEILING": 1, "DOWN": -sign, "UP": sign,
            "HALF_UP": sign if abs(x) >= 50 else -sign,
            "HALF_DOWN": sign if abs(x) > 50 else -sign}[mode]


def session(binary, mode):
    possible = set(MODES)
    rows = []
    context = decimal.Context(rounding=getattr(decimal, "ROUND_" + mode))
    with subprocess.Popen([binary], text=True, bufsize=1, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as reader:
        for x in TRAIN + TEST:
            print(x, file=reader.stdin, flush=True)
            votes = tuple(map(int, reader.stdout.readline().split()))
            assert len(votes) == 5 and set(votes) <= {-1, 0, 1}
            options = {rule(m, x) for m in possible}
            analytic = next(iter(options)) if len(options) == 1 else 0
            value = decimal.Decimal(x).scaleb(-2)
            result = context.quantize(value, decimal.Decimal(1))
            truth = 1 if result > value else -1
            assert result != value and truth == rule(mode, x)
            rows.append((mode, x, *votes, analytic, truth))
            if x in TRAIN:
                print(truth, file=reader.stdin, flush=True)
                possible = {m for m in possible if rule(m, x) == truth}
        reader.stdin.close()
        assert reader.wait(timeout=2) == 0 and not reader.stdout.read()
    return rows


def main():
    traces = [session(sys.argv[1], m) for m in MODES]
    assert len(TEST) == 188 and len(set(TRAIN + TEST)) == 198
    for a, b in zip(*traces[-2:]):
        assert a[1:-1] == b[1:-1]
        assert (a[-1] != b[-1]) == (abs(a[1]) == 50)
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow("mode x clear last nearest agree rotated analytic truth".split())
    for rows in traces:
        out.writerows(rows)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("checks required")
    main()
