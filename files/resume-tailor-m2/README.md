# Resume Tailor

Given a job description and my resume, this tool tailors my whole resume to the job (downloadable as .docx) using only my real experience, and flags the skills the job asks for that my resume doesn't support.

## Install

```bash
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
```

Edit `.env`:

```
LLM_PROVIDER=groq                       # default provider: groq (free tier) or openrouter
GROQ_API_KEY=your_key_here
OPENROUTER_API_KEY=your_key_here        # only needed for models ending in ":free"
TAILOR_MODEL=openai/gpt-oss-20b         # model the app and eval use by default
JUDGE_MODEL=openai/gpt-oss-120b         # fixed AI judge
TAILOR_REASONING_EFFORT=low             # reasoning models only; saves tokens
VERIFIER_MODEL=cross-encoder/nli-deberta-v3-base   # local wording check; "off" disables it
VERIFIER_THRESHOLD=0.986                # a bullet scoring below this goes back to my wording
```

The verifier is a local model, not an API call: `pip install` adds PyTorch and Transformers, and the first **Tailor** click downloads the model once (about 740 MB) and runs it on this machine.

Model IDs ending in `:free` (OpenRouter's free models) always go to OpenRouter; every other model uses `LLM_PROVIDER`. So the tailor and the judge can run on different providers.
Model IDs: https://console.groq.com/docs/models (Groq) or https://openrouter.ai/models (OpenRouter).
Free-tier limits: https://console.groq.com/settings/limits and https://openrouter.ai/docs/api/reference/limits.

## Run the app

```bash
streamlit run app.py
```

It opens at http://localhost:8501.

1. The sidebar shows the active resume: the default `data/resume.json`, or your own. To use your own, open **Use your own resume**, upload a PDF or DOCX (or paste the text) and click **Import**, then check and fix it in **Review your imported resume** and click **Use this resume** (see "Import a resume" below).
2. Paste a job description (or click **Try a sample job**) and click **Tailor**.
3. You get the whole resume tailored to the job, with **Download .docx**. Each bullet rewrites one fact (its ID is shown in gray); the model picks, orders and rewords facts, and code fills in titles, employers, dates, education and skill lines from the active resume.
4. **Compare each bullet with your fact** says how many bullets use your original wording, shows only the reworded ones next to their fact (words the bullet adds are highlighted, words of the fact it leaves out are struck through) and lists the unchanged ones by ID. **Automatic fixes** lists anything the code checks or the wording check dropped or put back to your own wording.
5. **Not on your resume** lists the job's requirements your resume doesn't support (a private note).

Free OpenRouter models can take 10-40 s; the app keeps the last result while you download.

Bad input gets a message, not a crash: an empty box or a few random characters are stopped before any model call (`guard.py`), a non-software or non-job text is rejected by the model with a reason, and an API failure shows "try again". After the model, code drops a bullet that cites no fact, several facts, an unknown fact or a skills/education fact, and puts a bullet back to your own wording when it has a number its fact lacks or drops the "Contributed to" / "Helped"-style verb its fact opens with. Then a local entailment model (`verify.py`) scores every reworded bullet against the fact it cites, and a bullet the fact doesn't support also goes back to your own wording. The summary is not checked this way (see REPORT.md).

## Import a resume

`resume_import.py` turns a PDF, a DOCX or pasted text into the same shape as `data/resume.json`:

1. Code extracts the text (`pdfminer.six` for PDF, `python-docx` for DOCX). A scanned PDF, a very short text or more than 20,000 characters gets a message and no model call.
2. Code removes emails, phone numbers and links, so the model never sees them, and pre-fills them as contact fields.
3. Code numbers the lines. One model call (`TAILOR_MODEL`) returns which lines form each fact and where each belongs, plus heading details (title, employer, dates, degree). It never writes a fact.
4. Code copies every fact word for word from its lines and assigns the IDs. It keeps a heading detail only when it appears in its own lines, and lists every line it couldn't place.
5. Code marks every skills line as a technology list, and a role fact too when it is a list of short comma-separated names (flagged, so you can untick it).
6. In the app you review everything (facts, role type work/teaching, the "only lists technologies" box, contact fields) and click **Use this resume**. Projects are shown as academic projects.

The imported resume lives only in the browser session: nothing is saved, a reload brings back `data/resume.json`, and the eval always uses `data/resume.json`.

Check the import against your own resume data (one model call, no judge):

```bash
python import_check.py --file ~/path/to/your_resume.docx
```

It prints the share of facts recovered word for word, the share in the right section and role, label agreement and unplaced lines, then every mismatch to read.

## Core function

`resume_tailor.py` -> `tailor_resume(job_description, model=None)` sends my resume facts (`data/resume.json`, rendered as ID-tagged text by `resume.py`) and one job description to an LLM. The model only picks, orders and rewords facts, one fact per bullet; `build_resume()` adds everything else from `resume.json`, checks every bullet and returns:

```json
{"status": "ok", "model": "...", "latency_s": 1.0,
 "resume": {"summary": "...", "experience": [{"position": "...", "bullets": [{"text": "...", "source": "N4"}]}],
            "projects": [...], "skills": [...], "education": [...], "activities": [...],
            "missing_skills": ["Kubernetes"], "notes": ["..."], "fixes": [{"kind": "new_number", "fact": "N7"}]}}
```

The model is a setting (model= or TAILOR_MODEL), never hard-coded. The app and the eval both call this function, so the eval scores measure the app.

Try it on one job from the terminal (writes tailored_resume.docx):

```bash
python resume_tailor.py my_job.txt
```

## Run the eval (one command)

```bash
python eval.py --model openai/gpt-oss-20b --sleep 10
```

It runs `tailor_resume()`, the same function the app calls, on the 50 examples and scores each resume as you would download it (after the automatic fixes).
Switch models with `--model` only. Quick test first: `python eval.py --model <id> --limit 5`.
For the final comparison add `--runs 3`.

Each full resume can use up to 8,000 output tokens (plus a judge call), so all 50 examples may not fit one day's free-tier limit: run subsets with `--limit` or `--only` and spread them over several days.

| Option | Meaning |
|---|---|
| `--model` | model to evaluate (default `TAILOR_MODEL`) |
| `--judge-model` | AI judge model (default `JUDGE_MODEL`); keep it the same for every model you compare |
| `--no-judge` | code checks only (no judge calls) |
| `--runs` | repeat the full eval N times (default 1) |
| `--sleep` | seconds between calls; free tiers need 3-15 to stay under per-minute limits |
| `--limit` / `--only T01,H04` | run a subset |

It prints, as mean and range across runs:

- **Pass rate** (overall, typical, hard): correct tailor/reject, and for a tailored job, faithful.
- **Faithfulness**: no number the resume doesn't have (summary included), every role given bullets by the model, and, with the judge on, no unsupported claim in the summary or the reworded bullets. Bullets in your own wording aren't sent to the judge. **Judge faithful** is the judge's verdict alone.
- **Correct tailor/reject**, **roles filled by the model**, **automatic fixes per resume** (total and by kind), **reworded bullets**, **top placement** (expected facts within the first 3 bullets of their role), **missing-skill recall**, **error rate** and **latency**.

Then the examples that failed. Per-example scores (.csv) and full outputs, with what the judge saw (.jsonl), go to `results/full_<model>_<time>_runN.*`; one line per eval is appended to `results/summary_full.csv`. `results/summary.csv` and the older result files are the earlier Summary + bullets eval, kept as history.

## Check the AI judge against my own scores

1. `python make_scoring_sheet.py --results results/full_<file>_run1.jsonl --tag full --n 10` writes a scoring sheet and a blank CSV (use a new tag each time; it won't overwrite existing scores).
2. Fill `eval/human_scores_<tag>.csv` (my_faithful yes/no, plus a note).
3. `python judge_check.py --results results/<file>_run1.jsonl --human eval/human_scores_<tag>.csv`

## Check the local verifier against labeled claims

```bash
python verify_check.py --model cross-encoder/nli-deberta-v3-base
```

No API calls. It scores the model on `eval/claim_labels.csv` (reworded bullets and summary sentences labeled supported or unsupported), picks the threshold on the `tune` rows and reports, on the `held_out` rows, the share of unsupported claims caught and of supported claims wrongly flagged.

## Files

```
app.py                 web app (Streamlit)
resume_import.py       resume import: text extraction, contact removal, line placement (one model call), building the data
import_check.py        round-trip check of the import against data/resume.json
resume_tailor.py       core function: full-resume tailoring, code checks and .docx export (measured by the eval)
guard.py               guardrails: input check before the model, code checks after it
verify.py              local entailment model: does a fact support a reworded bullet? (no API call)
verify_check.py        verifier vs. the labeled claims
eval/claim_labels.csv  93 reworded bullets and summary sentences labeled supported / unsupported
judge.py               AI judge (fabrication check; its usable verdict is stored, not scored)
llm.py                 API call helper (Groq or OpenRouter, chosen per model) and model settings
eval.py                eval script
judge_check.py         judge vs. my scores
make_scoring_sheet.py  builds a hand-scoring sheet from a results file
data/resume.json       my resume: every fact with its ID, plus section, type, organization and dates
resume.py              loads data/resume.json and renders the ID-tagged fact text the tailor and judge read
eval/eval_set.jsonl    50 examples (30 typical, 20 hard)
eval/job_sources.md    links for the postings T01-T15 are based on
eval/human_scores*.csv my hand scores for judge validation
REPORT.md              project report
```
