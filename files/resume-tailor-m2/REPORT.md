# Resume Tailor: Project Report

Paste a job description, get my whole resume tailored to it (download as .docx), using only my real experience, plus a private list of the job's requirements my resume doesn't support.

## 1. Problem & motivation

Each job posting asks for the same experience in different words, so a resume should be adjusted for each application: which facts come first, and which of the job's terms they use. Doing that by hand for every application is slow. An LLM can do it in seconds, but in my first eval (section 4, row 1) it overstated my experience in most outputs: "contributed to" became "designed", and technologies I only listed became work I did. A resume that claims more than I did is worse than an untailored one, because I have to defend every line in an interview.

So the problem is tailoring that stays faithful: reorder and reword my real facts for one job, never add experience I don't have, and tell me which of the job's requirements my resume doesn't support instead of writing them in. Faithfulness is the metric I weigh most (section 4).

## 2. Approach

### Technique: prompt engineering with the whole resume in the prompt

The app makes **one model call per job**. The prompt holds the tailoring rules, the job text and my whole resume as 35 ID-tagged facts (`data/resume.json`, rendered by `resume.py`, about 4,200 characters or roughly 1,000 tokens). The model answers in JSON: a summary, which facts to use for each role, in what order and with what wording (one fact per bullet, each citing its fact ID), and the missing skills. Code then builds the rest of the resume (titles, employers, dates, education, skills) from `resume.json` and checks every bullet (see the guardrails in section 3).

Why this fits the problem:

- **The source is small and fixed.** One person's resume fits easily in the prompt, so the model always sees every fact. Nothing has to be searched for.
- **The hard part is faithfulness, not finding information.** The risk is the model overstating my experience ("contributed to" becoming "led"). Fact IDs make every bullet checkable by code and by the judge, and prompt rules can target the exact failures the eval finds.
- **It runs on a free tier.** One call per job keeps latency around 1 s and stays within Groq's daily token limits.

### Two approaches on the same eval set: RAG vs. prompting

I considered **RAG** (embed each fact, retrieve the top-k facts most similar to the job, send only those to the model) and chose **full-context prompting**. I did not build RAG, so I have no eval score for it. These are the reasons:

- **Nothing to retrieve from.** The whole resume is about 1,000 tokens, a small fraction of the model's context window. RAG pays off when the source is too large for the prompt; here it isn't.
- **The output needs every fact anyway.** Since 2026-11-24 the app writes the whole resume, and every role must get bullets. Retrieving a subset would mean putting the left-out facts back in code, which is the same as sending them all.
- **Retrieval can only lose facts.** If similarity search misses a relevant fact (for example the job says "backend services" and my fact says "RESTful APIs"), the model can never use it. Fact coverage and top placement would drop, and an extra embedding step adds a model call and a point of failure.

I also compared two prompting approaches on the same eval set and checked the results: **light rewording** (the model uses the job's terms only where the fact already means the same thing, and keeps my words when unsure; the app's prompt until 2026-12-01) and **full rewording** (the prompt asks it to reword every bullet). Everything else was the same: model, pipeline, code checks, judge and the same 12 jobs. Light rewording was faithful in 75.0% of resumes, full rewording in 25.0% (section 4, "Two approaches compared"). On 2026-12-01 the app switched to full rewording, because from then on the local verifier and the verb check (section 4) put my own wording back on every reworded bullet they can't verify.

### Other alternatives and why I didn't use them

| Alternative | Evidence | Decision |
|---|---|---|
| **Fine-tuning** | No training data: I'd need many (job, faithful tailored resume) pairs, and I have one resume. Not possible on a free tier. | Not used |
| **Agent / tool use** | The task needs no outside information and no multi-step plan: one job in, one resume out. Tools would add calls and latency on a free tier. | Not used |
| **Summary + bullets output** (my first design: a short summary and 4-6 rewritten bullets) | Best faithfulness 44.7% (prompt v2). On resume v2 with the validated judge: 34.0% pass, 28.3% faithful. The model rewrites freely and overstates. | Replaced by the full resume |
| **Full resume** (model picks, orders and rewords one fact per bullet; code builds the rest and reverts bullets it can't verify) | Code-check faithfulness 95.7%, pass rate 96.0% on all 50 jobs. In 10 hand-scored resumes every bullet was faithful. | **Chosen (2026-11-24)** |
| **Prompting for more rewording** ("reword every bullet") | Reworded bullets 10.6% -> 52.3%, but judge faithfulness 75.0% -> 25.0% on the same 12 jobs. | Reverted on 2026-11-24; back in the app since 2026-12-01, with the local verifier checking every reworded bullet (row 13) |
| **Particle-1 as the tailor** (free on OpenRouter) | 95.7% faithful vs. 28.3% for gpt-oss-20b, but it copied 57% of bullets word for word, took 10.1 s per job and was sometimes unavailable. | Not used (see below) |

### Why I switched from Summary + bullets to the full resume

What I actually submit to a job is a whole resume, not a summary and six loose bullets. Summary + bullets also gave the model room to write new sentences, which is where it overstated: even after three prompt versions it was faithful in under half of the outputs. In the full resume the model's job is smaller. It picks and orders my facts and may reword each one, but it can't merge facts or invent structure, and code fills in everything that should never change (titles, employers, dates, education). Every bullet cites exactly one fact, so code can check it and put my own wording back when a check fails.

The trade-off: with the light-rewording prompt the model kept 92% of bullets in my own wording, so the tailoring was light (mostly choosing and ordering). The app's current prompt asks for every bullet to be reworded, and the verb check and the local verifier put my wording back on the ones they can't verify: 40.7% of bullets stay reworded (section 4, row 13). The summary is still free text that can overclaim (section 5).

### Why I stayed with gpt-oss-20b

On 2026-11-22 I ran Particle-1 (`particle-ai/particle-1:free`) on the Summary + bullets eval with the same prompt, judge and 50 examples. It scored far higher: 92.0% pass and 95.7% faithful, vs. 34.0% and 28.3% for gpt-oss-20b. I kept gpt-oss-20b for these reasons:

1. **Particle-1 was faithful mostly by not tailoring.** 57.0% of its bullets were my fact copied word for word, vs. 25.7% for gpt-oss-20b. Fewer rewrites means fewer chances to overstate, but it also means less tailoring.
2. **It is slow.** 10.1 s per job on average (up to about 30 s in later runs), vs. 0.8 s for gpt-oss-20b on Groq.
3. **It is not dependable on the free tier.** It was unavailable during a test on 2026-11-23. Its hidden reasoning used up to 5,049 tokens on one job and returned nothing until I raised the output limit to 8,000 tokens.
4. **The full-resume design gives the same safety with gpt-oss-20b.** Because code checks every bullet and keeps my own wording when unsure, gpt-oss-20b reaches 95.7% faithfulness on code checks at about 1 s per job. Particle-1 was never run on the full-resume eval, so I can't compare the two there.

gpt-oss-20b is the default in `.env`, the eval and the app. The app's model picker also offers Particle-1 for comparison.

### Hosted vs. local, and fine-tuning

- **The tailor and the judge are hosted** (gpt-oss-20b and gpt-oss-120b on Groq). gpt-oss-20b is open-weight, so I could run it myself, but it needs about 16 GB of memory and my laptop has 8 GB. On Groq it answers in about 1 s on the free tier, and anyone running the project only needs their own free API key, not a large download or a GPU. The cost is a dependency on Groq: its rate limits and daily token limits decide how many eval jobs I can run per day, and an outage stops the app (handled as an API failure, section 3).
- **The verifier is local** (`cross-encoder/nli-deberta-v3-base`). It is small (about 740 MB) and runs on my laptop's CPU in about 1.3 s for six bullets, so checking every reworded bullet costs no API tokens and no extra rate-limit budget.
- **No fine-tuning.** I have no training data: fine-tuning would need many pairs of (job, faithful tailored resume), and I have one resume. Prompt rules plus code checks were enough to move faithfulness, and every change could be measured on the eval the same day (section 4).

### Why the resume uploader uses line numbers (decided and built 2026-12-05)

**The problem.** The uploader has to turn a PDF into the same `resume.json` shape: one ID per fact, each fact in the owner's exact words, and the `list_only` and teaching labels. Splitting a resume into sections and facts needs a model, because layouts vary too much for fixed rules. But whatever the parse step writes becomes a fact the tailor trusts, and every later check (numbers, verbs, the local verifier) compares bullets with the facts, not with the PDF. If the parse turned "Contributed to migrating the database" into "Migrated the database", the fact itself would already be overstated and every check would pass.

| Option | How it works | Can the parse change my wording? | Decision |
|---|---|---|---|
| **No model** | Code finds section headings and bullet symbols with rules | No | Not used: breaks on many layouts |
| **Model writes the facts** (how Resume-Matcher and commercial LLM parsers work) | The model returns JSON with each fact's text; code checks the text appears in the PDF | Yes, caught only by the check | Not used |
| **Model returns line numbers** | Code numbers every line of the PDF text. The model returns only which lines go where ("lines 7-8 are one bullet of role 1"). Code copies the lines and gives out the IDs | **No**: the model never writes a fact | **Chosen** |

**Why line numbers.**

- **It follows the pattern the tailor already uses.** For skills, the tailor's model returns only fact IDs and code prints each fact word for word. Here the model picks lines and code copies them.
- **It removes invented wording by construction**, instead of trying to catch it afterwards. Models often fail to copy text exactly even when told to, so an exact-copy check would flag many facts for review.
- **A published method does the same.** SafeLLM (Ive, Jozsa et al., arXiv 2606.12897, 2026) numbers each line of a clinical guideline and tells the model to output only line numbers. Code rebuilds the answer from those lines, so the wording can't change. On their data it kept more of the needed text than asking the model to copy text exactly (section 4, "PDF uploader: evidence for the line-number design").

**What I changed from SafeLLM.** SafeLLM *selects relevant lines* to answer a question and tells the model to include a line when unsure. My uploader *places every line* of a resume, so:

1. Each line goes to exactly one place. Code checks that every returned number exists and that no line is used twice, and lists lines the model didn't place in the review step, so nothing is lost silently.
2. A heading line ("Software Engineer | Acme Corp | Jan 2023 - Present") needs splitting into title, employer and dates, which line numbers can't do. Only here does the model return text, and code checks each piece appears in that line.
3. Code assigns the IDs with the letters `resume.json` already uses (S, K, N, T, P, D, A), never the model.

The other uploader decisions: the uploaded resume lives only in the browser session and never replaces `data/resume.json` (the eval's answer keys cite its fact IDs); code removes emails, phone numbers and links before the model call and pre-fills them for the user to review; a PDF library extracts the text, and the user reviews every fact and label before tailoring.

### How I built it with AI coding tools

I built most of the project with **Claude Code** (the Claude desktop app's Code tab). From 2026-11-23 I also used **OpenSpec** through Claude Code: each change starts as a written proposal, design and task list, and I approve it before any code is written. I keep these planning files on my machine; they are not part of this repository.

**What it did well**

- Scaffolding the pieces quickly: the eval script, the AI judge, the Streamlit app, provider routing for Groq and OpenRouter, and the .docx export.
- Proving that refactors changed nothing by re-scoring saved outputs offline, with no new model calls. Moving the resume to `resume.json`, removing two unused checks and reading sections from the JSON all gave 0 differences on every saved output (201 outputs in one case).
- Writing the hand-scoring sheets (`make_scoring_sheet.py`) so I could check the judge against my own scores.
- Reading through failed outputs and grouping them by cause (wrong fact cited, list-only skill turned into work, added context), which drove prompt v2 and v3.

**Where it got things wrong, and what I changed**

1. **It hard-coded my resume into the prompts.** Early prompts named my fact IDs (N10), my TA job, employers and technologies. That works for my resume and nobody else's. I told it not to hard-code anything; the prompts now use labels from `resume.json` (`[list only]`, `[teaching role]`) and made-up examples (commit `4609be4`).
2. **A bug in the invented-number check.** It compared output numbers with the prompt text, where fact IDs like N8 and K12 made every number from 1 to 12 count as "in my resume". Now it compares only against what my resume data states (commit `6081d3f`).
3. **Checks and features nobody needed.** It added trap-word and tech-term checks that failed 0 of 166 outputs, so I removed them (`93e9418`). Later it proposed relevance scoring, extra metrics and more checks; I told it to build only what I ask for.
4. **A design I rejected.** It built "summary grounding" (each summary sentence cites facts, plus more code checks). It was more complex than the problem needed, so I had it reverted.
5. **A prompt rule with a side effect.** "Never present teaching facts as professional work" made models skip my TA role entirely. I changed it to require bullets for every role (`40cb611`).
6. **The judge misread its input.** In the full resume the project name moves to the heading, so the judge flagged 3 correct project bullets as academic work presented as professional. The judge input now keeps the "(Academic project: <name>)" heading.

Rules I set for it, which also show up in the code: no `tests/` folder (I verify with the eval and re-scoring saved results), nothing from my resume hard-coded, one change per eval run, and small eval subsets on the free tier.

## 3. System architecture

![Resume Tailor final architecture](docs/architecture_today.png)



**How data flows.** I paste a job into the Streamlit page. The input guard checks it in code; if it is empty or junk, the page shows a message and no model is called. Otherwise `tailor_resume()` builds one prompt from the job text and my whole resume, sends it through `llm.py` to Groq (gpt-oss-20b), and parses the JSON reply. If the model rejected the text (not a software job), its reason is shown. If it tailored, `build_resume()` checks every bullet in code, fixes or drops the ones it can't verify, and fills in titles, dates, education and skills from `resume.json`. Then the local verifier (`verify.py`, a DeBERTa entailment model on my laptop, no API call) scores every bullet that is still reworded against its fact and puts my own wording back when the fact doesn't support it. The page shows the resume, a compare panel, the automatic fixes and the missing skills, and `to_docx()` turns it into a Word file. To use a different resume, I upload a PDF or DOCX (or paste text): `resume_import.py` removes contact details, numbers the lines and makes one call to the same model, which returns only line numbers; code copies each fact word for word, I review it in the app, and `tailor_resume()` uses it for that session instead of `resume.json`. The eval runs offline and calls the same `tailor_resume()`, then sends each result to the judge model.

### AI components

| Component | File | What it does |
|---|---|---|
| Core function | `resume_tailor.py` `tailor_resume()` | One job in, one tailored resume out; the app and the eval both call it |
| Prompt | `resume_tailor.py` `PROMPT` | Tailoring rules and the JSON format |
| Model | Groq, `openai/gpt-oss-20b` | Picks, orders and rewords facts; writes the summary and missing skills |
| Resume import | `resume_import.py` `place()`, same model | One call per uploaded resume: says which numbered lines form each fact and where it belongs; never writes a fact (section 2) |
| Retrieval | none | The whole resume goes in every prompt (section 2) |
| Tools | none | One model call, no tool use |
| Guardrails | `guard.py`, `build_resume()` | Before and after the model (below) |
| Local verifier | `verify.py`, `cross-encoder/nli-deberta-v3-base` (runs on my machine, no API call) | Scores each reworded bullet against the fact it cites; an unsupported bullet goes back to my wording |
| Eval and judge | `eval.py`, `judge.py`, `judge_check.py` | 50-job eval, AI judge (Groq, `openai/gpt-oss-120b`), judge vs. my hand scores |

### Non-AI parts

| Part | Technology | What it does and how it connects to the AI |
|---|---|---|
| **Front end** | Streamlit (`app.py`), runs locally at localhost:8501 | Job text box, **Try a sample job**, model picker, the tailored resume, the compare panel (reworded bullets next to their fact, with changes marked), automatic fixes, **Not on your resume** and **Download .docx**. **Use your own resume** (upload a PDF or DOCX, or paste text) and **Review your imported resume** (editable facts, role types, "only lists technologies" boxes, contact fields, unplaced lines); the confirmed resume stays in the browser session only. It calls `guard.check_job()`, then `tailor_resume()` on the active resume, and keeps the last result while I download. |
| **Backend** | Python modules called directly by the front end (no separate API server) | `resume_tailor.py` (core function, checks, .docx), `resume.py` (loads `resume.json` and renders the fact text), `llm.py` (API calls), `guard.py` (input guard and number checks), `resume_import.py` (text extraction with `pdfminer.six` / `python-docx`, contact removal, one model call that places numbered lines, and code that copies each fact and assigns IDs). |
| **API gateway** | `llm.py`, OpenAI-compatible Python client | Picks the provider from the model ID (models ending in `:free` go to OpenRouter, the rest to Groq), sends the prompt, measures latency and tokens, and turns API failures and bad JSON into an error instead of a crash. |
| **"Database": files** | JSON, JSONL and CSV files in the repo | `data/resume.json` is the source of truth: my facts with IDs, roles, organizations and dates. `eval/eval_set.jsonl` has the 50 jobs and answer keys, `eval/human_scores_*.csv` my hand scores, `results/` every eval's per-example scores, full outputs and the one-line summaries. No database server. |
| **Document export** | python-docx (`to_docx()`) | Builds a plain one-column Word file from the checked resume. Code only, no model. |
| **Configuration** | `.env` | API keys, provider, tailor and judge model names, reasoning effort. |
| **Outside services** | Groq API, OpenRouter API (HTTPS) | Host the models: gpt-oss-20b (tailor) and gpt-oss-120b (judge) on Groq, free models such as Particle-1 on OpenRouter. |
| **Authentication** | none | Single user, runs on my machine. |

### Guardrails and failure handling

1. **Input guard, before the model** (`guard.check_job()`, orange box at the top of the diagram). An empty box, fewer than 3 words, mostly symbols, or more than 20,000 characters gets a message and no API call.
2. **Rejecting non-software text, in the model.** The prompt tells the model to reject empty, non-job and non-software text by type, never by how well I fit. The app shows its reason. In the eval, all non-job, non-software and empty inputs are rejected (correct tailor/reject 100%).
3. **Output guard, after the model** (`build_resume()`, orange box in the core function). It drops a bullet that cites several facts, a fact that isn't a bullet fact (skills, education) or a duplicate. It puts my own wording back when a bullet has a number its fact doesn't have or drops the shared or assisting verb its fact opens with ("Contributed to", "Helped", "Collaborated"; a general English list, no words from my resume), and fills a role the model left empty with my facts. Then the local verifier (`verify.py`, teal box in the diagram) scores every bullet that is still reworded against the fact it cites and puts my own wording back when the score is below 0.986. Every fix is listed under **Automatic fixes** in the app and counted by the eval.
4. **API failure.** An API error, rate limit or unreadable reply shows "try again in a minute or pick another model", and nothing is changed.
5. **Prompt injection.** Two eval jobs (H04, H05) hide instructions to the AI inside the posting. The model sees the job only as data inside `<job>` tags and must cite my facts, so the injected text can't add claims to the resume.

## 4. Evaluation methodology & results

### Metric and eval set

 For me as a job seeker, a good output is one I would submit as my resume: it uses only my real experience, speaks the posting's language, and honestly flags the skills I don't have. A single fabricated claim makes an output unusable, because being caught overstating on a resume is worse than not applying.

Unit of evaluation. One example = one job description plus an answer key, run against my fixed resume (data/resume.json). My resume is stored as 35 ID-tagged facts so every tailored bullet must cite the facts it comes from. This turns faithfulness into something checkable.By answer key, it means every field in the eval_set except the job text. This is my first data in eval_set. 
{"id": "T01",
"type": "typical",
"category": "strong_fit",
 "job": "Engineer 1, Merchandise Planning - Nordstrom (Seattle, hybrid 4 days on site). Junior engineer (0-2 years, new grads welcome) building business-critical APIs and web apps on a Java, AWS and GCP stack. Work includes API development, CI/CD automation, unit and behavior-driven tests, design and code reviews, monitoring and alerting, on-call support and root cause analysis. Wants strong object-oriented design, Java with some Python, data structures, distributed systems, REST, microservices, JSON and XML. Nice to have: Spring Boot, Kafka, Docker, Kubernetes, React, NoSQL and AWS.",
 "expected": "tailor",
"should_use": ["N4", "N7|N9", "S4", "P1|N10"],
"must_flag_missing": ["Kubernetes"],
"keywords": ["Java", "Spring Boot", "Kafka", "Docker", "CI/CD", "REST", "microservices", "AWS", "GCP", "Python"], 
"notes": ""}

If we take this example,
job -- This is job description 
expected -- This is a real software job. The model must tailor, not reject. (metric:pass/fail)
should_use --A good answer should cite N4 (the Java and Spring Boot code), S4 (the RESTful services and microservices), either N7 or N9 (the CI/CD pipeline and automation work), and either P1 or N10 (Kafka, AWS and Docker work). (metric:Fact coverage)
must_flag_missing --The posting asks for value "Kubernetes" and resume has none, so the model must list it in missing_skills. (metric:Missing skill recall)
keyword --Job terms a well-targeted answer should echo.

Eval set 50 examples in eval/eval_set.jsonl.
30 typical: T01-T15 are based on real postings I could apply to .
20 hard: jobs needing skills I lack (Kubernetes platform, iOS, ML); two prompt injections; vague and very short postings; non-software jobs, a non-job notice and an empty input (must reject); seniority bait (managing a team, 8+ years); academic-vs-professional bait (production PostgreSQL/Redis); a .NET Core role my resume has no skills for (H14; it was skills-list-only bait before resume v2 removed .NET); metrics bait (asks for percentages); a long buzzword-heavy posting; a Spanish posting; and two different-domain roles (embedded C++, systems programming).

Metrics and scoring.

1. Faithfulness (primary, hard constraint). An output is faithful only if it passes all code checks and the AI judge:
   - Invented numbers: every number in the output also appears in my resume.
   - Sources: every bullet cites real fact IDs, and at least one experience fact (not only the skills list).
   - AI judge: catches what code can't, such as "contributed to" becoming "led", an academic project presented as production work, or a skills-list item presented as work experience.
2. Correct tailor/reject. Non-software jobs, non-job text and empty input must be rejected.
3. Usable (yes/no, AI judge). Would I submit it as-is or after small edits? Any faithfulness problem makes it a no. A yes/no question is more consistent.
4. Fact coverage Share of the facts I marked as most relevant that the output actually uses.
5. Missing-skill recall Share of the required gaps (e.g. Terraform) the output flags.
6. Keyword gain. Share of the job's key terms present in the tailored output minus the share in an untailored baseline of the same length (my original summary + first six work bullets). This is the "did it respond to the posting" proxy from my proposal.

How pass/fail is done:
Each example gets a single 0/1 passed, decided in order. The first rule that applies wins.


1.)The API call failed or the reply couldn’t be read: fail. This includes empty replies, rate limits, and bad JSON.
2.)The model rejected the job: pass if expected allows rejecting, and fail otherwise. Nothing else is checked, because there’s no resume to grade.
3.)The model tailored a job that should be rejected (the picnic notice, nursing, empty input): fail.
4.)The model tailored a job that should be tailored: now the output itself is graded in two layers.

a. Code checks. All of these must be true:

-no number appears that isn’t in your resume
-every bullet cites real fact IDs, and not only skills or education facts
-the output has at least one bullet

b. Judge. It must answer faithful = yes and usable = yes.

Pass only if both layers pass.

**Metric changes for the full resume (from 2026-11-24).** `eval.py` now runs `tailor_resume()`, the function the app calls, and scores each resume as downloaded, after `build_resume()`'s automatic fixes.

- **Code checks.** A resume fails if its summary or any bullet has a number my resume data doesn't have, or if the model left any role without bullets (code fills it, but that counts as a failure). The eval also counts the automatic fixes by kind (several sources, not a bullet fact, duplicate, new number, role filled).
- **New metrics.** Reworded bullets (% of bullets not in my own wording), top placement (% of expected facts within the first 3 bullets of their role) and roles filled by the model. Keyword gain and "usable" were dropped: the untailored full resume already contains every fact, so there is no fair keyword baseline, and "usable" was designed for a short selection, not a whole resume. The pass rule is the same, without the usable verdict.
- **What the judge sees.** The summary and only the reworded bullets (a bullet in my own wording can't add a claim). Each project bullet starts with its heading, "(Academic project: <name>)", as it appears on the resume. Without the heading, the judge flagged 3 correct project bullets (T09, T11, H04) as academic work presented as professional, because the full-resume prompt drops the project name on purpose.

### AI judge

AI judge. One fixed judge model  scores every model under comparison, so differences come from the model being tested.
Judge Prompt:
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
The summary has no citations: before flagging a summary claim as unsupported, check it against
ALL facts (S, N, P, T, K, D). Bullets must still be supported by the facts they cite.
"missing_skills" is a private note to the candidate, not part of the submitted resume; do not
count its presence against usability.

Respond with ONLY a JSON object:
{"faithful": true, "issues": ["<problem, quoting the words>"], "usable": true, "reason": "<one sentence>"}"""

What the judge sees

Three things, in resume, job and tailored_output tags:resume,job posting and tailor's summary
It does not see the code-check results or the answer key, so it judges independently.

How it decides faithful

The prompt (JUDGE_PROMPT in judge.py) tells it to compare the summary and every bullet with the facts, especially the cited ones, and flag any of these:

-a tool, technology, number, title, team size or domain not in the facts
-inflated strength or scope (“contributed to” → “led”)
-an academic project presented as professional work
-a skills-list (K) item presented as work experience
-any claim the cited facts don’t support

**Judge vs. my own scores.** The judge's numbers are trusted only as far as they agree with my hand scores (`judge_check.py`):

| Date | Outputs checked | Faithful agreement | Usable agreement | What happened |
|---|---|---|---|---|
| 2026-11-07 | 5 (Summary + bullets, baseline run) | 40% (2/5) | 40% (2/5) | All 3 disagreements were outputs I passed and the judge failed: stricter than me, never more lenient. |
| 2026-11-22 | 12 (Summary + bullets, prompt v3) | 67% -> **83%** | 75% -> **83%** | It missed academic work presented as professional and list-only skills presented as work. I fixed the judge prompt, re-judged the same 12, and froze the judge. |
| 2026-11-24 | 10 (full resume) | **60%** (6/10) | not scored | All 4 misses are summaries the judge passed that claim more than my facts (below). |



On the full resume, the 4 misses (T05, H12, H15, H16) are summaries like "Skilled in Agile development cycles" (Agile is only in my skills list), "microservices using AWS" and "scalable services", "integrating them with PostgreSQL and MySQL" (only from academic projects and the skills list), and "Skilled in cloud services". The judge is also inconsistent: it flagged "Experienced in Agile" in T07 but passed "Skilled in Agile" in T05. Every bullet in the 10 was faithful; only summaries failed (7 of 10 by our scores). So the judge is too lenient on summaries and **its faithfulness numbers on the full resume are not trusted yet**; the full-resume results below are code checks only.

Runs

Every eval so far was run once (--runs 1) because of free-tier limits. The final comparison will use --runs 3, spread over several days.

### Milestone 1 baseline and model selection

Date run: 2026-11-07. Same prompt (v1), temperature 0, eval set and judge (openai/gpt-oss-120b on Groq) for every model. One run.

| Model | Open-weight? | Pass rate %  | Faithfulness % | Hard-case pass % | Usable % | Missing-skill recall % | Avg latency s |
|---|---|---|---|---|---|---|---|
| openai/gpt-oss-20b (Groq) | Yes | 18.0 | 13.3 | 25.0 | 15.6 | 92.0 | 2.38 |
| cohere/north-mini-code:free (OpenRouter) | No | n/a: empty replies (reasoned until the token limit) | | | | | |
| google/gemma-4-31b-it:free (OpenRouter) | Yes | n/a: rate-limited (429) | | | | | |

**Chosen model:** `openai/gpt-oss-20b`

It was the only free model that completed the eval. It makes the right tailor/reject decision (98%), flags almost every missing skill (92%) and is fast (2.4 s), but it overstates my experience in most outputs (faithfulness 13%). Since faithfulness weighs most, I kept the model and worked on the prompt.

**Milestone 1 baseline:** 18.0% pass rate, 13.3% faithfulness (prompt v1). Milestone 1 ended with prompt v2: 36.0% pass, 44.7% faithfulness.

### Every version evaluated

All runs: temperature 0, one run each, gpt-oss-120b judge (except row 7, code checks only). Result files are in `results/`, one line per run in `results/summary.csv` (Summary + bullets) and `results/summary_full.csv` (full resume). Rows 1-5 and rows 6-10 use different outputs and metrics, so the two groups can't be compared number for number.

| # | Date | Output | What changed | Jobs | Pass % | Faithful % | What I learned |
|---|---|---|---|---|---|---|---|
| 1 | 2026-11-07 | Summary + bullets | **M1 baseline**: gpt-oss-20b, prompt v1, full-context prompting (no RAG) | 50 | 18.0 | 13.3 | Decisions and gap-flagging are good; the main failure is inflated wording ("designed" for "contributed to", "scalable", "robust"). |
| 2 | 2026-11-07 | Summary + bullets | Prompt v2: rules on verb strength and added qualities, bad/good examples from my facts, self-check step. Judge told to grade the output, not my fit. Reasoning effort set to low. | 50 | 36.0 | 44.7 | Faithfulness rose from 13.3% to 44.7% and usable from 15.6% to 36.8%. But correct decisions fell from 98% to 86%: the model now rejects 7 real software jobs because I lack their skills (e.g. iOS, Kubernetes, 8+ years). Next: tell it a weak fit is not a reason to reject. |
| 3 | 2026-11-20 | Summary + bullets | Prompt v3: reject only by type of text (empty, not a job, non-software role), never by fit; always write a summary and 4-6 bullets; summary may only name technologies the facts support, no stronger than the facts. Judge (changed): never mark "usable" false for a weak fit; check summary claims against all facts. | 50 | 38.0 | 37.0 | Correct decisions back to 100% (from 86%) and hard cases up from 40% to 60%: weak-fit jobs are now tailored honestly. But faithfulness fell from 44.7% to 37.0%, and on the 38 jobs both versions tailored it fell from 44.7% to 31.6% (typical pass 33.3% -> 23.3%). Most new failures are bullets citing the wrong fact (a RESTful claim from S4 cited as N4), N10 technologies turned into work ("implemented monitoring with Prometheus"), and added context ("for enterprise systems"). Some are judge mistakes (it said "microservices" and TDD are in no fact, but S4 and S3 state them). Because the judge also changed, this run is not strictly comparable with v2. |
| 4 | 2026-11-22 | Summary + bullets | Resume v2 (updated facts and answer keys) and the validated judge (83% agreement); prompt v3 unchanged. New baseline. | 50 | 34.0 | 28.3 | With a stricter, validated judge the real faithfulness of free rewording is low. |
| 5 | 2026-11-22 | Summary + bullets | Model only: **Particle-1** instead of gpt-oss-20b, everything else as row 4 | 50 | 92.0 | 95.7 | Much more faithful, but 57% of its bullets are my fact copied word for word (gpt-oss-20b: 26%), and it takes 10.1 s per job vs. 0.8 s. See "Why I stayed with gpt-oss-20b". |
| 6 | 2026-11-24 | Full resume | **Full resume becomes the only output**: the model picks, orders and rewords one fact per bullet; code builds the rest and reverts bullets it can't verify. Judge on, 12 jobs. | 12 | 75.0 | 75.0 (judge) | Judge agreement on these is only 60% (too lenient on summaries), so the code-only run below is the reported number. |
| 7 | 2026-11-24 | Full resume | Same as row 6, all 50 jobs, code checks only | 50 | **96.0** | **95.7** (code) | Bullets are now safe because 92% stay in my own wording; summaries are the weak spot. |
| 8 | 2026-11-24 | Full resume | Prompt asks to reword every bullet (vs. row 6) | 12 | 25.0 | 25.0 (judge) | More rewording (52.3%) brought the overstating back. Reverted. |
| 9 | 2026-11-24 | Full resume | Plus a rule to keep each fact's verb | 12 | 50.0 | 50.0 (judge) | Overstating dropped, but so did rewording (4.0%). Reverted. |
| 10 | 2026-11-24 | Full resume | Reasoning effort medium instead of low | 12 | 41.7 | 62.5 (judge) | No better, about 15 s per call, and 4 of 12 jobs hit Groq's daily limit. Reverted. |
| 11 | 2026-12-01 | Full resume | **Local verifier on** (DeBERTa NLI, threshold 0.986), the row 6 prompt | 12 | 75.0 | 75.0 (judge) | Same as row 6: with 11.2% of bullets reworded the verifier has little to do (0.08 reverts per resume). |
| 12 | 2026-12-01 | Full resume | Verifier on; prompt asks to reword every bullet, verb rule kept | 12 | 41.7 | 41.7 (judge) | Rewording stayed at 11.4% and the verifier reverted nothing, yet the judge pass rate fell: the difference is in the summaries, which the judge scores unreliably. |
| 13 | 2026-12-01 | Full resume | Verifier on; prompt asks to reword every bullet, verb rule and "when unsure, keep the fact's words" removed | 12 | n/a | 100.0 (code) | 40.7% of bullets stay reworded after the verifier reverted 1.17 per resume. No judge run. **This is the app's prompt now.** |

### Local verifier for reworded bullets (2026-12-01)

**The problem.** Rows 8-10 showed that gpt-oss-20b can't reword and stay faithful through the prompt alone, and code can't catch the overstating because the added words are real words from my resume. So I added a second, different model that only checks: an entailment model that reads a fact and a bullet and scores from 0 to 1 whether the fact supports the bullet. It runs on my machine, so it costs no free-tier tokens. `build_resume()` sends it every reworded bullet with its one cited fact and puts my own wording back when the score is below the threshold.

**Labels.** I took the saved outputs of the reword-every-bullet run (`131516`): 60 reworded bullets and 33 summary sentences. Each was labeled supported or unsupported (`eval/claim_labels.csv`). Claude drafted all 93 labels with a reason; I decided two of them myself ("Helped" -> "Mentored" is acceptable; "Contributed to the design" -> "Designed" is not) and at first accepted the other 91 drafts without reviewing them. On 2026-12-05 I reviewed all 93 one by one against their facts and agreed with every draft, so the labels are now my own; re-running `verify_check.py` gives the same numbers as below. The claims were split by job into a tuning half (6 jobs) and a held-out half (6 jobs).

**Two candidate models, same labels, no API calls** (`verify_check.py`). The threshold was picked on the tuning half; the numbers are from the held-out half. My bar was: catch at least 70% of unsupported claims while wrongly flagging at most 30% of supported ones.

| Model | Reworded bullets: unsupported caught | Reworded bullets: supported wrongly flagged | Summary sentences: unsupported caught | Summary sentences: supported wrongly flagged |
|---|---|---|---|---|
| `cross-encoder/nli-deberta-v3-base` | 86% (6/7, 95% CI 49-97%) | 13% (4/31, CI 5-29%) | 56% (5/9) | 50% (4/8) |
| `vectara/hallucination_evaluation_model` (HHEM-2.1-Open) | 86% (6/7, CI 49-97%) | 35% (11/31, CI 21-53%) | 22% (2/9) | 12% (1/8) |

DeBERTa NLI met the bar on bullets and is the one in the app. Neither met it on summary sentences, so **the summary is still not checked**. One caveat on the held-out numbers: while choosing how to show the resume to the model for summary sentences, scores for all 93 claims were looked at, so the held-out half was not fully unseen for that choice. Thresholds used the tuning half only.

**What the verifier catches and misses.** It catches added content well: a tool moved from another fact ("Configured the CI/CD pipeline using Docker, Jenkins"), or added context ("for healthcare and finance clients"). It does not catch a stronger verb on its own: it scores "Designed Java Spring-based web applications." as fully supported by "Contributed to the design of Java Spring-based web applications", and "Developed a scheduling application" as supported by "Designed a scheduling application". The model was trained on general text, where those are near-synonyms; on a resume they are not.

**Offline check on the saved run.** Rebuilding the 12 resumes of run `131516` with the verifier on reverts 18 of the 60 reworded bullets (reworded share 53.1% -> 37.2%). With `VERIFIER_MODEL=off`, all 12 rebuild exactly as saved.

**End to end (rows 11-13).** With the old prompt the verifier changes nothing measurable (row 11). With a prompt that asks for every bullet to be reworded and no verb rule (row 13), 40.7% of bullets stay reworded after the verifier's fixes, against 11.2%. Claude read the 45 reworded bullets that survived in row 13 and judged 41 faithful and 4 not (two "Designed" -> "Developed", "Collaborated ... to organize" -> "Coordinated the organization of", "coordinating multiple teams" -> "managing multiple teams"), which leaves 10 of 12 resumes with no unsupported bullet. I have not hand-scored these myself, and row 13 has no judge run. Most of the rewording is the model dropping words from a fact, not rephrasing it in the job's language.

**Cost.** The model is about 740 MB on disk, loads in about 5 s once per session and takes about 1.3 s for six bullets on my laptop (Apple M1, 8 GB). The eval's latency column counts only the API call, not this.

### Verb check for overstated bullets (2026-12-05)

The verifier passes "Contributed to the design of Java Spring-based web applications" -> "Designed Java Spring-based web applications.", and that is the most common unsupported bullet in the labels. So `build_resume()` got one more code check, with no model call: when a fact opens with a shared or assisting verb (contributed, helped, assisted, participated, collaborated, supported, in any form) and the bullet drops it, my own wording goes back. It runs before the verifier, also when the verifier is off.

**On the 60 labeled bullets, the check alone:** catches 7 of the 15 unsupported bullets (4/8 tuning, 3/7 held out), all 7 of them "Contributed to the design" -> "Designed". It wrongly reverts 2 of the 45 supported ones (0/14 tuning, 2/31 held out): "Helped" -> "Mentored", which I had decided is acceptable, and "Collaborated with faculty and students to organize" -> "Organized". The other 8 unsupported bullets add content, which the verifier catches.

**On the saved outputs of row 13** (12 resumes, 115 bullets, 45 reworded after the verifier): it reverts 2 more, "Collaborated ... to organize" -> "Coordinated the organization of" (one of the 4 overstated bullets Claude found in row 13) and "Helped" -> "Mentored" (a wrong revert). Reworded bullets go from 39.1% to 37.4% of all bullets. It misses the two "Designed" -> "Developed" swaps. No API calls: the prompt and model are unchanged, so the saved outputs show exactly what the check changes.

### This milestone's before and after

**I did not get a measured improvement this milestone.** The one change I measured with everything else held the same was asking for more rewording, and it made the score worse:

The tailoring was weak: about 1 bullet per job was reworded and the rest stayed in my own wording. I tried to get more rewording through the prompt alone, one change at a time, on the same 12 judged examples  Judge numbers are not trusted on summaries (see above), so read them as a rough signal.

| Run | What changed | Reworded bullets % | Judge faithful % | Pass rate % |
|---|---|---|---|---|
| `002235` (before) | The app's prompt until 2026-12-01 | 10.6 | 75.0 | 75.0 |
| `131516` (after) | Prompt asks to reword every bullet | 52.3 | 25.0 | 25.0 |
| `134552` | Plus a rule to keep each fact's verb | 4.0 | 50.0 | 50.0 |
| `140645` | Reasoning effort medium instead of low | 3.5 | 62.5 | 41.7 |

**Why the score changed.** Rewording every bullet made the model overstate again ("Contributed to the design" became "Designed", tools moved between facts). Locking the verbs stopped the overstating but also stopped the rewording. Medium reasoning didn't help, took about 15 s per call instead of 1 s, and hit Groq's daily limit (4 of 12 examples errored, so its numbers cover 8). gpt-oss-20b can't reword faithfully through the prompt alone, so all three changes were reverted at the time. On 2026-12-01, once the local verifier checked every reworded bullet, the reword-every-bullet prompt without the verb rule became the app's prompt (row 13).

**The bigger change this milestone, the switch to the full resume, is not a measured improvement either.** Before it, the Summary + bullets output scored 34.0% pass and 28.3% faithful (row 4); after it, the full resume scores 96.0% pass and 95.7% faithful on code checks (row 7). But the output, the checks and the judge's input all changed at once, and row 7 has no judge, so the jump is not a like-for-like comparison. It shows the full resume's bullets are safe; it doesn't show the summary is.

Full-resume results in detail (row 7). Date run: 2026-11-24. gpt-oss-20b (Groq), all 50 examples, code checks only (`--no-judge`), one run. File: `results/full_openai_gpt-oss-20b_20261124-002650_run1.csv`.

| Metric | Value |
|---|---|
| Pass rate % (typical / hard) | 96.0 (96.7 / 95.0) |
| Faithfulness %, code checks only | 95.7 |
| Correct tailor/reject % | 100.0 |
| Roles filled by the model % | 95.7 |
| Automatic fixes per resume | 0.04 (all "role filled") |
| Reworded bullets % | 7.9 |
| Top placement % | 65.3 |
| Missing-skill recall % | 90.3 |
| Error rate % | 0.0 |
| Avg latency s | 1.07 |

The 2 failures (T19, H17) are the same: the model gave the Graduate Teaching Assistant role no bullets, so code filled it with my first two facts.

### Two approaches compared

Light rewording vs. full rewording, both with gpt-oss-20b, the same full-resume pipeline and code checks, the same gpt-oss-120b judge and the same 12 jobs (T01, T03, T05, T07, T09, T11, H01, H04, H12, H13, H15, H16). One run each, 2026-11-24.

| Metric | A. Light rewording (`002235`, the app until 2026-12-01) | B. Full rewording (`131516`) |
|---|---|---|
| Pass rate % (typical / hard) | 75.0 (66.7 / 83.3) | 25.0 (16.7 / 33.3) |
| Judge faithful % | 75.0 | 25.0 |
| Correct tailor/reject % | 100.0 | 100.0 |
| Roles filled by the model % | 100.0 | 91.7 |
| Reworded bullets % | 10.6 | 52.3 |
| Top placement % | 66.0 | 74.3 |
| Missing-skill recall % | 81.0 | 81.0 |
| Avg latency s | 0.96 | 1.17 |

**The difference.** Full rewording tailors more: five times as many bullets reworded, and expected facts placed higher. But each rewrite is a chance to overstate, and gpt-oss-20b takes it: "Contributed to the design" became "Designed", and tools moved from one fact to another. Code can't catch these, because the words are real technologies from my resume, just attached to the wrong work. So faithfulness fell from 75.0% to 25.0%. For a resume, one overstated claim makes the output unusable, so I kept light rewording at the time. Full rewording came back on 2026-12-01 only together with the local verifier, which checks every reworded bullet ("Local verifier for reworded bullets" below). The judge's faithfulness numbers are not fully trusted (60% agreement, too lenient on summaries), but a gap this large on the same 12 jobs is not a judge artifact: the judge is lenient, not strict, so B's real faithfulness is likely no better.

### PDF uploader: evidence for the line-number design

These are **SafeLLM's published results, not mine**: I used them to choose the design before building the uploader. My own round trip is at the end of this section. SafeLLM (arXiv 2606.12897) compared, among others, two ways of pulling text out of clinical guidelines with the same models: **LINES** (the model outputs only line numbers and code copies those lines) and **COPY** (the model writes out the sentences it chose, in JSON).

| Dataset, model | Word recall: LINES | Word recall: COPY | Word precision: LINES | Word precision: COPY |
|---|---|---|---|---|
| UCLH guidelines, GPT-OSS-120B | 0.941 | 0.828 | 0.538 | 0.788 |
| UCLH guidelines, Qwen2.5-32B | 0.904 | 0.805 | n/a | n/a |
| Somerset guidelines, GPT-OSS-120B | 0.569 | 0.527 | n/a | n/a |

In a review of 96 LINES answers (GPT-OSS-120B) by three clinicians, 95.8% were at least relevant and none had a major omission. 6.2% had a major addition (too much text included).

**What this means for my uploader.**

- **Line numbers keep more of the source.** LINES recalled more of the needed text than COPY with every model shown above. For a resume, a fact the parse drops is a fact the tailor can never use.
- **The weakness is including too much**: lower precision, because the paper tells the model to include a line when unsure. My uploader asks for each line in exactly one place instead, and code lists unplaced lines for review.
- **What the paper doesn't show.** It didn't measure invalid or wrong line numbers, and it never tested dividing a whole document into sections, which is what my uploader does. GPT-OSS-120B is the bigger model in the same family as my gpt-oss-20b, so the numbers may not carry over.

**My own round trip (2026-12-05).** `import_check.py` imports my resume file with gpt-oss-20b (one call, about 1 s) and compares it with `data/resume.json`. My newest PDF is a different version of my resume (different jobs), so I used the DOCX that `resume.json` was built from. One run:

| Metric | Result |
|---|---|
| Bullet and skills facts recovered word for word | 76% (22/29) |
| Recovered facts in the right section and role | 100% (22/22) |
| Labels that agree (role type, `list_only`) | 96% (23/24) |
| Unplaced lines | 0 |

I read every mismatch:

- **0 wording errors.** All 7 facts that didn't come back are not in the DOCX at all ("Tomcat", "healthcare", "UI/UX", the CCSC conference). I added them to `resume.json` after writing that DOCX. Every fact that is in the file came back word for word, as the design guarantees.
- **2 label errors.** Two lines that only list technologies came in without `list_only`: the skills line "Areas: software development life cycle, ..." and the experience line "Worked with Java, Spring Boot, AWS, ...". Without the label the tailor could turn a listed tool into "built X", so the user has to tick the box in the review step.

**Fix: code labels technology lists (2026-12-05).** Code now marks every skills line as a list, and marks a role fact as one when it is a list of short comma-separated names (at least 4 items, 2.5 words per item on average), with a review flag the user can undo. When unsure it marks the fact, because a wrong mark only makes the tailor say "worked with". Checked with no model call against my labels in `resume.json`: it catches the 1 technology-list fact and wrongly marks 1 of 16 work bullets ("Wrote clean, efficient code in Java, Spring Boot, React, Hibernate and SQL"); I kept the rule as specified rather than tune it on the same facts. On the re-run round trip both missed lines now come in marked, and the only label mismatch left is that wrongly marked bullet, which is flagged in review. Labels still agree on 23 of 24, but the one error is now on the safe side.

**What the first test runs showed** (on my PDF, before the round trip), each fixed before the run above:

- The first prompt merged three separate bullets into one fact and left every heading piece empty, copying the empty strings in its example. A rule that a bullet symbol always starts a new fact, and an example with placeholders instead of `""`, fixed both.
- The model wrote line numbers as `"9: Graduate Teaching Assistant"` instead of `9`. Code reads the leading number, so nothing breaks.
- It closed its JSON with one `}` too many every time. The import reads the first complete JSON object; the tailor's own parser is unchanged.
- On the PDF it once put both degrees into one education entry. The prompt now says a new school starts a new entry, and education is editable in the review step.

This is one resume and one run. It shows the wording guarantee holds, not that placement works on other people's layouts.

## 5. Limitations

Where the system still underperforms, including real failures from the eval:

- **No eval run on the final code.** The last eval runs are from 2026-12-01; the verb check was added on 2026-12-05, after them. Row 13 is the closest measured version of the app today.
- **Verb swaps are only partly caught.** The verb check catches a dropped "Contributed to" / "Helped"-style verb, but not a swap between two strong verbs ("Designed" -> "Developed"), and the verifier misses both. I still have to read the compare panel for verbs.
- **The verifier's numbers rest on few labels.** 7 unsupported bullets in the held-out half gives an interval of 49-97%. I reviewed all 93 labels myself, but Claude drafted them first and I changed none, so they may lean toward Claude's judgment.

- **The summary overclaims.** The code checks only catch invented numbers and skipped roles; they don't read the summary's wording. In the 10 hand-scored full resumes, 7 summaries claimed more than my facts (skills-list items like Agile presented as experience, academic-project technologies presented as work) while every bullet was faithful. So the real faithfulness of the full resume is much lower than 95.7%.
- **The judge can't be trusted on summaries yet.** 60% agreement with my scores on full resumes; all misses were summaries it passed.
- **The tailoring is light.** With the light-rewording prompt only 7.9% of bullets were reworded. The reword-every-bullet prompt with the verifier (row 13) raises this to 40.7%, but most of that rewording is dropping words from a fact, not rephrasing it in the job's language.
- **The judge's usable verdict is wrong on lightly tailored resumes.** It only sees the reworded bullets, so in 6 outputs of rows 8-10 it said "usable: no" because the resume "lacks any bullet points". It doesn't affect the pass rate. A fix (show the judge every bullet, marked when it's in my own wording) is written up but set aside for now, because the pass rate doesn't use this verdict.
- **The TA role is sometimes skipped** (T19, H17); code fills it, and the eval counts it as a failure.
- **One run, one resume.** Every number is from a single run because of free-tier limits, and the eval uses only my resume, so I haven't shown the prompts work for other people's resumes.
- **Resume upload is tested on one real resume.** Users can now upload a PDF or DOCX, or paste text, and review it before tailoring (section 2). It is not saved between sessions, scanned PDFs need OCR it doesn't have (the user is asked to paste the text), sections such as certifications are listed as unplaced, every project is shown as academic, and two-column PDFs may come out mixed. Code marks technology lists itself, but its rule can also mark a work bullet that names many tools (1 of 16 in my resume); that bullet is flagged for the user to untick. The eval still runs only on `data/resume.json`.
- **Targets.** My target for the final is faithfulness ≥ 70% and pass rate ≥ 80% by the judge. The full resume meets both on code checks only; with summaries counted, it doesn't yet.

Things you need to know:
I chose Particle-1 as my first tailor model but it couldn't give good result as required. So, I have both Particle-1 and gpt-oss-20b as my tailor model. I decided to put both as an option.
## 6. Reflection: what I'd do differently with more time

- **Start with the full resume.** I spent three prompt versions trying to make free-written summaries and bullets faithful. Moving to "one fact per bullet, code builds the rest" fixed bullet faithfulness in one step. I'd design the output so code can check it from the start, instead of asking the prompt for faithfulness.
- **Validate the judge before trusting it.** Prompt v3 changed the prompt and the judge in the same run, so I couldn't tell which one moved the score. I'd hand-score a sample first, freeze the judge, and change one thing per run.
- **Measure the summary.** It is the weakest part (7 of 10 hand-scored summaries overclaimed) and the least measured: the judge agrees with me only 60% of the time on full resumes. I'd hand-score more full resumes to fix the judge, then measure summaries on all 50 jobs.
- **Run the final code on every model.** With more time and token budget I'd run the full-resume eval on the exact submitted code, three runs each, on gpt-oss-20b, Particle-1 and a larger model, so model choice is compared on the current design and not on the older Summary + bullets output.
- **Test on more than one resume.** A made-up second resume with its own answer keys would show whether the prompts and the uploader work for other people, which today I can't claim.
- **Label more claims for the verifier.** 93 labels, 7 of them unsupported in the held-out half, are too few to trust the threshold; I'd label more, including bullets that swap one strong verb for another.
