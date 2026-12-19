"""Compare different sheet weights on byte-identical fixed observations."""
import argparse
import json
from pathlib import Path

if __package__:
    from .compare_sheet_fans import clean
else:
    from compare_sheet_fans import clean


def compare(before: dict, after: dict) -> dict:
    if (any(r["links"] or r["boundary"] or r.get("rescan") or not r["model"] for r in (before, after))
            or bool(before.get("rim_clearance")) != bool(after.get("rim_clearance"))
            or any(before[k] != after[k] for k in ("side", "offset", "n", "format", "fan_guard", "rim_tips"))):
        raise ValueError("expected fixed-input model comparison")
    rows = list(zip(before["cases"], after["cases"], strict=True))
    if not rows or len(rows) != before["n"]:
        raise ValueError("incomplete comparison")
    for x, y in rows:
        if (any(x[k] != y[k] for k in ("id", "source", "payload", "reference", "reference_pieces"))
                or (x["payload"] is None and
                    (not x.get("triangles") or x.get("stage") != "scan" or not x.get("rejected")
                     or any(x[k] != y.get(k) for k in ("triangles", "stage", "rejected"))))):
            raise ValueError("unmatched input")
    clear = [(x, y) for x, y in rows if not x["reference"]["intersection_pairs"]]
    common = [(x, y) for x, y in clear if "rejected" not in x and "rejected" not in y]
    if any(x[k] != y[k] for x, y in common for k in ("pairs", "blocked_pairs", "open_truth")):
        raise ValueError("different reference labels")
    result = dict(n=len(rows), clear=len(clear), common=len(common),
                  gains=sum(clean(y) and not clean(x) for x, y in rows),
                  losses=sum(clean(x) and not clean(y) for x, y in rows),
                  new_clear_rejections=sum("rejected" in y and "rejected" not in x for x, y in clear),
                  blocked=sum(x["blocked_pairs"] for x, y in common))
    for i, name in enumerate(("before", "after")):
        valid = [pair[i] for pair in common]
        result[name] = dict(clean=sum(clean(pair[i]) for pair in rows),
                            rejected=sum("rejected" in pair[i] for pair in rows),
                            clear_clean=sum(clean(pair[i]) for pair in clear),
                            nonmanifold=sum(r["nonmanifold_vertices"] for r in valid),
                            components_wrong=sum(r["pieces"] != r["reference_pieces"] for r in valid),
                            wrong_pairs=sum(r["wrong_pairs"] for r in valid),
                            recovered=sum(r["recovered"] for r in valid))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(json.loads(args.before.read_text()), json.loads(args.after.read_text()))))
