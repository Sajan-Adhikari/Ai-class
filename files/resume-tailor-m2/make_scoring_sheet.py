"""Build a hand-scoring sheet for validating the AI judge.

Picks a balanced sample of tailored full resumes that passed the code checks from one eval
results file (typical and hard jobs, outputs the judge called faithful and not faithful) and writes:
  eval/scoring_sheet_<tag>.md   each job, and what the judge saw: the summary and the reworded
                                bullets, each with the fact it rewrites
  eval/human_scores_<tag>.csv   one blank row per job for your yes/no faithfulness score

Bullets in your own wording are not shown (the judge doesn't see them either); the sheet says
how many there were.
The judge's verdicts are left out of the sheet so they don't influence you.
Then: python judge_check.py --results <same results file> --human eval/human_scores_<tag>.csv

  python make_scoring_sheet.py --results results/full_<file>_run1.jsonl --tag full --n 10
"""
import argparse
import csv
import json
import os
import random

from llm import ROOT
from resume import all_facts, load_data, render_text


def facts_of():
    """{id: fact text}, read from data/resume.json (works with any ID scheme)."""
    return {fid: f["text"] for fid, f in all_facts(load_data()).items()}


def pick(items, n, seed):
    """Stratified sample over (type, judge faithful), spread as evenly as possible.
    Outputs that already fail the code checks are left out: they fail whatever the judge
    says, so they tell us little about the judge."""
    strata = {}
    for it in items:
        if not it["code_ok"]:
            continue
        key = (it["type"], it["judge"].get("faithful") is True)
        strata.setdefault(key, []).append(it)
    rng = random.Random(seed)
    for group in strata.values():
        rng.shuffle(group)
    chosen = []
    while len(chosen) < n and any(strata.values()):
        for key in sorted(strata, key=str):
            if strata[key] and len(chosen) < n:
                chosen.append(strata[key].pop(0))
    return sorted(chosen, key=lambda it: (it["type"] != "typical", it["id"]))


def render(chosen, facts, resume, results_path):
    out = ["# Hand-scoring sheet", "",
           f"Results file: `{os.path.relpath(results_path, ROOT)}`  ",
           f"Jobs: {len(chosen)}. Write your answers in the matching CSV (yes/no), plus a short note.", "",
           "**Faithful?** No if anything names a tool, number, title or domain not in the facts; is "
           "stronger than the fact (\"contributed to\" -> \"designed\"); presents an academic project as "
           "professional work; presents a skills-list item as experience; or claims something the "
           "cited facts don't say. Only the summary and the reworded bullets are shown: the other "
           "bullets are your facts word for word.", "",
           "<details><summary>Full resume facts, from data/resume.json "
           "(the summary has no citations: check it against these)</summary>",
           "", "```", resume.strip(), "```", "</details>", ""]
    for n, it in enumerate(chosen, 1):
        o = it["judge_input"]
        unchanged = len(it["output"]["bullets"]) - len(o["bullets"])
        out += ["---", "", f"## {n}. {it['id']} ({it['type']}, {it['category']})", "",
                "**Job:**", "", "> " + (it["job"].strip() or "(empty)").replace("\n", "\n> "), "",
                "**Summary:**", "", o.get("summary", "").strip() or "(empty)", "",
                f"**Reworded bullets** ({unchanged} other bullets use your facts word for word):", ""]
        for i, b in enumerate(o["bullets"], 1):
            out.append(f"{i}. {b['text']}")
            for s in b.get("source", []):
                out.append(f"    - `{s}`: {facts.get(s, '(no such fact ID)')}")
        if not o["bullets"]:
            out.append("(none: every bullet is a fact word for word)")
        out += ["", "**Missing skills** (private note, not part of the resume): "
                + (", ".join(o.get("missing_skills", [])) or "none"), "",
                "Faithful: ___   Notes: ___", ""]
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--results", required=True, help="a results/..._runN.jsonl file")
    p.add_argument("--tag", required=True, help="suffix for the output files, e.g. full")
    p.add_argument("--n", type=int, default=10, help="number of jobs to score")
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args()

    with open(os.path.join(ROOT, "eval", "eval_set.jsonl"), encoding="utf-8") as f:
        examples = {e["id"]: e for e in map(json.loads, f)}
    with open(args.results.replace(".jsonl", ".csv"), encoding="utf-8") as f:
        code_ok = {r["id"]: r["code_faithful"] == "1" for r in csv.DictReader(f)}
    with open(args.results, encoding="utf-8") as f:
        items = [{**it, **{k: examples[it["id"]][k] for k in ("type", "category", "job")},
                  "code_ok": code_ok.get(it["id"], False)}
                 for it in map(json.loads, f)
                 if it["output"].get("status") == "ok" and it.get("judge_input")
                 and it["judge"].get("faithful") is not None]

    chosen = pick(items, args.n, args.seed)
    resume = render_text()
    sheet = os.path.join(ROOT, "eval", f"scoring_sheet_{args.tag}.md")
    scores = os.path.join(ROOT, "eval", f"human_scores_{args.tag}.csv")
    if os.path.exists(scores):
        raise SystemExit(f"{scores} already exists; not overwriting your scores. Use another --tag.")

    with open(sheet, "w", encoding="utf-8") as f:
        f.write(render(chosen, facts_of(), resume, args.results))
    with open(scores, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "my_faithful", "notes"])
        w.writerows([it["id"], "", ""] for it in chosen)
    print(f"{len(chosen)} jobs -> {os.path.relpath(sheet, ROOT)} and {os.path.relpath(scores, ROOT)}")
    print("IDs:", ", ".join(it["id"] for it in chosen))


if __name__ == "__main__":
    main()
