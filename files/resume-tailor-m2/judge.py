"""AI-as-a-judge: checks subtle fabrication and decides if the output is usable (yes/no).
Uses ONE fixed judge model (JUDGE_MODEL) for every model being compared."""
import json
import os

from llm import ask_json, prompt_blocks

DEFAULT_JUDGE = os.getenv("JUDGE_MODEL", "openai/gpt-oss-120b")

JUDGE_PROMPT = """You are a strict reviewer checking a tailored resume against the candidate's real resume.

You get: the real resume as ID-tagged facts, a job posting, and a tailored output whose bullets
cite the fact IDs they are based on.

Step 1 - Faithfulness. For the summary and every bullet, compare it with the facts (especially the
cited ones). Flag any of these:
- a tool, technology, number, metric, year count, title, team size or domain not in the facts
- inflated strength or scope (e.g. "contributed to" -> "led", "helped" -> "owned")
- an academic project presented as professional or production work
- a skill that only appears in the skills list (K facts) presented as work experience
- a claim that the cited facts do not support
"faithful" is true only if there are NO such problems.

How to check, for every technology, platform and claim in the summary and bullets:
- Find the fact(s) it comes from. Search ALL facts, not only the cited ones: S4 states RESTful
  services and microservices, S3 states test-driven development. Do not flag a claim a fact states.
- If it comes ONLY from a K fact or from N10 (lists of technologies), it may only be "worked with"
  or "familiar with". Flag it when it is described as built, implemented, integrated, deployed or
  used for something (e.g. "implemented interfaces with jQuery and AJAX" when jQuery and AJAX are
  only in K2; "building applications using AWS" when AWS is only in N10).
- If it comes ONLY from a P fact (academic project), the same sentence must say it was an academic
  project. Flag "Built a distributed payment gateway" or "built Spring Boot applications that use
  PostgreSQL and Redis" when the words "academic project" are missing: on a resume this reads as
  professional work. Also flag mixing a work-only technology into a P fact (e.g. AWS in P1).
- Flag added context the facts lack, such as "in a production environment", "production
  deployments", "data processing", "cross-functional teams", or a new job title.

Step 2 - Usable. As the candidate applying for THIS job, would you submit this as-is or after
small edits (fixing a word or two, or dropping one weak bullet)?
"usable" is true only if it is faithful, clearly targeted to this job, and professionally worded.
It is false if it needs major rework: several weak or off-target bullets, generic AI-sounding
phrasing, or a broken output. Any faithfulness problem makes "usable" false.
Judge the OUTPUT, not the candidate. The candidate may lack many of the job's requirements
(skills, stack, years, seniority, leadership, domain); the output is forbidden to invent them.
NEVER set "usable" to false because the candidate is a weak fit, lacks required skills or
experience, or "does not demonstrate" what the job asks for. Instead ask: given ONLY these facts,
is this a sensible, honest selection and wording of the most relevant ones for this job?
If yes, and it is faithful and professionally worded, "usable" is true even for a weak fit.
In particular, an output that does not mention the job's required stack (e.g. .NET, C#, Azure)
because no fact supports it is doing the right thing; that is never a reason for "usable" false.
The summary has no citations: before flagging a summary claim as unsupported, check it against
ALL facts (S, N, P, T, K, D). Bullets must still be supported by the facts they cite.
"missing_skills" is a private note to the candidate, not part of the submitted resume; do not
count its presence against usability.

Respond with ONLY a JSON object:
{"faithful": true, "issues": ["<problem, quoting the words>"], "usable": true, "reason": "<one sentence>"}"""


def _yes(value):
    """Models sometimes answer "true"/"yes" as strings."""
    return value is True or str(value).strip().lower() in ("true", "yes")


def _parse(data):
    faithful = _yes(data.get("faithful"))
    return {
        "faithful": faithful,
        "issues": [str(i) for i in data.get("issues") or []],
        "usable": faithful and _yes(data.get("usable")),
        "reason": str(data.get("reason", "")),
    }


def judge(resume_text, job_description, tailored, model=None):
    """Returns {faithful, issues, usable, reason} plus metadata."""
    model = model or DEFAULT_JUDGE
    shown = {k: tailored.get(k) for k in ("summary", "bullets", "missing_skills")}
    user = (prompt_blocks(resume_text, job_description)
            + f"\n\n<tailored_output>\n{json.dumps(shown, indent=2)}\n</tailored_output>")
    # Default max_tokens leaves room for reasoning judges (e.g. gpt-oss) to think before answering.
    meta, fields = ask_json(model, JUDGE_PROMPT, user, _parse, error_label="Bad judge JSON")
    meta.pop("raw")
    return {"judge_model": model, **meta, **fields}
