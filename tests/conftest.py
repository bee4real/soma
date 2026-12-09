import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    from soma import config, db
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setattr(config, "COURSES_DIR", tmp_path / "courses")
    monkeypatch.setattr(config, "DB_FILE", tmp_path / "soma.db")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(config, "RUNNING_FILE", tmp_path / ".running.json")
    db._local.__dict__.clear()
    db._ready["path"] = None
    config.ensure_dirs()
    yield tmp_path


class FakeBrain:
    """Stands in for Gemini/Ollama: answers by kind of request."""
    def __init__(self):
        self.calls = []

    def __call__(self, prompt, system="", images=None, web=False, as_json=False, history=None, temperature=None):
        self.calls.append({"prompt": prompt, "system": system, "images": images, "web": web, "as_json": as_json})
        if system.startswith("You are an editor"):
            return {"text": "Rewritten: " + prompt, "sources": [], "brain": "fake"}
        if as_json and "questions" in prompt and "mark" not in system:
            qs = [{"type": "mcq", "question": "What is a Type I error?", "options": ["Rejecting a true null", "Accepting a false null", "A typo", "None"],
                   "answer": "Rejecting a true null", "explanation": "By definition.", "topic": "Hypothesis tests", "source": "S1"},
                  {"type": "tf", "question": "The p-value is a probability.", "options": ["True", "False"], "answer": "True",
                   "explanation": "Yes.", "topic": "p-values", "source": "S1"},
                  {"type": "short", "question": "Define alpha.", "answer": "The significance level", "explanation": "", "topic": "Hypothesis tests"}]
            return {"text": json.dumps({"questions": qs}), "sources": [], "brain": "fake", "data": {"questions": qs}}
        if as_json and "marks" in prompt:
            d = {"marks": [{"n": 1, "correct": True, "feedback": "Right."}]}
            return {"text": json.dumps(d), "sources": [], "brain": "fake", "data": d}
        if as_json and "cards" in prompt:
            d = {"cards": [{"front": "Type I error?", "back": "Rejecting a true null", "topic": "Tests"}, {"front": "Alpha?", "back": "Significance level", "topic": "Tests"}]}
            return {"text": json.dumps(d), "sources": [], "brain": "fake", "data": d}
        srcs = [{"title": "Wiki", "url": "https://en.wikipedia.org/wiki/Type_I_error"}] if web else []
        return {"text": "A Type I error means rejecting a true null hypothesis [S1]. " + "More detail. " * 30 + ("[W1]" if web else ""),
                "sources": srcs, "brain": "fake"}


@pytest.fixture
def fake_brain(monkeypatch):
    from soma import brain
    fb = FakeBrain()
    monkeypatch.setattr(brain, "ask", fb)
    return fb
