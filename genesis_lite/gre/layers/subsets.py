"""Predeclared 3-D quality filter and category-count matched random control."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path

from .forms import records
from ..data import digest


def selection(root: Path, audit: Path, variant: str) -> list[int]:
    """Select only in train. The validation population is identical between runs."""
    if variant not in ("clean", "matched"):
        raise ValueError("expected clean or matched")
    source = records(root, "train")
    report = json.loads(audit.read_text())
    if report["format"] != "form-reference-v1" or report["data"] != digest(root/"manifest.json"):
        raise ValueError("incorrect training audit")
    checks = {item["id"]: item for item in report["cases"] if item["split"] == "train"}
    if set(checks) != {row["source"]["id"] for row in source}:
        raise ValueError("incomplete training audit")
    groups: dict[str, list[int]] = {}
    counts: Counter[str] = Counter()
    clean = []
    for i, row in enumerate(source):
        s = row["source"]
        r = checks[s["id"]]
        if s["sha256"] != r["source"] or r["label"] != s["object"] or not isinstance(r["valid"], bool):
            raise ValueError("unmatched source")
        groups.setdefault(r["label"], []).append(i)
        if r["valid"]:
            if r["intersection_pairs"] or r["nonmanifold_vertices"] or not r["watertight"]:
                raise ValueError("inconsistent quality label")
            clean.append(i)
            counts[r["label"]] += 1
    if set(groups) != set(counts):
        raise ValueError("missing represented categories")
    if variant == "clean":
        return clean

    def rank(i: int) -> bytes:
        return hashlib.sha256(("20261216:" + source[i]["source"]["id"]).encode()).digest()

    return sorted(i for k, group in groups.items() for i in sorted(group, key=rank)[:counts[k]])
