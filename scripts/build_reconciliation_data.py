"""Turn the MedMCQA adjudication into the JSON the reconciliation page reads.

The analysis lives outside this repository, in ~/healthbench-audit/dupes_across:
a CSV of one row per disagreeing group, and a parquet of what other copies and
other benchmarks key the same question as. This script joins the two and writes
a single committed JSON, because the adjudication is a dated piece of work and
not a feed: there is nothing for a scheduled job to re-read.

Two things are deliberately recomputed here rather than copied across.

The `tally` column in the CSV is not a vote of the duplicate copies, although
the write-up describes it that way. It sums the copies inside MedMCQA, the
same-source sibling copies, and keys from other benchmarks, so a group with two
copies can carry a tally of 2:1. This script keeps the three apart and names
which kind of witness each group actually has, because a key confirmed by the
same dataset twice and a key confirmed by a different exam are not the same
evidence and the difference is the whole point of the exercise.

The agreement figure is recomputed over every group that has an untied
majority, not only the ones where the verdict commits to one of the two keys.
Excluding the groups the read called "either" or "neither" removes exactly the
hard cases and moves the figure from 78% to 90%. Both are reported.

    python3 scripts/build_reconciliation_data.py

Needs pandas for the parquet. Anaconda's python has it; the repo's checks do
not depend on this script, which is run by hand when the analysis changes.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path

SRC = Path(os.environ.get("ADJUDICATION_DIR", Path.home() / "healthbench-audit/dupes_across"))
OUT = Path(__file__).resolve().parents[1] / "tools/data/reconciliation.json"

CSV = SRC / "adjudication/adjudication.csv"
PARQUET = SRC / "work/medmcqa_witnesses.parquet"


def witnesses() -> dict[int, dict]:
    """Per group: how many copies, and who else keys the same question.

    Returns an empty mapping when the parquet cannot be read, so the page can
    still be built from the CSV alone. The absence is recorded in the output
    rather than silently filled with zeros, because "no witness" and "witnesses
    not loaded" are different claims.
    """
    try:
        import pandas as pd
    except ImportError:
        print("pandas not available: witness detail will be omitted", file=sys.stderr)
        return {}
    w = pd.read_parquet(PARQUET)
    out = {}
    for r in w.itertuples():
        keys = r.keys.split(" || ")
        copies = json.loads(r.copies_per_key)
        same = json.loads(r.same_votes)
        ind = json.loads(r.ind_votes)
        der = json.loads(r.der_votes)
        out[int(r.gno)] = {
            "copies": int(r.n_copies),
            # votes in the order [key_A, key_B], so the page never has to match
            # a normalised key string against a displayed one
            "copy_votes": [copies.get(k, 0) for k in keys],
            "same_votes": [same.get(k, 0) for k in keys],
            "ind_votes": [ind.get(k, 0) for k in keys],
            "der_votes": [der.get(k, 0) for k in keys],
            "ind_benchmarks": [b for b in str(r.ind_benchmarks).split(";") if b.strip()],
            "bucket": r.bucket,
        }
    return out


def witness_kind(w: dict | None) -> str:
    """The strongest kind of outside evidence a group has.

    Ordered by how hard it is to fool. An independent exam is a different
    question setter; a sibling copy is the same dataset speaking again; a
    derived benchmark is the same dataset laundered through a rebuild, which is
    why Med-HALT is excluded from the independent count upstream.
    """
    if not w:
        return "unknown"
    if sum(w["ind_votes"]):
        return "independent exam"
    if sum(w["der_votes"]):
        return "derived benchmark"
    if sum(w["same_votes"]):
        return "same-source copy"
    if w["copies"] > 2:
        return "third copy, same source"
    return "none"


def main() -> int:
    if not CSV.exists():
        print(f"not found: {CSV}\nSet ADJUDICATION_DIR if the analysis lives elsewhere.", file=sys.stderr)
        return 2

    wit = witnesses()
    rows = list(csv.DictReader(CSV.open()))
    groups = []
    for r in rows:
        g = int(r["group"])
        w = wit.get(g)
        ids = [i for i in r["item_ids"].split(";") if i]
        groups.append({
            "group": g,
            "subject": r["subject"],
            "question": r["question"],
            "options": [o.strip() for o in r["options"].split(" | ")],
            "key_a": r["key_A"],
            "key_b": r["key_B"],
            "verdict": r["verdict"],
            "confidence": r["confidence"],
            "flaw": r["question_flaw"],
            "majority": r["data_majority"],
            "tier": r["evidence_tier"],
            "source": r["source"],
            "doi": r["source_doi"],
            "source_search": r["source_search"],
            "witness": witness_kind(w),
            "copies": (w or {}).get("copies", len(ids)),
            "copy_votes": (w or {}).get("copy_votes"),
            "same_votes": (w or {}).get("same_votes"),
            "ind_votes": (w or {}).get("ind_votes"),
            "ind_benchmarks": (w or {}).get("ind_benchmarks", []),
            "items": ids,
        })

    # Agreement, both ways round, computed here so the page never has to do
    # arithmetic the reader cannot check against the rows it is shown.
    with_majority = [g for g in groups if g["majority"] in ("A", "B")]
    committed = [g for g in with_majority if g["verdict"] in ("A", "B")]
    agree_all = sum(1 for g in with_majority if g["verdict"] == g["majority"])
    agree_committed = sum(1 for g in committed if g["verdict"] == g["majority"])

    report = {
        "generated_from": str(CSV),
        "analysed": "2026-11-29",
        "dataset": {
            "name": "MedMCQA",
            "hf": "openlifescienceai/medmcqa",
            "license": "Apache-2.0",
            "paper": "https://proceedings.mlr.press/v174/pal22a.html",
        },
        "counts": {
            "groups": len(groups),
            "items": sum(g["copies"] for g in groups),
            "verdicts": dict(Counter(g["verdict"] for g in groups)),
            "confidence": dict(Counter(g["confidence"] for g in groups)),
            "witness": dict(Counter(g["witness"] for g in groups)),
            "sources_fetched": sum(1 for g in groups if g["source"]),
        },
        "agreement": {
            "with_majority": len(with_majority),
            "agree": agree_all,
            "committed": len(committed),
            "agree_committed": agree_committed,
        },
        "groups": groups,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1) + "\n")

    c = report["counts"]
    a = report["agreement"]
    print(f"wrote {OUT.relative_to(Path(__file__).resolve().parents[1])}")
    print(f"  {c['groups']} groups covering {c['items']} items")
    print(f"  verdicts: {c['verdicts']}")
    print(f"  witness:  {c['witness']}")
    print(f"  sources fetched: {c['sources_fetched']}")
    print(f"  agreement with an untied majority: {a['agree']}/{a['with_majority']} "
          f"({100*a['agree']/a['with_majority']:.0f}%), "
          f"or {a['agree_committed']}/{a['committed']} ({100*a['agree_committed']/a['committed']:.0f}%) "
          f"counting only the groups where the read commits to one key")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
