"""Resume Tailor web app (prototype).

    streamlit run app.py

Paste a job description, get your whole resume tailored to it (download as .docx), with each
bullet's source fact, every automatic fix, and the job's requirements your resume doesn't cover.
It calls the same tailor_resume() function eval.py measures, so the eval scores describe this app.
"""
import json
import os

import pandas as pd
import streamlit as st

from guard import check_job
from llm import DEFAULT_MODEL, ROOT
from resume import all_facts, load_data
from resume_import import assign_ids, build_data, place, prepare, read_file
from resume_tailor import compare_bullet, tailor_resume, to_docx

# The chosen model (TAILOR_MODEL) first, so the app runs what the eval measures; Particle-1 to compare.
MODELS = list(dict.fromkeys([DEFAULT_MODEL, "openai/gpt-oss-20b", "particle-ai/particle-1:free"]))
SECTION = {"summary": "Summary", "skills": "Skills list", "experience": "Work",
           "projects": "Academic project", "education": "Education", "activities": "Activity"}

st.set_page_config(page_title="Resume Tailor", page_icon="📄", layout="wide")


@st.cache_data
def default_resume():
    return load_data()


@st.cache_data
def sample_job():
    with open(os.path.join(ROOT, "eval", "eval_set.jsonl"), encoding="utf-8") as f:
        return next(e["job"] for e in map(json.loads, f) if e["id"] == "T01")


def label(fact):
    if fact["section"] == "experience" and fact.get("entry_type") == "teaching":
        return "Teaching"
    return SECTION.get(fact["section"], fact["section"])


def import_resume(upload, pasted):
    """Upload or pasted text -> a draft for the review step. Returns a message on failure."""
    try:
        text = read_file(upload.name, upload.getvalue()) if upload else pasted
    except Exception as e:
        return f"That file could not be read ({type(e).__name__}). Try another file or paste the text."
    lines, contact, problem = prepare(text)
    if problem:
        return problem
    with st.spinner("Reading your resume..."):
        meta, placement = place(lines)
    if meta["error"]:
        return "The model didn't return a usable answer. Please try again in a minute."
    data, review = build_data(lines, placement, contact)
    st.session_state.draft = {"data": data, "review": review}
    return None


def switch_resume(new):
    st.session_state.pop("last", None)
    st.session_state.pop("draft", None)
    if new is None:
        st.session_state.pop("resume", None)
    else:
        st.session_state.resume = new


data = st.session_state.get("resume") or default_resume()
facts = all_facts(data)

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Your resume")
    st.write(f"**{data['contact']['name']}**: {len(facts)} facts")
    if "resume" in st.session_state:
        st.caption("Your imported resume, for this session only.")
        st.button("Back to the default resume", on_click=switch_resume, args=(None,))
    else:
        st.caption(f"The default resume (data/resume.json, v{data.get('version', 1)}).")
    with st.expander("See all facts"):
        for fid, f in facts.items():
            st.markdown(f"`{fid}` *{label(f)}*: {f['text']}")
    with st.expander("Use your own resume", expanded="resume" not in st.session_state):
        upload = st.file_uploader("Upload a resume (PDF or DOCX)", type=["pdf", "docx"])
        pasted = st.text_area("Or paste your resume text", height=120)
        if st.button("Import"):
            message = import_resume(upload, pasted)
            if message:
                st.warning(message)
        st.caption("Your email, phone and links are removed before the model sees the text. "
                   "Nothing is saved: the resume is gone when you reload the page.")
    st.divider()
    model = st.selectbox("Model", MODELS, help="The eval measures each model on the same 50 jobs.")

# ---------------------------------------------------------------- review an imported resume
def fact_editor(items, key, list_col=False):
    cols = {"text": st.column_config.TextColumn("Fact (your words)", width="large")}
    if list_col:
        cols["list_only"] = st.column_config.CheckboxColumn("Only lists technologies")
    rows = [{"text": f["text"], **({"list_only": bool(f.get("list_only"))} if list_col else {})} for f in items]
    frame = pd.DataFrame(rows, columns=list(cols)).astype({"text": str, **({"list_only": bool} if list_col else {})})
    edited = st.data_editor(frame, key=key, num_rows="dynamic",
                            column_config=cols, hide_index=True, use_container_width=True)
    out = []
    for r in edited.to_dict("records"):
        if isinstance(r.get("text"), str) and r["text"].strip():
            out.append({"text": r["text"].strip(), **({"list_only": True} if r.get("list_only") is True else {})})
    return out


def review_step(draft):
    d, review = draft["data"], draft["review"]
    st.header("Review your imported resume")
    st.caption("Every fact below is copied word for word from your file. Fix anything that is wrong, "
               "then click **Use this resume**. Until then, Tailor uses the resume in the sidebar.")
    for flag in review["flags"]:
        st.warning(flag)
    if review["unplaced"]:
        with st.expander(f"{len(review['unplaced'])} lines were not placed anywhere"):
            st.caption("Add any that belong to your resume to the right table below.")
            for n, text in review["unplaced"]:
                st.markdown(f"- {text}")
    with st.form("review"):
        st.subheader("Contact")
        c = d["contact"]
        cols = st.columns(4)
        contact = {k: cols[i].text_input(k.capitalize(), c.get(k, ""))
                   for i, k in enumerate(("name", "email", "phone", "links"))}
        st.subheader("Summary")
        summary = fact_editor(d["summary"], "rv_summary")
        st.subheader("Skills")
        skills = fact_editor(d["skills"], "rv_skills", list_col=True)
        st.subheader("Experience")
        experience = []
        for i, e in enumerate(d["experience"]):
            cols = st.columns([3, 3, 2, 1, 1, 2])
            entry = {k: cols[j].text_input(k.capitalize(), e.get(k, ""), key=f"rv_e{i}_{k}")
                     for j, k in enumerate(("position", "organization", "location", "start", "end"))}
            entry["type"] = cols[5].selectbox("Type", ["work", "teaching"], key=f"rv_e{i}_type",
                                              index=1 if e["type"] == "teaching" else 0)
            entry["facts"] = fact_editor(e["facts"], f"rv_e{i}_facts", list_col=True)
            experience.append(entry)
        st.subheader("Projects")
        st.caption("Projects are shown as academic projects.")
        projects = [{"type": "academic", "name": st.text_input("Project", p["name"], key=f"rv_p{i}"),
                     "facts": fact_editor(p["facts"], f"rv_p{i}_facts")} for i, p in enumerate(d["projects"])]
        st.subheader("Education")
        education = []
        for i, ed in enumerate(d["education"]):
            cols = st.columns([3, 3, 2, 2, 1])
            entry = {k: cols[j].text_input(k.capitalize(), ed.get(k, ""), key=f"rv_d{i}_{k}")
                     for j, k in enumerate(("degree", "institution", "location", "end", "gpa"))}
            text = st.text_input("As written", ed["facts"][0]["text"] if ed["facts"] else "", key=f"rv_d{i}_text")
            entry["facts"] = [{"text": text}] if text.strip() else []
            education.append(entry)
        st.subheader("Activities")
        activities = fact_editor(d["activities"], "rv_activities")
        if st.form_submit_button("Use this resume", type="primary"):
            switch_resume(assign_ids({"version": 1, "contact": {k: v for k, v in contact.items() if v},
                                      "summary": summary, "skills": skills, "experience": experience,
                                      "projects": projects, "education": education, "activities": activities}))
            st.rerun()
    if st.button("Discard the import"):
        st.session_state.pop("draft", None)
        st.rerun()
    st.divider()


# ---------------------------------------------------------------- input
st.title("Resume Tailor")
st.caption("Tailors your resume to one job, using only facts from your resume.")

if "draft" in st.session_state:
    review_step(st.session_state.draft)

if "job" not in st.session_state:
    st.session_state.job = ""


def use_sample():
    st.session_state.job = sample_job()


st.text_area("Job description", key="job", height=200,
             placeholder="Paste the full job posting here")
c1, c2, _ = st.columns([1, 2, 4])
go = c1.button("Tailor", type="primary")
c2.button("Try a sample job", on_click=use_sample)

if go:
    st.session_state.pop("last", None)
    # ------------------------------------------------------------ guardrail before the model
    problem = check_job(st.session_state.job)
    if problem:
        st.warning(problem)
        st.stop()
    with st.spinner(f"Tailoring your whole resume with {model} (free models can take 20-40 s)..."):
        result = tailor_resume(st.session_state.job, model=model, data=data)
    # Kept so the page survives reruns, e.g. clicking Download.
    st.session_state.last = {"model": model, "out": result}

if "last" not in st.session_state:
    st.stop()
model, out = (st.session_state.last[k] for k in ("model", "out"))


def show_missing(missing):
    st.subheader("Not on your resume")
    st.caption("A private note for you, not part of the resume.")
    if missing:
        for s in missing:
            st.markdown(f"- {s}")
    else:
        st.write("Nothing missing.")


def show_failure(out):
    """API error / bad JSON, or the model rejected the text."""
    if out.get("error"):
        st.error("The model didn't return a usable answer, so nothing was changed. Please try again "
                 "in a minute (free models are sometimes busy) or pick another model.")
        with st.expander("Details"):
            st.code(out["error"])
        st.stop()
    if out["status"] == "reject":
        st.info(f"**Not tailored.** {out['reason'] or 'This does not look like a software job posting.'}")
        st.stop()


def tag(fid):
    return f" <span style='color:gray;font-size:0.8em'>[{fid}]</span>"


# ---------------------------------------------------------------- tailored resume
show_failure(out)
doc = out["resume"]
left, right = st.columns([3, 2])
with left:
    st.markdown(f"## {doc['contact']['name']}")
    st.markdown("#### Summary")
    st.write(doc["summary"])
    st.markdown("#### Skills")
    for lab, items in doc["skills"]:
        st.markdown(f"**{lab}:** {items}" if lab else items)
    st.markdown("#### Experience")
    for e in doc["experience"]:
        st.markdown(" · ".join([f"**{e['position']}, {e['organization']}**"] + [x for x in (e["location"], e["dates"]) if x]))
        st.markdown("\n".join(f"- {b['text']}{tag(b['source'])}" for b in e["bullets"]),
                    unsafe_allow_html=True)
    if doc["projects"]:
        st.markdown("#### Academic projects")
        for pr in doc["projects"]:
            st.markdown(f"**{pr['name']}**")
            st.markdown("\n".join(f"- {b['text']}{tag(b['source'])}" for b in pr["bullets"]),
                        unsafe_allow_html=True)
    st.markdown("#### Education")
    for ed in doc["education"]:
        extra = ", ".join(x for x in [ed["location"], ed["end"], ed["gpa"] and f"GPA {ed['gpa']}"] if x)
        st.markdown(f"**{ed['degree']}, {ed['institution']}**" + (f" · {extra}" if extra else ""))
    if doc["activities"]:
        st.markdown("#### Activities and leadership")
        st.markdown("\n".join(f"- {b['text']}{tag(b['source'])}" for b in doc["activities"]),
                    unsafe_allow_html=True)
with right:
    st.download_button("Download .docx", to_docx(doc), type="primary",
                       file_name=f"{doc['contact']['name'].replace(' ', '_')}_resume.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    if doc["notes"]:
        st.subheader("Automatic fixes")
        st.caption("Bullets the code checks or the wording check dropped or put back to your own wording.")
        for n in doc["notes"]:
            st.markdown(f"- {n}")
    all_bullets = [(b, None) for e in doc["experience"] for b in e["bullets"]] + \
                  [(b, p["name"]) for p in doc["projects"] for b in p["bullets"]] + \
                  [(b, None) for b in doc["activities"]]
    compared = [(b, compare_bullet(b["text"], facts[b["source"]]["text"], name))
                for b, name in all_bullets]
    reworded = [(b, c) for b, c in compared if not c["unchanged"]]
    unchanged = [b["source"] for b, c in compared if c["unchanged"]]
    with st.expander(f"Compare each bullet with your fact ({len(reworded)} reworded)"):
        st.markdown(f"**{len(unchanged)} of {len(compared)}** bullets use your original wording; "
                    f"**{len(reworded)}** {'was' if len(reworded) == 1 else 'were'} reworded.")
        if reworded:
            st.caption("Highlighted: words the bullet adds. Struck through: words of your fact "
                       "it leaves out. Check every highlighted word is true.")
        for b, c in reworded:
            st.markdown(f"`{b['source']}` {c['marked_bullet']}", unsafe_allow_html=True)
            st.markdown(f"<span style='font-size:0.85em'>Your fact: {c['marked_fact']}</span>",
                        unsafe_allow_html=True)
        if unchanged:
            st.caption("Unchanged: " + ", ".join(unchanged))
    st.caption(f"{model} · {out.get('latency_s') or 0:.1f} s · titles, dates and education come "
               "straight from your resume; the model only picks, orders and rewords facts.")
show_missing(doc["missing_skills"])
