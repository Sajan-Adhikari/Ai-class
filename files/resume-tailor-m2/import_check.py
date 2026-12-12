"""Round-trip check for the resume import: import the owner's resume file and compare it with
data/resume.json. One model call, no judge.

    python import_check.py --file ~/Desktop/my_resume.docx

Reports the share of bullet and skills facts recovered word for word, the share of those placed
in the right section and role, label agreement (role type, list_only) and the number of
unplaced lines, then lists every mismatch. resume.json was written by hand, so a mismatch can be
an import error or a place where the file simply says it differently: read each one.
"""
import argparse
import difflib
import os
import re

from resume import load_data
from resume_import import build_data, place, prepare, read_file
from resume_tailor import _original


def norm(text):
    return re.sub(r"\s+", " ", text.replace("–", "-").replace("—", "-").lower()).strip(" .")


def owned_facts(data):
    """[(normalized text, section, role or project name, list_only, original text)] for bullet and skills facts."""
    rows = [(norm(f["text"]), "skills", "", bool(f.get("list_only")), f["text"]) for f in data["skills"]]
    for e in data["experience"]:
        rows += [(norm(f["text"]), "experience", norm(e["position"]), bool(f.get("list_only")), f["text"]) for f in e["facts"]]
    for p in data["projects"]:
        rows += [(norm(_original(f, p["name"])), "projects", norm(p["name"]), False, f["text"]) for f in p["facts"]]
    rows += [(norm(f["text"]), "activities", "", False, f["text"]) for f in data.get("activities", [])]
    return rows


def same_owner(a, b):
    return a == b or (a and b and (a in b or b in a))


def pct(k, n):
    return f"{100 * k / n:.0f}% ({k}/{n})" if n else "n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--model")
    args = ap.parse_args()

    path = os.path.expanduser(args.file)
    with open(path, "rb") as f:
        lines, contact, problem = prepare(read_file(path, f.read()))
    if problem:
        raise SystemExit(problem)
    meta, placement = place(lines, args.model)
    if meta["error"]:
        raise SystemExit(meta["error"])
    imported, review = build_data(lines, placement, contact)

    ref, got = owned_facts(load_data()), owned_facts(imported)
    by_text = {g[0]: g for g in got}
    found = [(r, by_text[r[0]]) for r in ref if r[0] in by_text]
    placed = [(r, g) for r, g in found if r[1] == g[1] and same_owner(r[2], g[2])]
    list_pairs = [(r, g) for r, g in found if r[3] != g[3]]

    ref_roles = {norm(e["position"]): e["type"] for e in load_data()["experience"]}
    role_pairs = [(pos, t, e["type"]) for e in imported["experience"] for pos, t in ref_roles.items()
                  if same_owner(pos, norm(e["position"]))]
    labels_ok = sum(t == u for _, t, u in role_pairs) + len(found) - len(list_pairs)

    print(f"File: {os.path.basename(path)} | {len(lines)} lines | model {meta.get('latency_s') or 0:.1f} s")
    print(f"Facts recovered word for word: {pct(len(found), len(ref))}")
    print(f"Recovered facts in the right section and role: {pct(len(placed), len(found))}")
    print(f"Labels that agree (role type, list_only): {pct(labels_ok, len(role_pairs) + len(found))}")
    print(f"Unplaced lines: {len(review['unplaced'])}")

    print("\nNot recovered word for word (closest imported fact):")
    for r in ref:
        if r[0] not in by_text:
            close = difflib.get_close_matches(r[0], list(by_text), n=1, cutoff=0.3)
            print(f"  [{r[1]}] {r[4]}\n      ~ {by_text[close[0]][4] if close else '(nothing close)'}")
    print("\nWrong section or role:")
    for r, g in found:
        if (r, g) not in placed:
            print(f"  {r[4]}: expected {r[1]} {r[2]!r}, got {g[1]} {g[2]!r}")
    print("\nLabel mismatches:")
    for pos, t, u in role_pairs:
        if t != u:
            print(f"  role {pos!r}: expected {t}, got {u}")
    for r, g in list_pairs:
        print(f"  list_only {r[4]}: expected {r[3]}, got {g[3]}")
    print("\nImported facts not in resume.json:")
    ref_texts = {r[0] for r in ref}
    for g in got:
        if g[0] not in ref_texts:
            print(f"  [{g[1]}] {g[4]}")
    print("\nUnplaced lines:")
    for n, text in review["unplaced"]:
        print(f"  {n}: {text}")
    print("\nFlags:")
    for flag in review["flags"]:
        print(f"  {flag}")


if __name__ == "__main__":
    main()
