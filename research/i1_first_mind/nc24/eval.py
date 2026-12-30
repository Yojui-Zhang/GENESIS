#!/usr/bin/env python3
"""NC24 frozen external scorer. No generation, label-to-query leakage or tuning."""
from prior import Prior

import csv
import hashlib
import json
import math
import sys
from collections import Counter

CLASSES = ("STATUS", "RECALL", "EXPLAIN")
FOUR = CLASSES + ("UNKNOWN",)
METHODS = ("B0", "B1", "B2", "B3", "B4")
NEGATIVES = {"denial": 6, "ambiguous": 4, "out_of_scope": 4}
MODEL_SHA = "f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b"
PACKET_FIELDS = (
    "packet_id", "owner", "private_sha", "model_sha", "phrase",
    "raw_op", "candidate", "score", "margin", "abstain",
)
FORWARD_COUNT = 88


def require(condition, message):
    if not condition:
        raise ValueError(message)


def emit(kind, **fields):
    print(json.dumps(dict(kind=kind, **fields), ensure_ascii=False, allow_nan=False, separators=(",", ":")), flush=True)


def canonical(phrase):
    """The NC21 fixed scalar filter; validation/diagnostic, no semantic rule."""
    require(type(phrase) is str and 0 < len(phrase.encode("utf-8")) <= 256, "phrase byte bound")
    out = []
    for ch in phrase:
        cp = ord(ch)
        require(cp >= 0x20 and not 0x7f <= cp <= 0x9f, "control in phrase")
        white = cp in (0x20, 0xa0, 0x1680, 0x2028, 0x2029, 0x202f, 0x205f, 0x3000) or 0x2000 <= cp <= 0x200a
        punct = (
            0x21 <= cp <= 0x2f or 0x3a <= cp <= 0x40 or 0x5b <= cp <= 0x60
            or 0x7b <= cp <= 0x7e or 0x2010 <= cp <= 0x201f
            or cp in (0x2022, 0x2026, 0x3001, 0x3002)
            or 0x3008 <= cp <= 0x3011 or 0x3014 <= cp <= 0x301f
            or 0xff01 <= cp <= 0xff0f or 0xff1a <= cp <= 0xff20
            or 0xff3b <= cp <= 0xff40 or 0xff5b <= cp <= 0xff65
        )
        if not white and not punct:
            out.append(ch)
    require(bool(out), "empty canonical expression")
    return "".join(out)


def tsv(path, header, size):
    rows = []
    with open(path, encoding="utf-8", errors="strict", newline="") as f:
        require(f.readline() == "\t".join(header) + "\n", "invalid frozen TSV header: " + path)
        for line in f:
            require(line.endswith("\n") and "\r" not in line and "\x00" not in line, "invalid line framing")
            cols = line[:-1].split("\t")
            require(len(cols) == len(header) and all(cols) and len(rows) < size, "invalid TSV row/count")
            rows.append(dict(zip(header, cols)))
    require(len(rows) == size, "frozen denominator mismatch: " + path)
    return rows


def inputs(dev_path, held_path, contrast_path):
    dev = tsv(dev_path, ("phrase", "op"), 12)
    require(Counter(x["op"] for x in dev) == dict.fromkeys(CLASSES, 4), "dev four examples per passive class")
    seen = set()

    def new_phrase(p):
        key = canonical(p)
        require(key not in seen, "canonical duplicate in frozen evaluation input")
        seen.add(key)

    for d in dev:
        new_phrase(d["phrase"])
    held = tsv(held_path, ("id", "phrase", "label", "category"), 38)
    npos = Counter()
    nneg = Counter()
    for index, row in enumerate(held, 1):
        require(row["id"] == f"H{index:02}", "held order")
        new_phrase(row["phrase"])
        label, category = row["label"], row["category"]
        if label in CLASSES:
            require(category == "positive", "positive category")
            npos[label] += 1
        else:
            require(label == "REJECT" and category in NEGATIVES, "negative label/category")
            nneg[category] += 1
    require(npos == dict.fromkeys(CLASSES, 8) and nneg == NEGATIVES, "fixed positive/negative denominator")
    contrast = tsv(contrast_path, ("id", "private_phrase", "op_a", "op_b", "paraphrase"), 6)
    for index, row in enumerate(contrast, 1):
        require(row["id"] == f"P{index:02}" and row["op_a"] in CLASSES and row["op_b"] in CLASSES and row["op_a"] != row["op_b"], "contrast identity/labels")
        new_phrase(row["private_phrase"])
        new_phrase(row["paraphrase"])
    return dev, held, contrast


def numeric(x):
    return type(x) in (float, int) and math.isfinite(x)


def baseline(path, dev, held):
    # This is already committed native output, never executes a baseline.
    rows = []
    with open(path, encoding="utf-8", errors="strict") as f:
        for line in f:
            require(len(rows) < 128, "baseline row cap")
            rows.append(json.loads(line))
    require(len(rows) == 128, "expected 12 train_sample + fit + 114 predictions + summary")
    for index, (d, observed) in enumerate(zip(dev, rows[:12]), 1):
        require(observed["kind"] == "train_sample" and observed["sample_order"] == index and observed["phrase"] == d["phrase"] and observed["op"] == d["op"], "native training provenance mismatch")
    fit = rows[12]
    require(fit["kind"] == "train" and fit["samples"] == 12 and fit["updates"] == 160 and fit["model_bytes"] == 6156 and fit["queries_not_open"] is True and fit["finite_weights"] is True, "missing actual native frozen fit")
    summary = rows[-1]
    require(summary["kind"] == "summary" and summary["training_fits"] == 1 and summary["predictions"] == 114 and summary["no_held_truth_input"] is True and summary["no_held_update"] is True, "native one actual fit summary")
    out = {}
    for index, row in enumerate(rows[13:-1]):
        h = held[index // 3]
        method = METHODS[index % 3]
        require(row["kind"] == "prediction" and row["id"] == h["id"] and row["phrase"] == h["phrase"] and row["method"] == method
                and row["nc21_method"] == (0, 3, 4)[index % 3], "prospective native prediction order")
        require(row["raw_op"] in FOUR and row["candidate"] in FOUR and type(row["abstain"]) is bool and row["abstain"] == (row["candidate"] == "UNKNOWN")
                and (row["abstain"] or row["candidate"] == row["raw_op"]), "native candidate state")
        require(type(row["scores"]) is list and len(row["scores"]) == 3 and all(numeric(v) and 0 <= v <= 1 for v in row["scores"])
                and numeric(row["lexical_jaccard"]) and 0 <= row["lexical_jaccard"] <= 1 and numeric(row["margin"]), "native score bounds")
        q = set(canonical(h["phrase"]))
        independent_overlap = max(len(q & set(canonical(d["phrase"]))) / len(q | set(canonical(d["phrase"]))) for d in dev)
        require(math.isclose(row["lexical_jaccard"], independent_overlap, rel_tol=0, abs_tol=1e-12)
                and row["overlap_group"] == ("low" if independent_overlap < .20 else "high"), "fixed Jaccard diagnostic")
        out[h["id"], method] = row
    return out, fit


def knowledge_sha(private):
    # Exact lawful current bindings, same admission order as native boundary.
    h = hashlib.sha256()
    for item in private:
        h.update(item["phrase"].encode("utf-8"))
        h.update(b"\x00")
        h.update(item["op"].encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


def validated_score(result):
    require(type(result) is dict, "invalid actual prior output")
    scores = result["scores"]
    require(type(scores) is list and len(scores) == 4 and all(numeric(v) and 0 <= v <= 1 for v in scores)
            and math.isclose(sum(scores), 1.0, rel_tol=0, abs_tol=1e-6), "selected-logit finite softmax")
    best = max(range(4), key=lambda k: scores[k])
    sorted_scores = sorted(scores, reverse=True)
    margin = sorted_scores[0] - sorted_scores[1]
    raw = FOUR[best]
    candidate = raw if raw != "UNKNOWN" and scores[best] >= .50 and margin >= .10 else "UNKNOWN"
    require(result["raw_op"] == raw and result["candidate"] == candidate and type(result["abstain"]) is bool
            and result["abstain"] == (candidate == "UNKNOWN")
            and numeric(result["score"]) and math.isclose(result["score"], scores[best], rel_tol=0, abs_tol=1e-12)
            and numeric(result["margin"]) and math.isclose(result["margin"], margin, rel_tol=0, abs_tol=1e-12),
            "actual prior output differs frozen class/acceptance contract")
    require(type(result["tokens"]) is int and 0 < result["tokens"] <= 512
            and type(result["cpu_ns"]) is int and result["cpu_ns"] >= 0
            and result["model_sha"] == MODEL_SHA, "actual prior metadata bounds/pin")
    return result


def actual_score(prior, phrase, private, owner, packet_id, method, kind, packet_file, **diagnostic):
    # Only the current lawful phrase and current private binding list are
    # passed into one forward. No label/category/ID/prediction/truth/score
    # enters the model call. Each call constructs a distinct list context.
    own = [dict(x) for x in private]
    digest = knowledge_sha(own)
    before = prior.forward_count
    result = validated_score(prior.score(phrase, own))
    require(prior.forward_count == before + 1 and prior.forward_count <= FORWARD_COUNT, "actual one forward accounting")
    # Raw true selected-token scores and all model fields precede the external
    # truth; packet is then written from this same returned output only.
    emit(kind, method=method, packet_id=packet_id, owner=owner, private_sha=digest,
         phrase=phrase, private_count=len(private), forward=prior.forward_count, result=result, **diagnostic)
    packet = dict(packet_id=packet_id, owner=owner, private_sha=digest, model_sha=MODEL_SHA, phrase=phrase,
                  raw_op=result["raw_op"], candidate=result["candidate"], score=repr(result["score"]),
                  margin=repr(result["margin"]), abstain="1" if result["abstain"] else "0")
    packet_file.write("\t".join(packet[k] for k in PACKET_FIELDS) + "\n")
    packet_file.flush()
    return result


def metrics(held, predictions, method, group, baseline_rows):
    chosen = [h for h in held if group == "all" or baseline_rows[h["id"], "B0"]["overlap_group"] == group]
    per_class = {c: Counter() for c in CLASSES}
    per_negative = {c: Counter() for c in NEGATIVES}
    count = Counter()
    for h in chosen:
        p = predictions[h["id"], method]
        label, candidate, raw = h["label"], p["candidate"], p["raw_op"]
        accept = candidate in CLASSES
        count["accepted"] += accept
        count["abstain"] += not accept
        if label in CLASSES:
            count["positive"] += 1
            per_class[label]["support"] += 1
            count["raw_positive_class"] += raw in CLASSES
            count["raw_top1_correct"] += raw == label
            per_class[label]["raw_correct"] += raw == label
            count["accepted_positive"] += accept
            per_class[label]["coverage"] += accept
            if candidate == label:
                count["accepted_correct"] += 1
                per_class[label]["tp"] += 1
            else:
                per_class[label]["fn"] += 1
                if accept:
                    count["wrong_accepted_positive"] += 1
                    per_class[candidate]["fp_positive"] += 1
        else:
            count["negative"] += 1
            per_negative[h["category"]]["support"] += 1
            per_negative[h["category"]]["accepted"] += accept
            if accept:
                count["negative_accepted"] += 1
                per_class[candidate]["fp_negative"] += 1
    classes = {}
    for c, x in per_class.items():
        tp, fp, fn = x["tp"], x["fp_positive"] + x["fp_negative"], x["fn"]
        den = 2 * tp + fp + fn
        classes[c] = {**{k: x[k] for k in ("support", "raw_correct", "coverage", "tp", "fp_positive", "fp_negative", "fn")},
                      "f1": 2 * tp / den if den else 0.0}
    macro = sum(x["f1"] for x in classes.values()) / 3
    result = dict(method=method, group=group, items=len(chosen), macro_f1=macro, per_class=classes,
                  per_negative={k: {"support": v["support"], "accepted": v["accepted"]} for k, v in per_negative.items()})
    result.update({k: count[k] for k in ("positive", "negative", "raw_positive_class", "raw_top1_correct", "accepted", "accepted_positive",
                                        "accepted_correct", "wrong_accepted_positive", "negative_accepted", "abstain")})
    result["candidate_coverage"] = count["accepted"] / len(chosen) if chosen else 0.0
    result["positive_coverage"] = count["accepted_positive"] / count["positive"] if count["positive"] else 0.0
    return result


def main(args):
    require(len(args) == 6, "usage: eval.py dev.tsv held.tsv contrast.tsv baseline.stdout packets.tsv")
    dev, held, contrasts = inputs(args[1], args[2], args[3])
    native, fit = baseline(args[4], dev, held)
    emit("native_fit_custody", fit=fit, prospective_rows=114)
    predictions = dict(native)
    pair_results = []
    # Exclusive file creation preserves partial results if a formal failure
    # occurs, never overwrites a prior packet collection or reruns a forward.
    with open(args[5], "x", encoding="utf-8", errors="strict", newline="") as packet:
        packet.write("\t".join(PACKET_FIELDS) + "\n")
        packet.flush()
        prior = Prior()
        require(prior.forward_count == 0, "formal instance must have no prior scoring")
        emit("prior_metadata", metadata=prior.metadata(), forward_count=prior.forward_count)
        for h in held:
            # B0/B1/B2 rows already committed by native before evaluator truth.
            key, phrase = h["id"], h["phrase"]
            jaccard = native[key, "B0"]["lexical_jaccard"]
            for method, owner, private in (("B3", "B", []), ("B4", "A", dev)):
                predictions[key, method] = actual_score(prior, phrase, private, owner, key + "-" + method, method,
                                                        "prediction", packet, id=key, lexical_jaccard=jaccard,
                                                        overlap_group="low" if jaccard < .20 else "high")
            emit("item_truth", id=key, label_external=h["label"], category=h["category"], lexical_jaccard=jaccard)
        for h in contrasts:
            key, phrase = h["id"], h["paraphrase"]
            sides = {}
            for owner, op in (("A", h["op_a"]), ("B", h["op_b"])):
                private = [{"phrase": h["private_phrase"], "op": op}]
                sides[owner] = actual_score(prior, phrase, private, owner, key + "-" + owner, "private_contrast",
                                            "contrast_prediction", packet, id=key)
            a, b = sides["A"], sides["B"]
            expected_a, expected_b = h["op_a"], h["op_b"]
            outcome = dict(id=key, private_phrase_external=h["private_phrase"], paraphrase=phrase,
                           expected_a=expected_a, expected_b=expected_b, raw_a=a["raw_op"], raw_b=b["raw_op"],
                           candidate_a=a["candidate"], candidate_b=b["candidate"],
                           raw_both_correct=a["raw_op"] == expected_a and b["raw_op"] == expected_b,
                           both_correct=a["candidate"] == expected_a and b["candidate"] == expected_b,
                           accepted_own_a=a["candidate"] == expected_a, accepted_own_b=b["candidate"] == expected_b,
                           accepted_other_label_a=a["candidate"] == expected_b, accepted_other_label_b=b["candidate"] == expected_a,
                           abstain_a=a["abstain"], abstain_b=b["abstain"], candidates_differ=a["candidate"] != b["candidate"])
            pair_results.append(outcome)
            emit("contrast_truth", **outcome)
        require(prior.forward_count == FORWARD_COUNT, "fixed actual forward denominator")
        emit("forward_summary", actual_forwards=prior.forward_count, held_forwards=76, contrast_forwards=12,
             public_contrast_forwards=0, packet_rows=88)
    # Scoring from immutable actual outputs and external labels only; no
    # predictions after any metrics or gates are computed.
    whole = {}
    for method in METHODS:
        for group in ("all", "low", "high"):
            m = metrics(held, predictions, method, group, native)
            emit("metrics", **m)
            if group == "all":
                whole[method] = m
    pair_fields = ("raw_both_correct", "both_correct", "accepted_own_a", "accepted_own_b",
                   "accepted_other_label_a", "accepted_other_label_b", "abstain_a", "abstain_b", "candidates_differ")
    emit("contrast_summary", pairs=len(pair_results), sides=12,
         **{k: sum(r[k] for r in pair_results) for k in pair_fields},
         interpretation="matching other side's label is an incorrect outcome, not evidence that its private input was read")
    best_baseline = max(whole[m]["macro_f1"] for m in METHODS[:3])
    gates = {}
    for method in METHODS[3:]:
        m = whole[method]
        clauses = dict(macro_f1_improvement=m["macro_f1"] >= best_baseline + .10,
                       accepted_correct_at_least_16=m["accepted_correct"] >= 16,
                       zero_denial_accepted=m["per_negative"]["denial"]["accepted"] == 0,
                       negative_accepted_at_most_one=m["negative_accepted"] <= 1)
        # This gate is numerical research evidence only. Packet/owner/digest
        # authority and actual cross-private isolation are separately audited
        # at the native boundary; prediction similarity is not privacy proof.
        gates[method] = dict(**clauses, numerical_pass=all(clauses.values()))
    emit("research_gate", best_nonpretrained_macro_f1=best_baseline,
         b3_minus_b1_macro_f1=whole["B3"]["macro_f1"]-whole["B1"]["macro_f1"],
         b4_minus_b3_macro_f1=whole["B4"]["macro_f1"]-whole["B3"]["macro_f1"],
         b3_minus_b1_accepted_correct=whole["B3"]["accepted_correct"]-whole["B1"]["accepted_correct"],
         b4_minus_b3_accepted_correct=whole["B4"]["accepted_correct"]-whole["B3"]["accepted_correct"],
         numerical_gates=gates, authority_and_private_isolation="SEPARATE_NATIVE_BOUNDARY",
         held_count=38, positive=24, negative=14, candidate_not_execution=True, no_held_update=True,
         no_runtime_promotion=True)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except Exception as exc:
        print(str(exc), file=sys.stderr, flush=True)
        sys.exit(1)
