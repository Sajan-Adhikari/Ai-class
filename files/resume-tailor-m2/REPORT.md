# Resume Tailor: Final Project Report

**Course:** CSC 495/595, AI Agent Architecture & Development, Fall 2026
**Author:** Sajan Adhikari
**Code:** this repository (`app.py` is the web app, `eval.py` the evaluation harness; setup in `README.md`)

## Summary

Resume Tailor takes a job description and produces a complete resume tailored to that job, downloadable as a Word file, using only facts from the candidate's own resume. It also lists the job's requirements the resume does not support, as a private note. A user can work with the bundled resume (`data/resume.json`) or upload their own as PDF, DOCX or plain text.

The core technique is **prompt engineering with the whole resume in context**, inside a multi-step pipeline: an input guard, one LLM call that selects, orders and rewords resume facts, code checks on every bullet, a rule-based verb check, a local entailment model that verifies every reworded bullet, and document export. The tailor runs on a hosted open-weight model (`openai/gpt-oss-20b` on Groq); the verifier runs locally.

The primary metric is **faithfulness**: a tailored resume must not claim anything the candidate's facts do not support. On the 50-example evaluation set, the first version was faithful in 13.3% of outputs. Constraining the model to one cited fact per bullet and adding code checks raised code-checked faithfulness to 95.7%. The final pipeline, which rewords more and verifies every reworded bullet, passes 92.0% of examples with gpt-oss-20b (91.3% faithful on code checks, 1.4 s and about $0.0005 per job) and 100% with gpt-oss-120b (3.2 s, about $0.0012 per job). Summaries remain the main weakness: in hand-scored samples, 7 of 10 summaries overclaimed while every bullet was faithful (section 5).

### Where each grading item is addressed

| Rubric item | Section |
|---|---|
| Model and technique | 2.1, 2.2 |
| Runs for someone else | `README.md` (setup with your own API key; no local files needed) |
| Depth and core features | 2.2, 3 |
| Failure handling | 3.3 |
| Eval harness | 4.1, `README.md` "Run the eval" |
| Metric, baseline, 3+ models with score, latency and cost, before/after | 4.2, 4.4, 4.5, 4.7 |
| Architecture diagram | 3.1 |
| Approach and alternatives, hosted vs. local, fine-tuning | 2.3, 2.4 |
| Problem, evaluation, model selection, iteration log, limitations, reflection | 1, 4, 4.6, 5, 6 |
| Code: one repo, README, no secrets | `README.md`, `.env.example` (keys are read from environment variables only) |

## 1. Problem & motivation

Every job posting asks for similar experience in different words, so an effective application adjusts the resume for each posting: which experience appears first, and which of the posting's terms describe it. Doing this by hand for every application is slow.

General-purpose LLMs can do the rewriting in seconds, but they overstate. In this project's first measured version (section 4.6, row 1), the model was faithful in only 13.3% of outputs: "contributed to the design" became "designed", and technologies listed only in the skills section were presented as work experience. For a resume, an overstated claim is worse than no tailoring at all, because the candidate must be able to defend every line in an interview.

The problem this project solves is therefore **faithful tailoring**: select, order and reword the candidate's real facts for one job, never add experience the candidate does not have, and report the job's unmet requirements separately instead of writing them into the resume. Faithfulness is the metric weighted most heavily throughout the evaluation.

## 2. Approach

### 2.1 Core technique: prompt engineering with full context

The app makes **one model call per job**. The prompt (`PROMPT` in `resume_tailor.py`) contains the tailoring rules, the job text, and the whole resume as 35 ID-tagged facts rendered from `data/resume.json` by `resume.py` (about 4,200 characters, roughly 1,000 tokens). The model returns JSON: a summary, the facts to use for each role in order, each bullet's wording with the single fact ID it is based on, and the job's missing skills.

The model's freedom is deliberately narrow. It may pick, order and reword facts, one fact per bullet; it may not merge facts or create structure. Code fills in everything that must never change (titles, employers, dates, education, skills lines) from `resume.json`. Because every bullet cites exactly one fact, every bullet can be checked against its source by code.

Prompt design choices that came out of evaluation (section 4.6):

- Rejection by **type of text only** (empty, not a job, non-software role), never by weak fit. An earlier version rejected 7 real software jobs because the candidate lacked skills (row 2).
- Facts labeled `[list only]` (technology lists) and `[teaching role]` come from fields in `resume.json`, so the prompt contains no facts specific to one resume.
- The job text is passed inside `<job>` tags as data, which limits prompt injection (two evaluation jobs contain injected instructions).
- Temperature 0, reasoning effort `low`, output capped at 8,000 tokens.

### 2.2 Pipeline and features

The single model call sits inside a multi-step pipeline (diagram in section 3.1):

1. **Input guard** (`guard.check_job()`): rejects empty, too short, mostly non-letter or over-long input before any API call.
2. **Tailor** (`tailor_resume()`): one LLM call, JSON output.
3. **Output checks** (`build_resume()`): drops invalid bullets, restores the original wording when a bullet adds a number, fills roles the model skipped.
4. **Verb check**: restores the original wording when a bullet drops an assisting verb such as "Contributed to" or "Helped".
5. **Local verifier** (`verify.py`): an entailment model scores each remaining reworded bullet against its fact and restores the original wording when the fact does not support it.
6. **Export** (`to_docx()`): a one-column Word document.

User-facing features in the Streamlit app:

- **Tailored resume with .docx download.**
- **Comparison panel**: each reworded bullet next to its source fact, with added words highlighted and removed words struck through, plus a list of every automatic fix.
- **"Not on your resume"**: the job's requirements the resume does not support.
- **Resume import**: upload a PDF or DOCX, or paste text; review and correct the parsed facts; tailor with that resume for the session (section 2.5).

### 2.3 Alternatives considered

| Alternative | Why it was considered | Evidence and reason for the decision | Decision |
|---|---|---|---|
| **Retrieval-augmented generation (RAG)**: embed each fact, retrieve the top-k most similar to the job | Standard technique for grounding generation in a source | The whole resume is about 1,000 tokens, a small fraction of the context window, so nothing needs retrieving. The output must cover every role, so omitted facts would have to be added back by code. Retrieval can only lose facts: if the posting says "backend services" and the fact says "RESTful APIs", a similarity miss makes the fact unusable. Not built, so there is no eval score for it. | Not used |
| **Fine-tuning** | Could teach faithful rewording directly | Requires many (job, faithful tailored resume) pairs; only one resume is available. Prompt and code changes could be measured on the eval the same day. | Not used |
| **Agent with tool use** | Course technique | The task needs no outside information and no multi-step plan: one job in, one resume out. Tools would add calls and latency on a rate-limited free tier. | Not used |
| **Summary + bullets output** (first design: a summary and 4-6 freely rewritten bullets) | Simplest output | Best faithfulness 44.7% (prompt v2); 28.3% after the judge was validated (row 4). Free rewriting is where the model overstates. | Replaced by the full resume (row 6) |
| **Full rewording through the prompt alone** ("reword every bullet") | The light-rewording prompt reworded only about 1 bullet per job | Reworded bullets rose from 10.6% to 52.3%, but judge faithfulness fell from 75.0% to 25.0% on the same 12 jobs (section 4.7). | Used only with the local verifier and verb check behind it (row 13) |
| **A different tailor model** (Particle-1, gpt-oss-120b, Qwen 3.8 27B) | Higher faithfulness or quality | See sections 4.4 and 4.5. | gpt-oss-20b kept as default |
| **Resume import where the model writes the facts** (how typical LLM resume parsers work) | Simplest import design | Any wording change during parsing becomes a "fact" every later check trusts. | Replaced by line-number placement (section 2.5) |

### 2.4 Model, hosting and fine-tuning choices

**Tailor model.** `openai/gpt-oss-20b`, open-weight, hosted on Groq, is the default in `.env`, the app and the eval. In the Milestone 1 comparison it was the only free model that completed the eval (section 4.4). Particle-1 (`particle-ai/particle-1:free`, OpenRouter) was later far more faithful on the older Summary + bullets output (95.7% vs. 28.3%), but mostly because it reworded little (57% of its bullets copied a fact word for word, vs. 26%), it took 10.1 s per job vs. 0.8 s, and it was not reliably available on the free tier. In the full-resume design, code checks provide the safety that Particle-1 achieved by not rewording, at about 1 s per job. The app's model picker offers both models so a user can compare them. The final three-model comparison on the current pipeline is in section 4.5.

**Hosted vs. local.**

- *Tailor and judge: hosted.* gpt-oss-20b is open-weight and could run locally, but it needs about 16 GB of memory and the development laptop has 8 GB (Apple M1). On Groq it responds in about 1 s on the free tier, and anyone running the project needs only their own free API key, not a large download or a GPU. The trade-off is a dependency on the provider: rate limits and daily token limits cap how many eval jobs can run per day, and an outage stops the app (handled as an API failure, section 3.3).
- *Verifier: local.* `cross-encoder/nli-deberta-v3-base` is small (about 740 MB), loads in about 5 s and scores six bullets in about 1.3 s on the laptop's CPU. Running it locally means checking every reworded bullet costs no API tokens and no rate-limit budget.

**Fine-tuning.** Not used: there is no training data (see 2.3), and the measured failures were addressed by output constraints and checks rather than by changing model weights.

### 2.5 Resume import design

Importing a resume must produce the same structure as `resume.json`: one ID per fact, each fact in the candidate's exact words, plus the `list_only` and teaching labels. Splitting a resume into sections and facts needs a model, because layouts vary too much for fixed rules. But whatever the import writes becomes a fact the tailor trusts, so a parse that rewrote "Contributed to migrating the database" as "Migrated the database" would pass every later check.

| Option | How it works | Can the import change the wording? | Decision |
|---|---|---|---|
| No model | Rules find headings and bullet symbols | No | Not used: breaks on many layouts |
| Model writes the facts | Model returns each fact's text; code checks it appears in the document | Yes; caught only by the check | Not used |
| **Model returns line numbers** | Code numbers every line; the model returns which lines form each fact and where it belongs; code copies the lines and assigns IDs | **No**: the model never writes a fact | **Chosen** |

The design follows SafeLLM (Ive, Jozsa et al., arXiv 2606.12897, 2026), which has the model output only line numbers so that code reconstructs the text verbatim; in their results this recalled more of the needed text than asking the model to copy it. Adaptations for resumes: every line must be placed exactly once, and unplaced lines are listed for review; heading lines are split into title, employer and dates by the model, and code verifies each piece appears in that line; code, not the model, assigns IDs. Contact details are removed before the model call and pre-filled for review. The imported resume lives only in the browser session and never replaces `data/resume.json`, whose fact IDs the eval's answer keys cite.

### 2.6 Development process

Most of the code was written with Claude Code; from 2026-11-23, changes were planned with OpenSpec (proposal, design and task list approved before implementation). These planning files are kept outside the repository. AI assistance was effective for scaffolding (eval script, judge, app, provider routing, export) and for proving refactors safe by re-scoring saved outputs offline (0 differences across 201 saved outputs in one case). Problems it introduced, and how they were corrected:

1. **Resume-specific prompts.** Early prompts named specific fact IDs, employers and technologies. They now use labels from `resume.json` and invented examples (commit `4609be4`).
2. **A bug in the invented-number check.** It compared output numbers with the prompt text, where fact IDs such as N8 and K12 made 1-12 look legitimate. It now compares only with the resume data (commit `6081d3f`).
3. **Unneeded checks.** Trap-word and tech-term checks failed 0 of 166 outputs and were removed (`93e9418`).
4. **A prompt rule with a side effect.** "Never present teaching facts as professional work" made the model skip the teaching role; replaced by a rule requiring bullets for every role (`40cb611`).
5. **Judge input.** Without the "(Academic project: <name>)" heading, the judge flagged 3 correct project bullets; the heading is now included.

## 3. System architecture

### 3.1 Diagram

![Resume Tailor final architecture](docs/architecture_today.png)

Source: `docs/architecture_today.svg`. The diagram shows where each model sits (hosted tailor and judge, local verifier), the data flowing in (job text, resume file or `resume.json`) and out (tailored resume, .docx, missing skills, fixes), and every guardrail.

**Request flow.** The user pastes a job into the Streamlit page. `guard.check_job()` validates it in code; invalid input gets a message and no model call. Otherwise `tailor_resume()` builds one prompt from the job and the active resume, sends it through `llm.py` to Groq, and parses the JSON reply. If the model rejected the text, its reason is shown. If it tailored, `build_resume()` checks every bullet, applies the verb check, fills in fixed fields from the resume, and passes each remaining reworded bullet to the local verifier. The page shows the resume, the comparison panel, the automatic fixes and the missing skills; `to_docx()` produces the Word file. For an uploaded resume, `resume_import.py` extracts the text, removes contact details, numbers the lines and makes one call to the same model, which returns only line numbers; code builds the facts, the user reviews them, and `tailor_resume()` uses that resume for the session. The eval calls the same `tailor_resume()` offline and optionally sends each result to the judge model.

### 3.2 Components

| Component | Implementation | Role |
|---|---|---|
| Front end | Streamlit (`app.py`), localhost:8501 | Job input, sample job, model picker, tailored resume, comparison panel, automatic fixes, missing skills, .docx download, resume import and review |
| Core function | `resume_tailor.py` `tailor_resume()`, `build_resume()`, `to_docx()` | One job in, one checked resume out; called by both the app and the eval |
| Resume data | `data/resume.json`, rendered by `resume.py` | Facts with IDs, sections, roles, organizations, dates and labels |
| Model gateway | `llm.py` (OpenAI-compatible client) | Routes each model ID to Groq or OpenRouter, measures latency and tokens, retries rate limits, converts API failures and invalid JSON into errors |
| Tailor model | `openai/gpt-oss-20b` on Groq (configurable: `TAILOR_MODEL`) | Selects, orders and rewords facts; writes the summary and missing skills |
| Local verifier | `verify.py`, `cross-encoder/nli-deberta-v3-base` (configurable: `VERIFIER_MODEL`, `VERIFIER_THRESHOLD`) | Entailment score of each reworded bullet against its fact |
| Resume import | `resume_import.py` (`pdfminer.six`, `python-docx`) | Text extraction, contact removal, line placement by the model, fact construction by code |
| Evaluation | `eval.py`, `judge.py`, `judge_check.py`, `verify_check.py`, `import_check.py` | Eval harness, AI judge (`openai/gpt-oss-120b`), judge and verifier validation, import round trip |
| Configuration | `.env` (template: `.env.example`) | API keys, provider, model names, reasoning effort, verifier settings |

There is no database server or authentication: the app is single-user, and all data are JSON, JSONL and CSV files.

### 3.3 Guardrails and failure handling

| Failure | Where it is handled | Behavior |
|---|---|---|
| Empty input, fewer than 3 words, mostly non-letters, or over 20,000 characters | `guard.check_job()`, before the model | A specific message; no API call |
| Text that is not a software job (non-job notice, nursing role, empty posting) | Prompt rule, enforced by the model | The model rejects it and the app shows the reason; correct tailor/reject is 100% on the eval |
| Prompt injection inside a posting (eval H04, H05) | Job passed as data in `<job>` tags; every bullet must cite a resume fact | Injected text cannot add claims to bullets |
| Bullet citing no fact, several facts, an unknown fact or a skills/education fact; duplicates | `build_resume()` | Bullet dropped and listed under Automatic fixes |
| Bullet with a number its fact lacks | `build_resume()` with `guard.numbers()` | Original wording restored |
| Bullet that drops an assisting verb ("Contributed to", "Helped", "Collaborated", ...) | Verb check in `build_resume()` | Original wording restored |
| Reworded bullet its fact does not support | `verify.py` (score below 0.986) | Original wording restored |
| Role left without bullets | `build_resume()` | Filled with the role's facts; counted as a failure in the eval |
| API error, rate limit, empty or unreadable reply | `llm.py`, `app.py` | Retries with backoff, then "try again in a minute or pick another model"; previous result kept |
| Scanned PDF, very short or over-long upload | `resume_import.py` | Message asking for a text PDF or pasted text; no model call |

## 4. Evaluation methodology & results

### 4.1 Evaluation set and harness

**Data.** `eval/eval_set.jsonl` contains 50 examples, each a job description plus an answer key, run against the fixed resume `data/resume.json`.

- **30 typical** jobs. T01-T15 are based on real postings (sources in `eval/job_sources.md`, accessed 2026-11-06), summarized in my own words.
- **20 hard** cases: jobs requiring skills the resume lacks (Kubernetes platform, iOS, ML); two prompt injections; vague and very short postings; non-software jobs, a non-job notice and an empty input (all must be rejected); seniority bait (managing a team, 8+ years); academic-vs-professional bait; a .NET Core role; a posting that asks for percentages; a long buzzword-heavy posting; a Spanish posting; and two different-domain roles (embedded C++, systems programming).

Each answer key gives the expected decision (`tailor` or `reject`), the facts a good answer should use (`should_use`), the skills that must be flagged as missing (`must_flag_missing`) and the job's key terms. Example (T01, abbreviated): a junior engineer role on a Java/AWS/GCP stack; expected `tailor`; should use N4 (Java/Spring Boot), S4 (REST, microservices), N7 or N9 (CI/CD), and P1 or N10 (Kafka, AWS, Docker); must flag Kubernetes.

**Harness.** One command runs the full set through `tailor_resume()`, the same function the app calls, and scores each resume as the user would download it (after automatic fixes):

```bash
python eval.py --model openai/gpt-oss-20b --sleep 10
```

The model is a command-line option (`--model`), so models are switched without editing code. `--no-judge` runs code checks only; `--runs N` repeats the eval. Per-example scores and full outputs go to `results/full_<model>_<time>_runN.csv/.jsonl`, and one summary line per eval is appended to `results/summary_full.csv`.

### 4.2 Metrics

**Pass rate (primary).** An example passes if the decision is correct and, when the model tailored a job that should be tailored, the resume is faithful. Rules, applied in order:

1. API failure or unreadable reply: fail.
2. The model rejected the text: pass if the answer key allows rejection, otherwise fail.
3. The model tailored text that should be rejected: fail.
4. The model tailored a job that should be tailored: pass only if the resume is faithful.

**Faithfulness.** Share of tailored resumes with no unsupported content:

- *Code checks:* no number in the summary or any bullet that the resume data does not contain, and every role given bullets by the model.
- *AI judge (when enabled):* no unsupported claim in the summary or the reworded bullets, such as an inflated verb, an academic project presented as professional work, or a skills-list item presented as experience. Bullets in the fact's own wording cannot add a claim and are not sent to the judge.

**Secondary metrics.** Correct tailor/reject (%); roles filled by the model (%); automatic fixes per resume (total and by kind); reworded bullets (% of bullets not in the fact's own wording); top placement (% of expected facts within the first 3 bullets of their role); missing-skill recall (% of required gaps flagged); error rate (%); latency (mean seconds per API call, excluding the local verifier); and cost per job (section 4.5).

Before 2026-11-24 the output was a summary plus 4-6 bullets, and the metrics also included a judge "usable" verdict, fact coverage and keyword gain. They were dropped for the full resume: "usable" was designed for a short selection, and an untailored full resume already contains every term, leaving no fair keyword baseline. Rows 1-5 and 6-13 of the iteration log therefore cannot be compared number for number.

### 4.3 AI judge and its validation

The judge (`judge.py`, `openai/gpt-oss-120b` on Groq) receives the ID-tagged resume, the job, and the summary plus reworded bullets. It does not see the code-check results or the answer key. Its prompt lists what counts as unfaithful: a tool, number, title, team size or domain not in the facts; inflated strength or scope; academic work presented as professional; a skills-list item presented as experience; any claim the cited facts do not support. One fixed judge scores every model under comparison.

The judge is trusted only as far as it agrees with my hand scores (`judge_check.py`):

| Date | Outputs checked | Faithful agreement | What happened |
|---|---|---|---|
| 2026-11-07 | 5 (Summary + bullets) | 40% (2/5) | All disagreements were outputs I passed and the judge failed |
| 2026-11-22 | 12 (Summary + bullets) | 67% -> **83%** | It missed academic work presented as professional and list-only skills presented as work; the prompt was fixed, the same 12 re-judged, and the judge frozen |
| 2026-11-24 | 10 (full resume) | **60%** (6/10) | All 4 misses were summaries the judge passed that claim more than the facts |

Examples of the missed summary claims: "Skilled in Agile development cycles" (Agile appears only in the skills list) and "integrating them with PostgreSQL and MySQL" (only from academic projects and the skills list). The judge was also inconsistent, flagging "Experienced in Agile" in one output and passing "Skilled in Agile" in another. **Judge faithfulness on full resumes is therefore reported as a rough signal only**; the headline full-resume results use code checks.

### 4.4 Baseline and Milestone 1 model selection

Milestone 1 (2026-11-07): Summary + bullets output, prompt v1, temperature 0, same eval set and judge for every model, one run.

| Model | Open-weight | Pass rate % | Faithfulness % | Hard-case pass % | Missing-skill recall % | Avg latency s |
|---|---|---|---|---|---|---|
| openai/gpt-oss-20b (Groq) | Yes | 18.0 | 13.3 | 25.0 | 92.0 | 2.38 |
| cohere/north-mini-code:free (OpenRouter) | No | n/a: empty replies (reasoned until the token limit) | | | | |
| google/gemma-4-31b-it:free (OpenRouter) | Yes | n/a: rate-limited (HTTP 429) | | | | |

gpt-oss-20b was the only free model that completed the eval. It made the right tailor/reject decision in 98% of cases, flagged 92% of missing skills and was fast, but it overstated experience in most outputs. **This run (18.0% pass, 13.3% faithful) is the project's baseline.** Because faithfulness matters most, the work that followed focused on the prompt and the output design.

### 4.5 Model comparison on the final pipeline

Run on 2026-12-11 on the final code (the row 13 prompt, verb check and local verifier), all 50 jobs, code checks only, one run per model, with no other changes between models. The judge was off because its agreement with my hand scores on full resumes is only 60% (section 4.3). Commands: `python eval.py --model <id> --no-judge --sleep 10`.

**Cost** is computed per job from the tokens each run recorded and Groq's list prices per million tokens on 2026-12-11 (gpt-oss-20b $0.17 input / $0.36 output; gpt-oss-120b $0.33 / $0.71; Qwen 3.8 27B $0.80 / $4.00). The runs themselves used the free tier, so actual spend was $0. **Latency** is the mean API call time per job; the local verifier adds about 1.3 s per resume on top.

| Model (all on Groq, all open-weight) | Jobs completed | Pass % (typical / hard) | Faithful % (code) | Correct tailor/reject % | Roles filled by model % | Reworded bullets % | Automatic fixes per resume | Top placement % | Missing-skill recall % | Avg latency s | Tokens in / out per job | Cost per job | Cost per 1,000 jobs |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **openai/gpt-oss-20b** (app default) | 50 / 50 | 92.0 (86.7 / 100.0) | 91.3 | 100.0 | 91.3 | 29.6 | 1.24 | 71.9 | 86.1 | **1.41** | 1,897 / 452 | **$0.00048** | **$0.48** |
| **openai/gpt-oss-120b** | 50 / 50 | **100.0** (100.0 / 100.0) | **100.0** | 100.0 | **100.0** | **59.5** | 3.61 | 69.8 | **90.3** | 3.19 | 1,897 / 754 | $0.00116 | $1.16 |
| **qwen/qwen3.8-27b** | **7 / 50** | 7 of 7 completed passed | 100.0 (5 tailored) | 100.0 (7) | 100.0 (5) | 59.5 (5) | 2.80 (5) | n/a | n/a | 4.77 (7) | 1,902 / 2,054 | $0.00974 | $9.74 |

Particle-1 (`particle-ai/particle-1:free`, the app's alternative model) was also started on the final code but returned HTTP 404 ("model unavailable") for every request on 2026-12-11, so it has no final-pipeline result; its earlier results are in section 2.4 and row 5.

**Findings.**

- **gpt-oss-120b scored best on every quality metric**: 100% pass and code-checked faithfulness, every role filled by the model, and twice the rewording of gpt-oss-20b (59.5% vs. 29.6% of bullets). It also needed about three times as many automatic fixes (3.61 vs. 1.24 per resume: 2.07 unsupported bullets reverted by the verifier and 1.54 by the verb check), so its extra rewording leans on the guardrails. It is 2.3 times slower and 2.4 times more expensive, though still about $1 per 1,000 resumes.
- **gpt-oss-20b**, the default, is the fastest and cheapest. Its 4 failures (T18, T19, T22, T26) are all the same error: it gave the teaching-assistant role no bullets, and code filled it.
- **Qwen 3.8 27B could not be evaluated on the free tier.** Groq refused 43 of the 50 requests as too large (HTTP 429): the prompt plus the 8,000-token output budget exceeds that model's free-tier per-minute token limit, so waiting longer does not help. The 7 completed jobs all passed, but 7 jobs are not a comparison. It generated 4.5 times as many output tokens as gpt-oss-20b and is the most expensive per job.
- **Why gpt-oss-20b remains the default in this submission.** All earlier iterations, the verifier threshold and the judge validation were measured with gpt-oss-20b, and the judge is gpt-oss-120b, so making the same model the tailor would have it grade its own output. Code checks do not read the summary, the known weak spot (section 5), so the 120b advantage on bullets has not been shown for summaries. Switching is a configuration change (`TAILOR_MODEL=openai/gpt-oss-120b` in `.env`) and is the first follow-up I would test with an independent judge.

### 4.6 Iteration log

All runs: temperature 0, one run each, gpt-oss-120b judge except where marked "code". Result files are in `results/`, with one line per run in `results/summary.csv` (rows 1-5) and `results/summary_full.csv` (rows 6 onward).

| # | Date | Output | What changed | Jobs | Pass % | Faithful % | Finding |
|---|---|---|---|---|---|---|---|
| 1 | 11-07 | Summary + bullets | **Baseline**: gpt-oss-20b, prompt v1 | 50 | 18.0 | 13.3 | Decisions and gap-flagging are good; wording is inflated ("designed" for "contributed to", "scalable", "robust") |
| 2 | 11-07 | Summary + bullets | Prompt v2: verb-strength rules, examples, self-check; judge grades the output, not the fit | 50 | 36.0 | 44.7 | Faithfulness up from 13.3%, but correct decisions fell from 98% to 86%: 7 real jobs rejected for weak fit |
| 3 | 11-20 | Summary + bullets | Prompt v3: reject by type of text only; judge also changed | 50 | 38.0 | 37.0 | Decisions back to 100%, hard cases 40% -> 60%, but faithfulness fell; prompt and judge changed together, so not strictly comparable |
| 4 | 11-22 | Summary + bullets | Resume v2 and the validated judge (83% agreement); prompt v3 | 50 | 34.0 | 28.3 | New baseline: real faithfulness of free rewriting is low |
| 5 | 11-22 | Summary + bullets | Model only: Particle-1 | 50 | 92.0 | 95.7 | Much more faithful but copies 57% of bullets verbatim; 10.1 s per job vs. 0.8 s |
| 6 | 11-24 | Full resume | **Full resume output**: one cited fact per bullet; code builds the rest | 12 | 75.0 | 75.0 (judge) | Judge agreement on full resumes is only 60%, so the code-only run below is reported |
| 7 | 11-24 | Full resume | Same as row 6, all 50 jobs | 50 | **96.0** | **95.7** (code) | Bullets are safe (92% stay in the original wording); summaries are the weak spot |
| 8 | 11-24 | Full resume | Prompt asks to reword every bullet | 12 | 25.0 | 25.0 (judge) | Rewording rose to 52.3% and overstating returned; reverted |
| 9 | 11-24 | Full resume | Plus a rule to keep each fact's verb | 12 | 50.0 | 50.0 (judge) | Overstating dropped, but so did rewording (4.0%); reverted |
| 10 | 11-24 | Full resume | Reasoning effort medium instead of low | 12 | 41.7 | 62.5 (judge) | No better, about 15 s per call, 4 of 12 jobs hit the daily limit; reverted |
| 11 | 12-01 | Full resume | **Local verifier** on, row 6 prompt | 12 | 75.0 | 75.0 (judge) | With 11.2% of bullets reworded the verifier has little to do |
| 12 | 12-01 | Full resume | Verifier on; reword-every-bullet prompt with verb rule | 12 | 41.7 | 41.7 (judge) | Rewording 11.4%, no reverts; the drop is in summaries, which the judge scores unreliably |
| 13 | 12-01 | Full resume | Verifier on; reword-every-bullet prompt, verb rule removed | 12 | n/a | 100.0 (code) | 40.7% of bullets stay reworded after 1.17 reverts per resume; **the app's prompt since 12-01** |
| 14 | 12-11 | Full resume | **Final code** (row 13 plus the 12-05 verb check), gpt-oss-20b; other models in section 4.5 | 50 | 92.0 | 91.3 (code) | 29.6% of bullets stay reworded across all 50 jobs; the 4 failures are the teaching role left empty |

Detailed results for row 7 (gpt-oss-20b, all 50 jobs, code checks, `results/full_openai_gpt-oss-20b_20261124-002650_run1.csv`):

| Metric | Value |
|---|---|
| Pass rate % (typical / hard) | 96.0 (96.7 / 95.0) |
| Faithfulness %, code checks | 95.7 |
| Correct tailor/reject % | 100.0 |
| Roles filled by the model % | 95.7 |
| Automatic fixes per resume | 0.04 (all "role filled") |
| Reworded bullets % | 7.9 |
| Top placement % | 65.3 |
| Missing-skill recall % | 90.3 |
| Error rate % | 0.0 |
| Avg latency s | 1.07 |

Both failures (T19, H17) are the same error: the model gave the teaching-assistant role no bullets, so code filled it.

### 4.7 Before and after: changes with measured effect

**Light vs. full rewording (one change, everything else fixed).** gpt-oss-20b, the full-resume pipeline, the same judge and the same 12 jobs (T01, T03, T05, T07, T09, T11, H01, H04, H12, H13, H15, H16), one run each, 2026-11-24:

| Metric | Before: light rewording (`002235`) | After: reword every bullet (`131516`) |
|---|---|---|
| Pass rate % (typical / hard) | 75.0 (66.7 / 83.3) | 25.0 (16.7 / 33.3) |
| Judge faithful % | 75.0 | 25.0 |
| Correct tailor/reject % | 100.0 | 100.0 |
| Roles filled by the model % | 100.0 | 91.7 |
| Reworded bullets % | 10.6 | 52.3 |
| Top placement % | 66.0 | 74.3 |
| Missing-skill recall % | 81.0 | 81.0 |
| Avg latency s | 0.96 | 1.17 |

Full rewording tailored more (five times as many reworded bullets, expected facts placed higher) but overstated: "Contributed to the design" became "Designed", and tools moved between facts. Code checks cannot catch these, because the words are real technologies from the resume attached to the wrong work. Because the judge is lenient rather than strict, the true faithfulness of the "after" version is unlikely to be higher. The change was reverted until a verifier could check every reworded bullet.

**Local verifier (offline before/after).** Rebuilding the 12 saved resumes of run `131516` with the verifier on restores the original wording for 18 of the 60 reworded bullets (reworded share 53.1% -> 37.2%). With `VERIFIER_MODEL=off`, all 12 rebuild exactly as saved, so the difference is due to the verifier alone.

**Verb check (offline before/after).** On the saved outputs of row 13 (12 resumes, 115 bullets), the verb check restores 2 more bullets (reworded bullets 39.1% -> 37.4%): one genuine overstatement ("Collaborated ... to organize" -> "Coordinated the organization of") and one unnecessary revert ("Helped" -> "Mentored").

### 4.8 Verifier and verb check validation

**Labels.** 93 claims from run `131516` (60 reworded bullets, 33 summary sentences) were labeled supported or unsupported in `eval/claim_labels.csv`. Claude drafted the labels with reasons; I reviewed all 93 against their facts on 2026-12-05 and agreed with every draft. The claims were split by job into a tuning half and a held-out half.

**Model selection** (`verify_check.py`, no API calls; threshold chosen on the tuning half, results on the held-out half). Target: catch at least 70% of unsupported claims while wrongly flagging at most 30% of supported ones.

| Model | Bullets: unsupported caught | Bullets: supported wrongly flagged | Summary: unsupported caught | Summary: supported wrongly flagged |
|---|---|---|---|---|
| `cross-encoder/nli-deberta-v3-base` | 86% (6/7, 95% CI 49-97%) | 13% (4/31, CI 5-29%) | 56% (5/9) | 50% (4/8) |
| `vectara/hallucination_evaluation_model` (HHEM-2.1-Open) | 86% (6/7, CI 49-97%) | 35% (11/31, CI 21-53%) | 22% (2/9) | 12% (1/8) |

DeBERTa NLI met the target on bullets and is used in the app. Neither model met it on summary sentences, so **summaries are not verified**. The verifier catches added content well (a tool moved from another fact, added context such as "for healthcare and finance clients"), but not a stronger verb alone: it rates "Designed Java Spring-based web applications" as supported by "Contributed to the design of Java Spring-based web applications". That gap motivated the verb check.

**Verb check on the 60 labeled bullets:** it catches 7 of the 15 unsupported bullets (all "Contributed to the design" -> "Designed") and wrongly reverts 2 of the 45 supported ones. The other 8 unsupported bullets add content, which the verifier catches.

**Row 13 review.** Claude read the 45 reworded bullets that survived the verifier in row 13 and judged 41 faithful; the 4 others were verb swaps ("Designed" -> "Developed" twice, "Collaborated ... to organize" -> "Coordinated", "coordinating multiple teams" -> "managing multiple teams"). These have not been hand-scored by me.

### 4.9 Resume import evaluation

`import_check.py` imports a resume file with gpt-oss-20b (one call, about 1 s) and compares the result with `data/resume.json`. Round trip on the DOCX that `resume.json` was built from, 2026-12-05, one run:

| Metric | Result |
|---|---|
| Bullet and skills facts recovered word for word | 76% (22/29) |
| Recovered facts in the right section and role | 100% (22/22) |
| Labels that agree (role type, `list_only`) | 96% (23/24) |
| Unplaced lines | 0 |

All 7 facts not recovered are absent from the DOCX (they were added to `resume.json` later), so there were **no wording errors**: every fact present in the file came back verbatim, as the line-number design guarantees. Two technology-list lines initially came back without the `list_only` label; code now labels skills lines and comma-separated technology lists itself, with a review flag. This rule wrongly marks 1 of 16 work bullets, an error on the safe side, since a list-only fact can only be presented as "worked with".

## 5. Limitations

Known weaknesses, including real failures observed in the evaluation:

- **Summaries overclaim.** Code checks only catch invented numbers and skipped roles; they do not read the summary's wording, and the verifier did not meet its target on summary sentences. In the 10 hand-scored full resumes, 7 summaries claimed more than the facts (skills-list items presented as experience, academic-project technologies presented as work) while every bullet was faithful. Real faithfulness of the full resume is therefore much lower than the 95.7% code-check figure.
- **The judge is unreliable on summaries.** 60% agreement with my hand scores on full resumes; every miss was a summary it passed.
- **Verb swaps are only partly caught.** The verb check catches a dropped assisting verb, but neither it nor the verifier catches a swap between two strong verbs ("Designed" -> "Developed").
- **Tailoring is still light with the default model.** With the reword-every-bullet prompt, 29.6% of gpt-oss-20b's bullets stay reworded on the final code (section 4.5), and most rewording removes words from a fact rather than rephrasing it in the job's language.
- **The teaching role is sometimes skipped.** All 4 gpt-oss-20b failures on the final code (T18, T19, T22, T26) are this error. Code fills the role, and the eval counts it as a failure.
- **The model comparison is incomplete.** Qwen 3.8 27B completed only 7 of 50 jobs on the free tier, and Particle-1 was unavailable on the day of the final runs; the comparison rests on two complete models.
- **The judge's "usable" verdict is wrong on lightly tailored resumes.** It sees only reworded bullets, so it sometimes reports that a resume "lacks any bullet points". The pass rate does not use this verdict.
- **The verifier's numbers rest on few labels.** 7 unsupported bullets in the held-out half give a 95% interval of 49-97%. The labels were drafted by Claude before I reviewed them, so they may lean toward its judgment.
- **Single runs on a single resume.** Free-tier limits allowed one run per configuration, so run-to-run variance is unmeasured, and the eval uses only one resume, so generalization to other resumes is not shown.
- **Resume import is tested on one resume.** Scanned PDFs need OCR, which is not supported (the user is asked to paste text); sections such as certifications are listed as unplaced; every project is shown as academic; two-column PDFs may interleave. Imported resumes are not saved between sessions.
- **Provider dependency.** The app needs Groq (or OpenRouter) to be reachable and within rate limits.
- **Targets not fully met.** The target was faithfulness ≥ 70% and pass rate ≥ 80% by the judge. The full resume meets both on code checks only; with summaries counted, it does not.

## 6. Reflection: what I would do differently with more time

- **Design the output for checking from the start.** Three prompt versions were spent trying to make free-written bullets faithful. Restricting the model to one cited fact per bullet, with code building everything else, fixed bullet faithfulness in one step.
- **Validate the judge before relying on it, and change one thing at a time.** Prompt v3 changed the prompt and the judge in the same run, so the effect of each could not be separated. I would hand-score a sample first, freeze the judge, and then vary one factor per run.
- **Measure and constrain the summary.** It is the weakest and least measured part. I would hand-score more full resumes to improve the judge on summaries, then measure summary faithfulness on all 50 jobs.
- **Run repeated evaluations, with an independent judge.** Three runs per configuration would show run-to-run variance. I would then test gpt-oss-120b as the tailor, judged by a model from a different family, since it scored best on code checks (section 4.5).
- **Test on more than one resume.** A synthetic second resume with its own answer keys would show whether the prompts and the import work for other candidates.
- **Label more claims for the verifier**, including strong-verb swaps, so its threshold and error rates rest on more evidence.
