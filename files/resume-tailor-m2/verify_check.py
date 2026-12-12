"""Score a verifier model against the labeled claims in eval/claim_labels.csv. No API calls.

    python verify_check.py --model vectara/hallucination_evaluation_model
    python verify_check.py --model <id> --threshold 0.5 --summary-threshold 0.9

Bullets and summary sentences are scored separately. Without a threshold option, the
threshold is picked on the "tune" rows: the one that catches the most unsupported claims
while wrongly flagging at most 30% of supported ones. The reported numbers come from the
"held_out" rows, which share no job with the tune rows.
"""
import argparse
import csv
import math
import os

from llm import ROOT
from resume import load_data
from verify import summary_premise, support

MAX_WRONG = 0.30


def wilson(k, n, z=1.96):
    if not n:
        return "n/a"
    p = k / n
    mid = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return f"{100 * p:.0f}% ({k}/{n}, 95% CI {100 * max(0, mid - half):.0f}-{100 * min(1, mid + half):.0f}%)"


def pick_threshold(rows):
    sup = [r["score"] for r in rows if r["my_label"] == "supported"]
    uns = [r["score"] for r in rows if r["my_label"] == "unsupported"]
    best = (0.0, 0.0)
    for t in sorted({r["score"] for r in rows} | {1.0}):
        caught, wrong = sum(u < t for u in uns), sum(s < t for s in sup)
        if wrong <= MAX_WRONG * len(sup) and caught / len(uns) > best[1]:
            best = (t, caught / len(uns))
    return best[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default=os.path.join(ROOT, "eval", "claim_labels.csv"))
    ap.add_argument("--model", required=True)
    ap.add_argument("--threshold", type=float)
    ap.add_argument("--summary-threshold", type=float)
    args = ap.parse_args()

    with open(args.labels, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["my_label"]]
    premise = summary_premise(load_data())
    scores = support([(r["fact"] if r["kind"] == "bullet" else premise, r["claim"]) for r in rows], args.model)
    for r, s in zip(rows, scores):
        r["score"] = s

    print(f"Verifier: {args.model}")
    for kind, given in (("bullet", args.threshold), ("summary", args.summary_threshold)):
        tune = [r for r in rows if r["kind"] == kind and r["split"] == "tune"]
        held = [r for r in rows if r["kind"] == kind and r["split"] == "held_out"]
        t = given if given is not None else pick_threshold(tune)
        uns = [r for r in held if r["my_label"] == "unsupported"]
        sup = [r for r in held if r["my_label"] == "supported"]
        print(f"\n{kind}: threshold {t:.3f} ({'given' if given is not None else f'picked on {len(tune)} tune rows'}), "
              f"{len(held)} held-out rows")
        print(f"  unsupported caught:        {wilson(sum(r['score'] < t for r in uns), len(uns))}")
        print(f"  supported wrongly flagged: {wilson(sum(r['score'] < t for r in sup), len(sup))}")
        for r in uns:
            if r["score"] >= t:
                print(f"  missed  {r['score']:.2f} {r['id']} {r['source']}: {r['claim']}")
        for r in sup:
            if r["score"] < t:
                print(f"  flagged {r['score']:.2f} {r['id']} {r['source']}: {r['claim']}")


if __name__ == "__main__":
    main()
