"""Resume Tailor web app (prototype).

    streamlit run app.py

Paste a job description, get your whole resume tailored to it (download as .docx), with each
bullet's source fact, every automatic fix, and the job's requirements your resume doesn't cover.
It calls the same tailor_resume() function eval.py measures, so the eval scores describe this app.
"""
import json
import os

import streamlit as st

from guard import check_job
from llm import DEFAULT_MODEL, ROOT
from resume import all_facts, load_data
from resume_tailor import compare_bullet, tailor_resume, to_docx

# The chosen model (TAILOR_MODEL) first, so the app runs what the eval measures; Particle-1 to compare.
MODELS = list(dict.fromkeys([DEFAULT_MODEL, "openai/gpt-oss-20b", "particle-ai/particle-1:free"]))
SECTION = {"summary": "Summary", "skills": "Skills list", "experience": "Work",
           "projects": "Academic project", "education": "Education", "activities": "Activity"}

st.set_page_config(page_title="Resume Tailor", page_icon="📄", layout="wide")


@st.cache_data
def resume_bits():
    data = load_data()
    return data, all_facts(data)


@st.cache_data
def sample_job():
    with open(os.path.join(ROOT, "eval", "eval_set.jsonl"), encoding="utf-8") as f:
        return next(e["job"] for e in map(json.loads, f) if e["id"] == "T01")


def label(fact):
    if fact["section"] == "experience" and fact.get("entry_type") == "teaching":
        return "Teaching"
    return SECTION.get(fact["section"], fact["section"])


data, facts = resume_bits()

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Your resume")
    st.write(f"**{data['contact']['name']}**, resume v{data.get('version', 1)}: {len(facts)} facts")
    with st.expander("See all facts"):
        for fid, f in facts.items():
            st.markdown(f"`{fid}` *{label(f)}*: {f['text']}")
    st.file_uploader("Upload a resume (PDF or DOCX)", disabled=True,
                     help="Coming later. For now the app uses data/resume.json.")
    st.divider()
    model = st.selectbox("Model", MODELS, help="The eval measures each model on the same 50 jobs.")

# ---------------------------------------------------------------- input
st.title("Resume Tailor")
st.caption("Tailors your resume to one job, using only facts from your resume.")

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
        st.markdown(f"**{e['position']}, {e['organization']}** · {e['location']} · {e['dates']}")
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
        st.caption("Bullets the code checks dropped or put back to your own wording.")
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
