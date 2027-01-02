"""Find questions that two medical benchmarks answer differently, and say why.

The substrate is the live medical benchmark disease index, which already holds
every indexed item's question text, options, answer key and a source URL
pinned to a git SHA or a GCS run:

    https://dom-martinelli.github.io/medical-benchmark-disease-index/demo/data/explorer.json

That page is the catalog of 60 benchmarks. This script reads its item shards,
groups items by question identity, and for every group whose copies carry more
than one answer assigns the discrepancy a cause.

The output column is a cause, not a verdict. "Option B is correct" is a
clinical assertion; "MMLU-Pro expanded this item from 4 options to 10 and a
downstream copy dropped one, so the letters no longer line up" is a finding
anyone can re-derive from the two URLs. Only the cases no mechanical cause
explains are passed to a human, which is what the hand-check interface is for.

    python3 scripts/build_reconciliation_data.py
    python3 scripts/build_reconciliation_data.py --cache ~/.cache/disease-index

Standard library only, so this runs anywhere the index is reachable.
"""
from __future__ import annotations

import argparse
import collections
import difflib
import gzip
import json
import re
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BASE = "https://dom-martinelli.github.io/medical-benchmark-disease-index/demo/data/"
OUT = REPO / "tools" / "data" / "reconciliation.json"

# A stem shorter than this cannot identify an item. "Which of the following is
# true" is shared by five benchmarks asking five unrelated questions, and
# grouping on it manufactures disagreements that do not exist.
MIN_STEM_WORDS = 8

# Two answer strings this similar are the same answer written twice, not a
# disagreement: a plural, a hyphen, a translation revised by one word.
SAME_ANSWER_RATIO = 0.85

# The index drops a question written in another language, but HELM's African
# MMLU release leaves some questions in English and translates only the
# choices, so those rows get through. Its run names carry the language.
TRANSLATED_RUN = re.compile(r"[:,]lang=(?!en\b)")

# The reason codes the index publishes, in the words of its selection rules.
EXCLUSION_REASONS = {
    "preprint_only": "the source paper is only a preprint",
    "source_paper_unverified": "the source paper has not been verified by hand yet",
    "not_english": "the questions are not in English",
    "not_closed_ended": "the answers are free text, so there is no single key to compare",
    "not_patient_question": "the items are not questions about a patient or clinical knowledge",
    "needs_image": "the questions need an image",
    "credentialed_data": "the source data needs credentialed access",
    "text_not_licensed": "the licence does not allow the question text to be shown",
}


# ---------------------------------------------------------------------------
# reading the index
# ---------------------------------------------------------------------------


def fetch(url: str, cache: Path | None) -> bytes:
    if cache:
        local = cache / url.rsplit("/", 1)[-1]
        if local.exists():
            return local.read_bytes()
    raw = urllib.request.urlopen(url, timeout=180).read()
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
        (cache / url.rsplit("/", 1)[-1]).write_bytes(raw)
    return raw


def load_index(cache: Path | None) -> tuple[dict, list[dict]]:
    manifest = json.loads(fetch(BASE + "explorer.json", cache))
    shards = manifest.get("item_shards") or []
    if not shards:
        raise SystemExit("the index published no item shards; nothing to read")

    def one(name: str) -> list[dict]:
        raw = fetch(BASE + name, cache)
        body = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        return json.loads(body)

    with ThreadPoolExecutor(6) as pool:
        items = [row for part in pool.map(one, shards) for row in part]

    # A shard count that does not match the published denominator means the
    # read was short, and a short read looks exactly like a clean dataset.
    expected = (manifest.get("denominators") or {}).get("n_indexed")
    if expected and len(items) != expected:
        raise SystemExit(
            f"read {len(items)} items but the index publishes n_indexed={expected}; refusing to report on a partial read"
        )
    return manifest, items


# ---------------------------------------------------------------------------
# question identity
# ---------------------------------------------------------------------------


def norm(text: object) -> str:
    """Lowercase and drop punctuation, keeping letters of every script.

    The obvious `[^a-z0-9 ]` version deletes non-Latin text entirely. The index
    carries translated MMLU items, so an Amharic or Igbo answer normalised that
    way becomes the empty string, and an empty string then reads as a truncated
    option. Keep anything Unicode calls a letter or a number instead.
    """
    t = unicodedata.normalize("NFKC", str(text or "")).casefold()
    kept = [ch if (ch.isalnum() or ch.isspace()) else " " for ch in t]
    return re.sub(r"\s+", " ", "".join(kept)).strip()


def script_of(text: str) -> str:
    """The dominant writing system of a string, as a crude Unicode block name."""
    names = collections.Counter()
    for ch in text:
        if not ch.isalpha():
            continue
        try:
            names[unicodedata.name(ch).split()[0]] += 1
        except ValueError:
            continue
    return names.most_common(1)[0][0] if names else ""


def strip_enum(text: object) -> str:
    """Drop a leading option letter, keeping the English article "A ".

    The naive pattern ^[a-e][.)\\t ]+ eats the first word of "A diffuse
    proliferation of...", which then stops matching its own option.
    """
    return re.sub(r"^([a-e])[.)\t]+\s*", "", str(text).strip(), flags=re.I)


def answer_text(item: dict) -> str:
    key, options = item.get("k"), item.get("o") or {}
    if key and key in options:
        return str(options[key])
    shown = str(item.get("a") or "")
    return shown.split(" · ", 1)[1] if " · " in shown else shown


# ---------------------------------------------------------------------------
# the cause ladder: first match wins, so every case lands in exactly one class
# ---------------------------------------------------------------------------

CAUSES = [
    (
        "blank_option",
        "One copy's keyed option is blank, so the answer cannot be read from that copy at all.",
    ),
    (
        "truncated_option",
        "One copy's keyed option is the beginning of the other's and stops mid-answer, so the text was cut off somewhere in the release chain.",
    ),
    (
        "translated_copy",
        "The copies are the same item in different languages, so the answers are not comparable as text. The translation itself may still be wrong, which is a separate question.",
    ),
    (
        "wording_variant",
        "The two answers are the same answer written twice: a plural, a hyphen, a word reordered.",
    ),
    (
        "different_question",
        "The copies share their wording, but none of them offers another copy's answer, so they are different questions that open the same way.",
    ),
    (
        "option_set_changed_between_releases",
        "A release added or removed choices. Because leaderboards score by letter, every option after the change points at something else.",
    ),
    (
        "needs_a_source",
        "No mechanical cause accounts for it. The copies offer the same choices and name different ones, so a human or a fetched source has to settle it.",
    ),
]


# Matched on wording, but not a disagreement about the answer. These are counted
# and listed on the page so that nothing leaves the total without a reason.
SET_ASIDE = {"translated_copy", "wording_variant", "different_question"}


def contradicts(rows: list[dict]) -> bool:
    """True when some copy offers another copy's answer and keys a different one.

    "Which of the following is not a feature of infective endocarditis" is asked
    by two benchmarks with two sets of choices and two correct answers. Neither
    copy offers the other's answer, so neither key says the other is wrong.
    """
    sides = [
        (norm(strip_enum(answer_text(r))), {norm(strip_enum(v)) for v in (r.get("o") or {}).values()}) for r in rows
    ]
    return any(a != b and b in offered for a, offered in sides for b, _ in sides)


def classify(rows: list[dict]) -> str:
    raw = [strip_enum(answer_text(r)) for r in rows]
    answers = sorted({norm(a) for a in raw})

    if any(not a for a in answers):
        return "blank_option"

    # A truncation is one answer being a strict prefix of another, not merely a
    # short one: "30" and "32" are two tooth numbers, both complete.
    for short in answers:
        for long in answers:
            if short != long and long.startswith(short) and len(long) - len(short) >= 6:
                return "truncated_option"

    if len({script_of(a) for a in raw if script_of(a)}) > 1:
        return "translated_copy"

    # A copy that offers both answers treats them as two choices, however alike
    # they look: hyperkalemia and hypokalemia are one letter pair apart.
    if not contradicts(rows):
        same_numbers = len({tuple(re.findall(r"\d+", a)) for a in answers}) == 1
        if same_numbers and all(
            difflib.SequenceMatcher(None, answers[0], a).ratio() > SAME_ANSWER_RATIO for a in answers[1:]
        ):
            return "wording_variant"
        return "different_question"

    sets = [{norm(strip_enum(v)) for v in (r.get("o") or {}).values()} for r in rows]
    if len({len(s) for s in sets}) > 1:
        return "option_set_changed_between_releases"
    return "needs_a_source"


def exclusion_reason(raw: object) -> str:
    """"needs_image, preprint_only" or "text_not_licensed · detail", in words."""
    codes, _, detail = str(raw or "").partition(" · ")
    words = "; ".join(EXCLUSION_REASONS.get(c.strip(), c.strip()) for c in codes.split(",") if c.strip())
    return f"{words}. {detail}" if detail else words


def row_out(item: dict) -> dict:
    options = item.get("o") or {}
    return {
        "id": item.get("id"),
        "benchmark": item.get("s"),
        "families": item.get("bm") or [],
        "key": item.get("k"),
        "answer": answer_text(item),
        "options": options,
        "n_options": len(options),
        "source_url": item.get("url"),
        "license_url": item.get("lic"),
        "scorer": item.get("e"),
        "reference": item.get("ref"),
        "evidence": item.get("ev"),
        "format": item.get("f"),
        "setting": item.get("g"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", type=Path, help="keep the downloaded shards here so a rerun is instant")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)

    manifest, items = load_index(args.cache)
    print(f"read {len(items)} indexed items from the live disease index")

    keyed = [i for i in items if i.get("k") and (i.get("o") or {})]

    # An item that needs an image is not identified by its question text. One
    # panoramic-radiograph stem is shared by 491 different radiographs, so
    # grouping those on the stem manufactures 32 disagreements that are really
    # 32 different patients. The index flags these per item, not per benchmark,
    # which matters: MedQA and MedMCQA each carry a handful of image items
    # inside sets that are otherwise textual.
    textual = [i for i in keyed if not i.get("img")]
    image_held_back = len(keyed) - len(textual)
    comparable = [i for i in textual if not TRANSLATED_RUN.search(str(i.get("url") or ""))]
    translated_held_back = len(textual) - len(comparable)

    groups: dict[str, list[dict]] = collections.defaultdict(list)
    for item in comparable:
        stem = norm(item.get("q"))
        if len(stem.split()) < MIN_STEM_WORDS:
            continue
        groups[stem].append(item)
    repeated = {s: g for s, g in groups.items() if len(g) > 1}

    # A control: if a term that is certainly present matches nothing, the
    # normaliser is broken and every count below is a false negative.
    control = sum(1 for i in items if "patient" in norm(i.get("q")))
    if control == 0:
        raise SystemExit("control term 'patient' matched no stem; the matcher is broken, not the data")

    agree = letter_only = letter_only_optcount = 0
    cases, set_aside = [], []
    for stem, rows in repeated.items():
        letters = {r.get("k") for r in rows}
        answers = {norm(strip_enum(answer_text(r))) for r in rows}
        if len(answers) == 1:
            if len(letters) == 1:
                agree += 1
            else:
                letter_only += 1
                if len({len(r.get("o") or {}) for r in rows}) > 1:
                    letter_only_optcount += 1
            continue
        cause = classify(rows)
        benchmarks = sorted({r.get("s") for r in rows})
        (set_aside if cause in SET_ASIDE else cases).append(
            {
                "cause": cause,
                "stem": next(r.get("q") for r in rows),
                "benchmarks": benchmarks,
                "cross_benchmark": len(benchmarks) > 1,
                "answers": sorted({answer_text(r) for r in rows}),
                "rows": [row_out(r) for r in rows],
            }
        )

    order = {name: n for n, (name, _) in enumerate(CAUSES)}
    for found in (cases, set_aside):
        found.sort(key=lambda c: (order.get(c["cause"], 99), not c["cross_benchmark"], c["stem"][:80]))

    catalog = [
        {
            "benchmark": c.get("benchmark_name"),
            "family": c.get("family"),
            "status": c.get("ingestion_status"),
            "items": c.get("item_count"),
            "scored": c.get("scored_items"),
            "image_dependent": c.get("image_dependent"),
            "access": c.get("access"),
            "license": c.get("license"),
            "source_url": c.get("source_url"),
            "exclusion_reason": exclusion_reason(c.get("exclusion_reason")),
        }
        for c in manifest.get("catalog", [])
    ]

    report = {
        "generated_from": {
            "index": BASE + "explorer.json",
            "catalog_verified": (manifest.get("generated_from") or {}).get("catalog_verified"),
            "liveclin_revision": (manifest.get("generated_from") or {}).get("liveclin_revision"),
            "schema_version": manifest.get("schema_version"),
        },
        "scope": {
            "benchmarks_in_catalog": len(catalog),
            "benchmarks_indexed": sum(1 for c in catalog if c["status"] == "indexed"),
            "benchmarks_excluded": sum(1 for c in catalog if c["status"] != "indexed"),
            "items_indexed": len(items),
            "items_with_key_and_options": len(keyed),
            "items_compared": len(comparable),
            "image_items_held_back": image_held_back,
            "translated_items_held_back": translated_held_back,
            "min_stem_words": MIN_STEM_WORDS,
            "note": (
                "Questions are grouped by an exact normalised stem. Two copies written differently are not "
                "grouped, so every count here is a floor, not a total. Items that need an image are held "
                "back, because their question text does not identify the item."
            ),
        },
        "repeats": {
            "stems_appearing_more_than_once": len(repeated),
            "every_copy_agrees": agree,
            "letter_differs_same_answer": letter_only,
            "letter_differs_and_option_count_differs": letter_only_optcount,
            "answer_differs": len(cases),
            "set_aside": len(set_aside),
        },
        "causes": [
            {"cause": name, "explanation": why, "count": sum(1 for c in cases + set_aside if c["cause"] == name)}
            for name, why in CAUSES
        ],
        "catalog": catalog,
        "cases": cases,
        "set_aside": set_aside,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")

    print(f"  {len(keyed)} items carry both an answer key and options")
    print(f"  {len(repeated)} stems appear more than once; {agree} agree outright")
    print(f"  {letter_only} disagree on the letter alone ({letter_only_optcount} because the option count changed)")
    print(f"  {len(cases)} disagree on the answer itself, {len(set_aside)} more set aside:")
    for entry in report["causes"]:
        print(f"      {entry['count']:4}  {entry['cause']}")
    print(f"wrote {args.out.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
