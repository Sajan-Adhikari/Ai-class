"""Compare the AI judge's faithfulness verdicts with your own on a few full resumes.

1. Run the eval with the judge on, then build a sheet:
   python make_scoring_sheet.py --results results/full_<...>_run1.jsonl --tag full --n 10
2. Fill eval/human_scores_full.csv: id, my_faithful (yes/no), notes.
3. python judge_check.py --results results/full_<...>_run1.jsonl --human eval/human_scores_full.csv

Only faithfulness is compared: the judge's "usable" verdict is not scored for full resumes.
"""
import argparse
import csv
import json
import os

from llm import ROOT


def yes(text):
    return text.strip().lower() in ("yes", "y", "true", "1")


def load_pairs(results_path, human_path):
    """[{id, me_faithful, judge_faithful}] for ids judged by both."""
    with open(results_path, encoding="utf-8") as f:
        judged = {item["id"]: item["judge"] for item in map(json.loads, f)
                  if item["judge"].get("faithful") is not None}
    with open(human_path, encoding="utf-8") as f:
        return [{"id": h["id"],
                 "me_faithful": yes(h["my_faithful"]), "judge_faithful": judged[h["id"]]["faithful"]}
                for h in csv.DictReader(f) if h["id"] in judged and h["my_faithful"].strip()]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--results", required=True, help="a results/..._runN.jsonl file")
    p.add_argument("--human", default=os.path.join(ROOT, "eval", "human_scores_full.csv"))
    args = p.parse_args()

    rows = load_pairs(args.results, args.human)
    if not rows:
        raise SystemExit(f"No overlapping scored examples. Fill {args.human} with ids from the results file.")

    print(f"{'id':<6}{'me: faithful':<14}{'judge':<8}")
    for r in rows:
        print(f"{r['id']:<6}{str(r['me_faithful']):<14}{str(r['judge_faithful']):<8}")

    n = len(rows)
    agree = sum(r["me_faithful"] == r["judge_faithful"] for r in rows)
    print(f"{'Faithfulness agreement:':<26}{100 * agree / n:.0f}%  ({agree}/{n})")
    print(f"{'Examples compared:':<26}{n}")


if __name__ == "__main__":
    main()
