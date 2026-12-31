"""Step 4: the watch lists and the condition chart on the front page.

Three lists follow a community (rare disease, post-infection illness, women's health) and three follow a pattern
(patients who wrote alone, major journals, clinicians who became patients). Papers are matched on their titles, studies
on their title and conditions. Rare disease means a name on Orphanet's list (orphanet.tsv), minus NOT_RARE below.

Usage: python3 lists.py    reads papers.json, studies.json  ->  lists.json
"""
import json, pathlib, re
from collections import Counter, defaultdict

from rules import TOPICS

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "tools/data/patient-research"
I = re.I

# On Orphanet's list, but common, too broad to follow, or not a disease. Found by reading the matches.
NOT_RARE = {"lyme disease", "tuberculosis", "preeclampsia", "spinal cord injury", "severe acute respiratory syndrome", "lymphoma", "alopecia", "anal fistula", "osgood-schlatter disease",
            "encephalitis", "systemic autoimmune disease", "squamous cell carcinoma of head and neck", "squamous cell carcinoma of the oral cavity"}
# One page for names a reader would look for together, under the everyday name. Left: Orphanet's name. Right: the name used here.
SAME = {"Scleroderma": "Systemic sclerosis", "Hemophilia A": "Hemophilia", "Hemophilia B": "Hemophilia", "Clear cell renal carcinoma": "Renal cell carcinoma",
        "Qualitative or quantitative defects of dystrophin": "Duchenne muscular dystrophy",
        "Qualitative or quantitative defects of alpha-dystroglycan": "Dystroglycanopathy", "Malignant tumor of penis": "Penile cancer", "Nephroblastoma": "Wilms tumor", "Monosomy 5p syndrome": "Cri du chat syndrome",
        "Glycogen storage disease due to acid maltase deficiency": "Pompe disease", "Immunoglobulin A nephropathy": "IgA nephropathy", "Immunoglobulin A vasculitis": "IgA vasculitis",
        "Anti-neutrophil cytoplasmic antibody-associated vasculitis": "ANCA-associated vasculitis", "Steinert myotonic dystrophy": "Myotonic dystrophy", "Gaucher disease type 1": "Gaucher disease",
        "Hypermobile Ehlers-Danlos syndrome": "Ehlers-Danlos syndrome", "Cutaneous neuroendocrine carcinoma": "Merkel cell carcinoma", "Sanfilippo syndrome type C": "Sanfilippo syndrome",
        "Mucopolysaccharidosis type 3": "Sanfilippo syndrome", "Stevens-Johnson syndrome/toxic epidermal necrolysis spectrum": "Stevens-Johnson syndrome", "B-cell chronic lymphocytic leukemia": "Chronic lymphocytic leukemia"}

POST = [("Long COVID", r"long.?covid|post.?covid|post.?acute (sequelae|covid)|long.?haul|persistent (symptoms|covid)"), ("ME/CFS", r"me/cfs|chronic fatigue syndrome|myalgic enceph"),
        ("POTS and dysautonomia", r"postural (orthostatic )?tachy|dysautonom"), ("Ehlers-Danlos and hypermobility", r"ehlers|hypermobil"), ("Fibromyalgia", r"fibromyalg"),
        ("Mast cell conditions", r"mast cell act|mastocyt"), ("Lyme disease", r"\blyme\b")]
WOMEN = [("Breast cancer", r"breast (cancer|carcinoma)|\bdcis\b"), ("Ovarian, cervical and womb cancer", r"(ovarian|cervical|endometrial|gyn[ae]+colog\w+) (cancer|carcinoma|neoplas)"),
         ("Pregnancy and birth", r"pregnan|maternal|maternity|preeclamps|pre-eclamps|stillb|miscarr|postpartum|postnatal|obstetric|caesarean|cesarean|hyperemesis"),
         ("Endometriosis and adenomyosis", r"endometrio(sis|tic)|adenomyo"), ("Menopause and periods", r"menopaus|menstru|vasomotor"), ("PCOS", r"polycystic ovar|\bpcos\b"),
         ("Pelvic and vulval health", r"vulv|pelvic (organ|floor|girdle)|uterine|fibroid|gyn[ae]+colog\w+(?! (cancer|carcinoma|neoplas))")]


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower().replace("haem", "hem").replace("oedem", "edem").replace("leukaem", "leukem").replace("tumour", "tumor").replace("'s", "s").replace("’s", "s")).strip()


def names():
    out = {}
    for l in (HERE / "orphanet.tsv").read_text(encoding="utf-8").splitlines():
        if l.startswith("#"): continue
        _, name, *syn = l.split("\t")
        if name.lower() in NOT_RARE: continue
        for x in [name] + syn:
            if len(norm(x)) > 7: out.setdefault(norm(x), SAME.get(name, name))  # shorter ones are mostly abbreviations with other meanings
    return out


def rare(text, known, longest=10):
    """Every disease named in the text. The longest name wins, so "hemophilia A" is not also something shorter."""
    w, i, out = norm(text).split(), 0, []
    while i < len(w):
        for n in range(min(longest, len(w) - i), 0, -1):
            k = " ".join(w[i:i + n])
            hit = known.get(k) or (known.get(k[:-1]) if k.endswith("s") else None)
            if hit and not (i and w[i - 1] == "non") and w[max(0, i - 2):i] != ["unrelated", "to"]:  # "non-small cell lung cancer"
                if hit not in out: out.append(hit)
                i += n - 1
                break
        i += 1
    return out


def groups(text, table):
    return [n for n, r in table if re.search(r, text, I)]


COUNTRY = [(n, re.compile(rf"^(?:{r})$", re.I)) for n, r in (
    ("United Kingdom", r"uk|u\.k|united kingdom|great britain|england|scotland|wales|northern ireland"), ("United States", r"usa?|u\.s\.a?|united states( of america)?"), ("Netherlands", r"(the )?netherlands"),
    ("Hong Kong", r"hong kong( sar)?(,? china)?"), ("South Korea", r"(republic of|south) korea|korea"), ("Turkey", r"turkey|t[uü]rkiye"), ("Czechia", r"czech republic|czechia"))]
COUNTRY += [(n, re.compile(rf"^{n}$", re.I)) for n in ("Canada|Australia|Belgium|Ireland|Germany|France|Denmark|Switzerland|Norway|Italy|Spain|Sweden|India|New Zealand|Cyprus|Israel|China|Austria|Portugal|Finland|Japan|"
    "Brazil|South Africa|Greece|Poland|Iceland|Singapore|Malaysia|Uganda|Kenya|Nigeria|Malawi|Zimbabwe|Zambia|Tanzania|Ghana|Rwanda|Ethiopia|Mexico|Argentina|Chile|Colombia|Peru|Hungary|Romania|Croatia|Serbia|Slovenia|Slovakia|Bulgaria|Estonia|"
    "Latvia|Lithuania|Malta|Luxembourg|Ukraine|Russia|Pakistan|Bangladesh|Nepal|Sri Lanka|Thailand|Vietnam|Indonesia|Philippines|Taiwan|Iran|Lebanon|Egypt|Saudi Arabia|Jordan|Kuwait|Qatar|Jamaica|Cameroon|Mozambique|Botswana|Senegal").split("|")]
PROVINCE = re.compile(r"^(on|ont|ontario|bc|british columbia|ab|alberta|qc|qu[eé]bec|mb|manitoba|sk|saskatchewan|ns|nova scotia|nb|new brunswick|nl|newfoundland( and labrador)?|pei|pe)$", re.I)
STATE = re.compile(r"^(A[KLRZ]|C[AOT]|DC|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY]|Alabama|Arizona|California|Colorado|Connecticut|Florida|Georgia|Illinois|Indiana|Iowa|Kentucky|Louisiana|Maine|Maryland"
    r"|Massachusetts|Michigan|Minnesota|Missouri|Nebraska|New Hampshire|New Jersey|New York|North Carolina|Ohio|Oklahoma|Oregon|Pennsylvania|Tennessee|Texas|Utah|Vermont|Virginia|Washington|Washington DC|Wisconsin)$")


def country(text):
    """The country at the end of an affiliation, or the one its last state or province is in. Nothing if it isn't stated."""
    parts = [re.sub(r"\b[A-Z]*\d[\w-]*", "", p).strip(" .;)…") for p in re.split(r"[,;]", text)][::-1]
    for p in parts[:3]:
        for n, r in COUNTRY:
            if r.match(p): return n
    for p in parts[:3]:
        if PROVINCE.match(p): return "Canada"
    return "United States" if any(STATE.match(p) for p in parts[:3]) else ""


def main():
    papers = json.load(open(OUT / "papers.json"))
    P, S = papers["papers"], json.load(open(OUT / "studies.json"))["studies"]
    known = names()
    text = lambda s: s["t"] + " | " + " | ".join(s["c"])
    def community(find, general=lambda p: False):
        ps, ss, sub = [], [], defaultdict(lambda: [[], []])
        for p in P:
            g = find(p["t"])
            if g or general(p): ps.append(int(p["id"]))
            for x in g:
                if not x.startswith("Rare "): sub[x][0].append(int(p["id"]))  # "Rare tumor" is on the list, but isn't a disease page
        for s in S:
            g = [y for y in dict.fromkeys(x for part in [s["t"], *s["c"]] for x in find(part))]
            if g: ss.append(s["id"])
            for x in g:
                if not x.startswith("Rare "): sub[x][1].append(s["id"])
        return {"p": ps, "s": ss, "sub": [{"n": n, "p": a, "s": b} for n, (a, b) in sorted(sub.items(), key=lambda x: x[0].lower())]}
    L = {
        "rare": community(lambda t: rare(t, known), lambda p: "Rare disease" in p["w"]),
        "post-infection": community(lambda t: groups(t, POST)),
        "womens-health": community(lambda t: groups(t, WOMEN)),
        "alone": {"p": [int(p["id"]) for p in P if p["f"] and p["n"] == 1 and p["k"] == "patient"]},
        "major-journals": {"p": [int(p["id"]) for p in P if p["f"] and p.get("b")]},
        "clinicians": {"p": [int(p["id"]) for p in P if p.get("c")]},
    }
    # The chart: every condition topic, with the three community lists in place of the narrower topics they cover
    skip = {"Long COVID", "ME/CFS", "Rare disease", "Pregnancy and women's health", "Children", "Doing research with patients"}
    tp, ts = Counter(w for p in P for w in p["w"]), Counter(n for s in S for n, r in TOPICS if r.search(text(s)))
    chart = [{"n": n, "p": tp[n], "s": ts[n], "topic": n} for n, _ in TOPICS if n not in skip]
    chart += [{"n": n, "p": len(L[k]["p"]), "s": len(L[k]["s"]), "list": k} for k, n in (("rare", "Rare disease"), ("post-infection", "Post-infection and energy-limiting"), ("womens-health", "Women's health"))]
    chart.sort(key=lambda x: -x["p"])
    # Where patient authors live: each paper counts once for each country its patient authors give
    tally, stated = Counter(), 0
    for p in P:
        if p["k"] == "patient" and p["e"] == "byline":
            c = {country(l[0]) for l in p["s"]} - {""}
            tally.update(c); stated += bool(c)
    where = {"of": stated, "all": sum(p["k"] == "patient" for p in P), "n": [{"n": n, "p": k} for n, k in tally.most_common()]}
    old = json.loads((OUT / "lists.json").read_text())["lists"] if (OUT / "lists.json").exists() else {}
    for k, v in old.items():
        if len(L[k]["p"]) < 0.8 * len(v["p"]): raise SystemExit(f"STOP: {k} would shrink from {len(v['p'])} to {len(L[k]['p'])} papers")
    (OUT / "lists.json").write_text(json.dumps({"updated": papers["about"]["updated"], "chart": chart, "where": where, "lists": L}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print("; ".join(f'{k} {len(v["p"])} papers {len(v.get("s", []))} studies {len(v.get("sub", []))} pages' for k, v in L.items()))


if __name__ == "__main__":
    main()
