"""Paired guard ablation on the same weights, payloads and source assets."""
import argparse
import json
from pathlib import Path


def clean(row: dict) -> bool:
    return ("rejected" not in row and not row["intersection_pairs"]
            and not row["nonmanifold_vertices"] and row["pieces"] == row["reference_pieces"])


def compare(before: dict, after: dict) -> dict:
    rims = after.get("rim_tips", False)
    rescan = after.get("rescan", False)
    if (before.get("rescan") or bool(before.get("rim_tips")) != rescan
            or (rescan and not rims) or bool(before.get("fan_guard")) != rims
            or not after["fan_guard"] or not before["model"]
            or any(before[k] != after[k] for k in ("model", "side", "offset", "n", "format"))
            or any(run["links"] or run["boundary"] for run in (before, after))):
        raise ValueError("expected consecutive guard, rim or rescan stages")
    rows = list(zip(before["cases"], after["cases"], strict=True))
    if not rows or len(rows) != before["n"]:
        raise ValueError("incomplete comparison")
    for x, y in rows:
        selected = rescan and y.get("rescan") == "selected"
        if selected and y.get("side") != 2*before["side"]-1:
            raise ValueError("invalid rescan resolution")
        if (x["payload"] != (y["coarse_payload"] if selected else y["payload"])
                or any(x[k] != y[k] for k in ("id", "source", "reference", "reference_pieces"))):
            raise ValueError("unmatched input")
        if rims and not selected and "rejected" not in x and "rejected" not in y and x["predicted"] != y["predicted"]:
            raise ValueError("rim completion changed link IDs")
    clear = [(x, y) for x, y in rows if not x["reference"]["intersection_pairs"]]
    result = dict(n=len(rows), source_clear=len(clear),
                  gains=sum(clean(y) and not clean(x) for x, y in rows),
                  losses=sum(clean(x) and not clean(y) for x, y in rows),
                  rollbacks=sum(y.get("fan_rollback", False) for x, y in rows))
    if rescan:
        result.update(selected=sum(y.get("rescan") == "selected" for x, y in rows),
                      fallback=sum(y.get("rescan") == "fallback" for x, y in rows),
                      new_clear_intersections=sum(y["intersection_pairs"] > 0 and not x["intersection_pairs"]
                                                  for x, y in clear if "rejected" not in x and "rejected" not in y))
    if rims:
        result.update(completed=sum(y.get("rim_completed", 0) for x, y in rows),
                      new_clear_rejections=sum("rejected" in y and "rejected" not in x for x, y in clear),
                      new_clear_splits=sum(y["pieces"] != y["reference_pieces"]
                                           and x["pieces"] == x["reference_pieces"]
                                           for x, y in clear if "rejected" not in x and "rejected" not in y),
                      increased_clear_nonmanifold=sum(y["nonmanifold_vertices"] > x["nonmanifold_vertices"]
                                                      for x, y in clear if "rejected" not in x and "rejected" not in y))
    for i, name in enumerate(("before", "after")):
        valid = [pair[i] for pair in clear if "rejected" not in pair[i]]
        result[name] = dict(clean=sum(clean(pair[i]) for pair in rows),
                            rejected=sum("rejected" in pair[i] for pair in rows),
                            clear_rejected=len(clear)-len(valid),
                            clear_nonmanifold=sum(r["nonmanifold_vertices"] for r in valid),
                            clear_components_wrong=sum(r["pieces"] != r["reference_pieces"] for r in valid),
                            clear_wrong_pairs=sum(r["wrong_pairs"] for r in valid))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(json.loads(args.before.read_text()), json.loads(args.after.read_text()))))
