"""Summarize audited predictions without using offline labels for selection."""
import json
import sys
from pathlib import Path


def summarize(report: dict) -> dict:
    if not report.get("audit"):
        raise ValueError("run benchmark-ranked --audit first")
    rows = [r for r in report["rows"] if r["method"] == "ranked"]
    budget = max(r["iterations"] for r in rows)
    rows = [r for r in rows if r["iterations"] == budget]
    missed, regressions = [], []
    rounds = 0
    for row in rows:
        case = [row["id"], row["seed"]]
        if row["fscore_gain"] < 0:
            regressions.append(case)
        for step in row["history"][1:]:
            if step["accepted"] or step["iteration"] != 2:
                continue
            rounds += 1
            for candidate in step["candidates"]:
                score = candidate.get("offline")
                if not score or not score["valid"] or not row["valid"]:
                    continue
                gain = score["surface_fscore"] - row["surface_fscore"]
                if gain > .005:
                    missed.append(dict(case=case, candidate=candidate["candidate"],
                                       fscore_gain=gain, utility_gain=score["true_utility"]-row["true_utility"]))
    return dict(method=report["ranker"], steps=report["steps"], budget=budget,
                unique_conditions=report["unique_conditions"], pairs=len(rows),
                unique_fields=len({r["field_hash"] for r in rows}),
                summary=report["summary"], fscore_regressions=regressions,
                second_round_rejected_cases=rounds,
                missed_fscore_cases=len({tuple(r["case"]) for r in missed}),
                missed_fscore_candidates=missed)


if __name__ == "__main__":
    print(json.dumps(summarize(json.loads(Path(sys.argv[1]).read_text())),indent=2))
