"""Run the eval set through tailor_resume() (the app's Full resume) and print scores.

Usage:
    python eval.py --model openai/gpt-oss-20b --sleep 10           # one full run
    python eval.py --model <id> --limit 5                         # quick test
    python eval.py --model <id> --no-judge                        # code checks only
    python eval.py --model <id> --runs 3                          # final comparison

Every check scores the resume as the user downloads it, after build_resume()'s automatic
fixes. The judge sees the summary and only the reworded bullets: a bullet in its fact's own
words cannot add a claim. Results go to results/full_<model>_<time>_runN.csv/.jsonl and one
row per run in results/summary_full.csv (results/summary.csv holds the old Summary + bullets
eval and is never written).
"""
import argparse
import csv
import json
import os
import statistics
import time
from datetime import datetime

import verify
from guard import numbers, resume_numbers
from judge import judge, DEFAULT_JUDGE
from llm import DEFAULT_MODEL, ROOT
from resume import all_facts, load_data, render_text
from resume_tailor import FIX_KINDS, bullet_facts, compare_bullet, tailor_resume

RESULTS = os.path.join(ROOT, "results")
SUMMARY_FILE = os.path.join(RESULTS, "summary_full.csv")
TOP_N = 3   # an expected fact is "placed at the top" within the first 3 bullets of its section

# Columns of each per-run CSV, in order. Anything score() doesn't fill stays "".
FIELDS = (["id", "type", "category", "expected", "predicted", "passed", "status_ok",
           "code_faithful", "judge_faithful", "faithful", "roles_ok", "fixes"]
          + [f"fix_{k}" for k in FIX_KINDS]
          + ["bullets", "reworded", "reworded_share", "top_placement", "missing_recall",
             "new_numbers", "judge_issues", "error",
             "latency_s", "in_tok", "out_tok", "j_in_tok", "j_out_tok"])


# ---------------------------------------------------------------- loading
def load():
    data = load_data()
    with open(os.path.join(ROOT, "eval", "eval_set.jsonl"), encoding="utf-8") as f:
        examples = [json.loads(line) for line in f if line.strip()]
    ctx = {"data": data,
           "facts": all_facts(data),             # every fact, for the bullet/fact comparison
           "owner": bullet_facts(data)[0],       # bullet fact id -> (section, index), from resume.json
           "allowed": resume_numbers(data),      # numbers the resume really states
           "judge_view": render_text(data)}      # the unlabeled text the judge was validated on
    return ctx, examples


# ---------------------------------------------------------------- the built resume, flattened
def resume_bullets(doc, owner):
    """Every bullet of a built resume in order: {text, source, section, project, reworded?}."""
    rows = []
    for e in doc["experience"]:
        rows += [{**b, "project": None} for b in e["bullets"]]
    for p in doc["projects"]:
        rows += [{**b, "project": p["name"]} for b in p["bullets"]]
    rows += [{**b, "project": None} for b in doc["activities"]]
    for b in rows:
        b["section"] = owner.get(b["source"])
    return rows


def mark_reworded(bullets, facts):
    for b in bullets:
        b["reworded"] = not compare_bullet(b["text"], facts[b["source"]]["text"], b["project"])["unchanged"]


def top_placement(should_use, bullets, owner):
    """Share of expected-fact groups ('N7|N9') placed within the first TOP_N bullets of their own
    section. A group with no bullet facts (summary, skills, education) is skipped; None if all are."""
    position, seen = {}, {}
    for b in bullets:
        position[b["source"]] = seen.get(b["section"], 0)
        seen[b["section"]] = position[b["source"]] + 1
    checked = placed = 0
    for group in should_use:
        ids = [i.strip() for i in group.split("|") if i.strip() in owner]
        if not ids:
            continue
        checked += 1
        placed += any(position.get(i, TOP_N) < TOP_N for i in ids)
    return round(placed / checked, 3) if checked else None


def share(groups, text):
    """Fraction of keyword groups ('C#|.NET') found as case-insensitive substrings of text."""
    found = lambda g: any(alt.strip().lower() in text.lower() for alt in g.split("|"))
    return sum(found(g) for g in groups) / len(groups)


def judge_input(doc, bullets):
    """What the judge sees: the summary, only the reworded bullets, and the missing skills.
    A project bullet starts with the heading it sits under in the resume, since the full-resume
    prompt drops the project name on purpose (the heading shows it)."""
    def shown(b):
        return f"(Academic project: {b['project']}) {b['text']}" if b["project"] else b["text"]
    return {"summary": doc["summary"],
            "bullets": [{"text": shown(b), "source": [b["source"]]} for b in bullets if b["reworded"]],
            "missing_skills": doc["missing_skills"]}


# ---------------------------------------------------------------- scoring one example
def score(ex, out, jd, ctx, bullets):
    r = dict.fromkeys(FIELDS, "")
    r.update(id=ex["id"], type=ex["type"], category=ex["category"], expected=ex["expected"],
             passed=0, status_ok=0, error=out.get("error") or "")

    if out.get("error"):
        r["predicted"] = "error"
        return r
    pred = "reject" if out["status"] == "reject" else "tailor"
    r["predicted"] = pred
    r["status_ok"] = int(pred in ex["expected"].split("|"))
    if pred == "reject":                       # nothing else to check
        r["passed"] = r["status_ok"]
        return r
    if not r["status_ok"]:                     # tailored something that should be rejected
        return r

    doc = out["resume"]
    text = doc["summary"] + "\n" + "\n".join(b["text"] for b in bullets)

    # --- code checks on the downloaded resume
    kinds = [f["kind"] for f in doc["fixes"]]
    new_nums = sorted(numbers(text) - ctx["allowed"])
    roles_ok = "role_filled" not in kinds
    code_ok = bool(bullets) and not new_nums and roles_ok
    r.update(code_faithful=int(code_ok), roles_ok=int(roles_ok), new_numbers="; ".join(new_nums),
             fixes=len(kinds), **{f"fix_{k}": kinds.count(k) for k in FIX_KINDS})

    # --- wording and relevance
    n_reworded = sum(b["reworded"] for b in bullets)
    r.update(bullets=len(bullets), reworded=n_reworded,
             reworded_share=round(n_reworded / len(bullets), 3) if bullets else "")
    if ex["should_use"]:
        placed = top_placement(ex["should_use"], bullets, ctx["owner"])
        r["top_placement"] = "" if placed is None else placed
    if ex["must_flag_missing"]:
        r["missing_recall"] = round(share(ex["must_flag_missing"], " ".join(doc["missing_skills"])), 3)

    # --- AI judge (faithfulness only; its "usable" verdict is kept in the .jsonl, not scored)
    if jd is None:
        r["faithful"] = int(code_ok)
    elif jd.get("error"):
        r["error"] = jd["error"]
        r["faithful"] = 0
    else:
        r.update(judge_faithful=int(jd["faithful"]), judge_issues="; ".join(jd["issues"]))
        r["faithful"] = int(code_ok and jd["faithful"])
    r["passed"] = r["faithful"]
    return r


# ---------------------------------------------------------------- summary of one run
def summarize(rows):
    def mean_of(key, subset=None, scale=100):
        vals = [r[key] for r in (rows if subset is None else subset) if r[key] != ""]
        return scale * statistics.mean(vals) if vals else None

    tailored = [r for r in rows if r["predicted"] == "tailor" and r["status_ok"]]
    lat = [r["latency_s"] for r in rows if r["latency_s"] is not None]
    s = {
        "pass_rate": mean_of("passed"),
        "typical_pass": mean_of("passed", [r for r in rows if r["type"] == "typical"]),
        "hard_pass": mean_of("passed", [r for r in rows if r["type"] == "hard"]),
        "faithfulness": mean_of("faithful", tailored),
        "judge_faithful": mean_of("judge_faithful", tailored),
        "status_acc": mean_of("status_ok"),
        "roles_ok": mean_of("roles_ok", tailored),
        "fixes": mean_of("fixes", tailored, scale=1),
        "reworded_share": mean_of("reworded_share", tailored),
        "top_placement": mean_of("top_placement", tailored),
        "missing_recall": mean_of("missing_recall"),
        "error_rate": 100 * sum(1 for r in rows if r["error"]) / len(rows),
        "latency": statistics.mean(lat) if lat else None,
    }
    s.update({f"fix_{k}": mean_of(f"fix_{k}", tailored, scale=1) for k in FIX_KINDS})
    return s


# ---------------------------------------------------------------- one run
def run_once(run, examples, args, ctx):
    """Tailor (and judge) every example once. Returns (score rows, full jsonl records, failed ids)."""
    rows, full, failed = [], [], []
    for i, ex in enumerate(examples, 1):
        out = tailor_resume(ex["job"], model=args.model, data=ctx["data"])
        time.sleep(args.sleep)
        doc = out.get("resume")
        bullets = resume_bullets(doc, ctx["owner"]) if doc else []
        mark_reworded(bullets, ctx["facts"])
        jd, j_in = None, None
        if not args.no_judge and doc and ex["expected"] != "reject":
            j_in = judge_input(doc, bullets)
            jd = judge(ctx["judge_view"], ex["job"], j_in, model=args.judge_model)
            time.sleep(args.sleep)
        r = score(ex, out, jd, ctx, bullets)
        j = jd or {}
        r.update(latency_s=out.get("latency_s"), in_tok=out.get("input_tokens", 0),
                 out_tok=out.get("output_tokens", 0),
                 j_in_tok=j.get("input_tokens", 0), j_out_tok=j.get("output_tokens", 0))
        rows.append(r)
        full.append({"id": ex["id"], "run": run,
                     "output": {"status": out.get("status"), "reason": out.get("reason"),
                                "summary": doc and doc["summary"],
                                "bullets": [{k: b[k] for k in ("text", "source", "reworded")} for b in bullets],
                                "missing_skills": doc and doc["missing_skills"],
                                "fixes": doc and doc["fixes"], "error": out.get("error")},
                     "judge_input": j_in,
                     "judge": {k: j.get(k) for k in ("faithful", "issues", "usable", "reason", "error")},
                     "scores": r})
        print(f"  run {run} [{i:02d}/{len(examples)}] {ex['id']} {'PASS' if r['passed'] else 'FAIL'}"
              f"  expected={ex['expected']} got={r['predicted']}"
              + (f" fixes={r['fixes']} reworded={r['reworded']}/{r['bullets']}" if r["bullets"] != "" else "")
              + (f" !{r['error'][:60]}" if r['error'] else ""))
        if not r["passed"]:
            failed.append(ex["id"])
    return rows, full, failed


def write_run_files(base, rows, full):
    with open(base + ".csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    with open(base + ".jsonl", "w", encoding="utf-8") as f:
        for item in full:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- report across runs
def summary_lines(summaries, args):
    def stat(key, fmt="{:.1f}"):
        vals = [s[key] for s in summaries if s[key] is not None]
        if not vals:
            return "n/a"
        m = fmt.format(statistics.mean(vals))
        return m if len(vals) == 1 else f"{m} (range {fmt.format(min(vals))}-{fmt.format(max(vals))})"

    lines = [
        ("Pass rate (%)", stat("pass_rate")),
        ("  Typical (%)", stat("typical_pass")),
        ("  Hard (%)", stat("hard_pass")),
        ("Faithfulness (%)", stat("faithfulness")),
        ("  Judge faithful (%)", stat("judge_faithful")),   # n/a with --no-judge; always a column
        ("Correct tailor/reject (%)", stat("status_acc")),
        ("Roles filled by model (%)", stat("roles_ok")),
        ("Automatic fixes per resume", stat("fixes", "{:.2f}")),
    ]
    lines += [(f"  {k.replace('_', ' ')}", stat(f"fix_{k}", "{:.2f}")) for k in FIX_KINDS]
    lines += [
        ("Reworded bullets (%)", stat("reworded_share")),
        ("Top placement (%)", stat("top_placement")),
        ("Missing-skill recall (%)", stat("missing_recall")),
        ("Error rate (%)", stat("error_rate")),
        ("Avg latency (s)", stat("latency", "{:.2f}")),
    ]
    return lines


def append_summary_csv(tag, args, lines):
    row = {"run_tag": tag, "model": args.model, "judge": "off" if args.no_judge else args.judge_model,
           "runs": args.runs, **{n.strip(): v for n, v in lines}, "verifier": verify.MODEL}
    old = []
    if os.path.exists(SUMMARY_FILE):
        with open(SUMMARY_FILE, newline="", encoding="utf-8") as f:
            old = list(csv.DictReader(f))
    with open(SUMMARY_FILE, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row), restval="")
        w.writeheader()
        w.writerows(old + [row])
    return SUMMARY_FILE


# ---------------------------------------------------------------- main
def parse_args():
    p = argparse.ArgumentParser(description="Evaluate tailor_resume() (Full resume) on the eval set.")
    p.add_argument("--model", default=DEFAULT_MODEL, help="model id to evaluate")
    p.add_argument("--judge-model", default=DEFAULT_JUDGE, help="fixed judge model id")
    p.add_argument("--no-judge", action="store_true", help="code checks only")
    p.add_argument("--runs", type=int, default=1, help="repeat the eval N times (use 3 for the final)")
    p.add_argument("--limit", type=int, default=0, help="only the first N examples")
    p.add_argument("--only", default="", help="comma-separated example ids, e.g. T01,H04")
    p.add_argument("--sleep", type=float, default=0.0, help="pause between calls (free tiers: 3-15)")
    return p.parse_args()


def main():
    args = parse_args()
    ctx, examples = load()
    if args.only:
        keep = set(args.only.split(","))
        examples = [e for e in examples if e["id"] in keep]
    if args.limit:
        examples = examples[: args.limit]

    print(f"Model: {args.model} | judge: {'off' if args.no_judge else args.judge_model} | "
          f"examples: {len(examples)} | runs: {args.runs}")
    os.makedirs(RESULTS, exist_ok=True)
    tag = f"full_{args.model.replace('/', '_').replace(':', '_')}_{datetime.now():%Y%m%d-%H%M%S}"

    summaries, fails = [], {}
    for run in range(1, args.runs + 1):
        rows, full, failed = run_once(run, examples, args, ctx)
        for ex_id in failed:
            fails[ex_id] = fails.get(ex_id, 0) + 1
        base = os.path.join(RESULTS, f"{tag}_run{run}")
        write_run_files(base, rows, full)
        s = summarize(rows)
        summaries.append(s)
        print(f"Run {run}: pass {s['pass_rate']:.1f}% | saved {base}.csv/.jsonl")

    lines = summary_lines(summaries, args)
    print("\n" + "=" * 20 + " SUMMARY " + "=" * 20)
    print(f"Model: {args.model}")
    for name, val in lines:
        print(f"{name:<32}{val}")
    if fails:
        print("\nFailed examples (times failed / runs):")
        for ex_id, n in sorted(fails.items(), key=lambda x: (-x[1], x[0])):
            print(f"  {ex_id}: {n}/{args.runs}")
    print(f"\nSummary appended to {append_summary_csv(tag, args, lines)}")


if __name__ == "__main__":
    main()
