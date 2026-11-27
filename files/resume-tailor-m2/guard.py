"""Guardrails around tailor_resume(): plain code, no model calls.

check_job()     runs BEFORE the model: empty, too short, too long or non-text input gets a
                friendly message and never reaches the API.
numbers() and resume_numbers() run AFTER the model: build_resume() reverts a bullet with a
                number its fact lacks, and eval.py checks the whole downloaded resume. Numbers
                are compared with what the owner wrote in resume.json, never with the rendered
                prompt text, whose fact IDs and version header would excuse invented numbers.
"""
import re

MIN_WORDS = 3          # "Java dev. Spring. Remote." (eval H07) is short but real; fewer is junk
MAX_CHARS = 20000      # a very long paste is almost always several pages, not one job


def check_job(text):
    """Return a message for the user if the input should not be sent to the model, else None."""
    text = (text or "").strip()
    if not text:
        return "Paste a job description first."
    if len(text) > MAX_CHARS:
        return f"That is {len(text):,} characters. Paste one job description (under {MAX_CHARS:,})."
    words = re.findall(r"[^\W\d_]{2,}", text)          # words of 2+ letters, any language
    if len(words) < MIN_WORDS:
        return ("That is too short to be a job posting. Paste the full job description: "
                "the role, what you would do and the skills it asks for.")
    letters = sum(ch.isalpha() for ch in text)
    if letters / len(text) < 0.5:
        return "That doesn't look like text from a job posting. Paste the job description itself."
    return None


def numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text))


NOT_CONTENT = ("id", "version", "contact", "type")   # resume.json keys whose digits are not resume numbers


def resume_numbers(data):
    """Every number the owner wrote in the resume data: fact texts and entry fields such as
    dates and GPA. Fact IDs (N8, K12), the version, contact details and type tags never count,
    so an invented "team of 8" is not excused by a fact called N8."""
    found = set()

    def walk(value):
        if isinstance(value, str):
            found.update(numbers(value))
        elif isinstance(value, dict):
            for key, v in value.items():
                if key not in NOT_CONTENT:
                    walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(data)
    return found
