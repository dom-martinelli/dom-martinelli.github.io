"""The reconciliation page lists real disagreements and nothing else.

Each false match below was live on the page until 2 January 2027.
"""
import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("recon", REPO / "scripts" / "build_reconciliation_data.py")
recon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recon)


def copy(key, *choices):
    return {"k": key, "o": dict(zip("ABCDE", choices))}


def test_same_opening_different_question():
    rows = [
        copy("C", "Roth spot", "Osler's nodes", "Aschoff nodules", "Positive blood culture"),
        copy("B", "Osler's nodes", "Spider naevi", "Splenomegaly", "Finger clubbing"),
    ]
    assert recon.classify(rows) == "different_question"


def test_same_answer_spelled_twice():
    rows = [copy("B", "Warm HCl", "Sandblasting"), copy("B", "Warm HCl", "Sand blasting")]
    assert recon.classify(rows) == "wording_variant"


def test_near_identical_choices_are_still_a_disagreement():
    drugs = ("Hyperkalemia", "Hypokalemia", "Hyponatremia")
    assert recon.classify([copy("A", *drugs), copy("B", *drugs)]) not in recon.SET_ASIDE
    assert recon.classify([copy("A", "350 mg", "1 g"), copy("A", "35 mg", "1 g")]) != "wording_variant"


def test_published_report_is_english_and_adds_up():
    report = json.loads((REPO / "tools" / "data" / "reconciliation.json").read_text())
    for case in report["cases"] + report["set_aside"]:
        assert not any(recon.TRANSLATED_RUN.search(r["source_url"] or "") for r in case["rows"])
    assert not {c["cause"] for c in report["cases"]} & recon.SET_ASIDE
    r = report["repeats"]
    parts = ("every_copy_agrees", "letter_differs_same_answer", "answer_differs", "set_aside")
    assert sum(r[k] for k in parts) == r["stems_appearing_more_than_once"]
