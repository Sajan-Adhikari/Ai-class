"""Local wording check: does a resume fact support a reworded claim? No API call.

An entailment model scores each (premise, claim) pair from 0 (unsupported) to 1 (supported).
build_resume() checks each reworded bullet against the one fact it cites and reverts it
when the score is below the threshold. Summary sentences are not checked in the app: no
candidate model met the bar on them (see REPORT.md); verify_check.py still reports them,
against every fact that is not a [list only] fact.

The model and threshold are settings (VERIFIER_MODEL, VERIFIER_THRESHOLD in .env);
VERIFIER_MODEL=off disables the check. verify_check.py scores a model against
eval/claim_labels.csv; the defaults below are the model and threshold it chose.
"""
import functools
import os

from dotenv import load_dotenv

from resume import all_facts

load_dotenv()

MODEL = os.getenv("VERIFIER_MODEL", "cross-encoder/nli-deberta-v3-base")
THRESHOLD = float(os.getenv("VERIFIER_THRESHOLD", "0.986"))
# Models that ship their own loading code run it only at a revision that has been read.
PINNED = {"vectara/hallucination_evaluation_model": "de9a5e6ba9ba49531a022dba17e35ffeb2a6fad8"}
BATCH = 8


@functools.cache
def load(model_id):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    if model_id in PINNED:
        model = AutoModelForSequenceClassification.from_pretrained(
            model_id, trust_remote_code=True, revision=PINNED[model_id])
        return lambda pairs: model.predict(pairs).tolist()

    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForSequenceClassification.from_pretrained(model_id).eval()
    entailment = {k.lower(): v for k, v in model.config.label2id.items()}["entailment"]

    def predict(pairs):
        enc = tokenizer([p for p, _ in pairs], [c for _, c in pairs], return_tensors="pt",
                        padding=True, truncation=True, max_length=512)
        with torch.no_grad():
            return torch.softmax(model(**enc).logits, -1)[:, entailment].tolist()
    return predict


def support(pairs, model_id=None):
    """Scores for (premise, claim) pairs: near 1 = the premise supports the claim."""
    predict = load(model_id or MODEL)
    return [s for i in range(0, len(pairs), BATCH) for s in predict(pairs[i:i + BATCH])]


def summary_premise(data):
    return ". ".join(f["text"] for f in all_facts(data).values() if not f.get("list_only")) + "."
