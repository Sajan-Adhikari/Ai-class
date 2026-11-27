"""The resume: data/resume.json is the single source of truth.

It holds every fact with its ID plus structure (section, type, organization, dates) that the
plain prompt text doesn't need but a finished resume does. render_text() turns it into the
ID-tagged fact list the tailor and the judge read.

  python resume.py            print the prompt text (the judge's view)
  python resume.py --labels   print the tailor's view, with [list only] and [teaching role] labels
"""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(ROOT, "data", "resume.json")


def load_data(path=PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def all_facts(data):
    """{id: fact dict} for every fact in the resume, with the section it belongs to."""
    out = {}
    for section in ("summary", "skills", "activities"):
        for fact in data.get(section, []):
            out[fact["id"]] = {**fact, "section": section}
    for section in ("experience", "projects", "education"):
        for entry in data.get(section, []):
            for fact in entry["facts"]:
                out[fact["id"]] = {**fact, "section": section, "entry_type": entry.get("type")}
    return out


def _dates(entry):
    start, end = entry.get("start"), entry.get("end")
    return f" ({start}-{end})" if start and end else ""


LIST_LABEL = "[list only]"          # fact is a list of technologies, not a description of work
TEACHING_LABEL = "[teaching role]"  # role is helping students, not engineering work


def _experience_heading(e, labels=False):
    parts = [e["position"], e["organization"], e.get("location")]
    heading = ", ".join(p for p in parts if p) + _dates(e)
    heading += f", {e['note']}" if e.get("note") else ""
    return heading + (f" {TEACHING_LABEL}" if labels and e.get("type") == "teaching" else "")


def _lines(facts, labels=False):
    return [f"{f['id']}: " + (f"{LIST_LABEL} " if labels and f.get("list_only") else "") + f["text"]
            for f in facts]


def render_text(data=None, labels=False):
    """The ID-tagged fact list. labels=True (the tailor's view) marks list-only facts and
    teaching roles from resume.json, so the tailor prompts never name a specific fact ID or
    job. The judge reads the unlabeled text it was validated on."""
    data = data or load_data()
    blocks = [[f"# Resume v{data.get('version', 1)} - {data['contact']['name']}",
               "# One fact per line: ID: fact. Bullets must trace back to these IDs."],
              ["# Summary", *_lines(data["summary"])],
              ["# Skills (listed only, not tied to a specific job or project)", *_lines(data["skills"], labels)]]
    blocks += [[f"# {_experience_heading(e, labels)}", *_lines(e["facts"], labels)] for e in data["experience"]]
    blocks.append(["# Academic projects", *[ln for p in data["projects"] for ln in _lines(p["facts"])]])
    blocks.append(["# Education", *[ln for d in data["education"] for ln in _lines(d["facts"])]])
    if data.get("activities"):
        blocks.append(["# Activities and leadership", *_lines(data["activities"])])
    return "\n\n".join("\n".join(b) for b in blocks) + "\n"


if __name__ == "__main__":
    import sys
    print(render_text(labels="--labels" in sys.argv), end="")
