"""Step 2: decide what each record says about its authors. Reads raw.json, writes papers.json for the page and held.json.

The byline is read here; statements such as "HB has been diagnosed with celiac disease" are read in selfsaid.py.
Three kinds, kept apart because they mean different things:
  patient  the byline gives the person a patient or carer role ("Patient author", "Person with lived experience")
  group    the byline names a patient organisation; the person may be a patient, or staff
  public   a public or consumer contributor; may or may not be a patient
Anything the search caught that fits none of these goes to held.json. Ids in hide.txt never reach the page.
"Patient first author" follows the definition fixed on 16 Nov 2026 for the Long COVID paper.
"""
import json, pathlib, re

from fetch import suggested
from selfsaid import check

D = pathlib.Path(__file__).resolve().parent
OUT = D.parents[1] / "tools/data/patient-research/papers.json"
I = re.I

PATIENT = re.compile(
    r"patients?[-/, ]+(and[- ](family|caregiver|carer)[- ])?((research|safety|clinical trials?) )?(partners?|advocates?|advis[eo]rs?|co-?authors?|authors?|representatives?|contributors?"
    r"|collaborators?|experts?|researchers?|leaders?|co-?applicants?)\b"
    r"|patient[/, ]+(parent|care ?giver|carer)|(expert|former [\w ]{0,12}) ?patients?\b|\bpatient advisory|patient council"
    r"|(lived|living)[- ]experiences?|lived expertise|experts?[- ]by[- ]experience"
    r"|(parent|family|care ?giver|carer)[- ]+(partners?|advocates?|representatives?|advisors?)"
    r"|^\W*(a )?(person|persons|people|patient) (living )?with\b|patient reference group|(cancer|stroke) survivor\b(?! ?ship)|survivor advocate|research advocate|patient \(?(co-?)?author", I)
# Second list, 31 Dec 2026: wordings found by counting bylines that the first list missed.
PATIENT2 = re.compile(
    r"patients?[-/, ]+(and[- ](family|caregiver|carer|public)[- ])?(co-?)?(investigators?|applicants?|researchers?|members?|consultants?|ambassadors?|champions?|leaders?|reviewers?|scholars?)\b"
    r"|\be-patient\b|independent patient\b|^\W*patient perspective\W*$|patient[-/ ]+(and[- ])?(family|carer|caregiver)[- ]+(advis[eo]rs?|advisory|partners?|council|members?|representatives?|advocates?)\b"
    r"|(family|carer|caregiver|parent)[- ]+(advisory|advis[eo]rs?|council|authors?|co-?investigators?|co-?applicants?|co-?researchers?|members? representatives?)\b|^\W*(\w+ ){0,2}family member\b"
    r"|^\W*((the|a|an|and|former|family|unpaid|independent|full-time|patient|spouse|spousal) ?[/,&]? ?)*(family )?(carer|care ?giver)\b(?! (support|research|cent|education|studies|resource|act|council of|alliance|action|organi))"
    r"|^\W*(the |a |proud |and |patient |advocate )*(parent|mother|father|mum|mom|dad|spouse|wife|husband|daughter|son|sister|brother|sibling)s? of (?!god)"
    r"|(service|health ?care|mental health)[- ]users?[- /]+(and carer )?(representatives?|researchers?|consultants?|advocates?|partners?|co-?researchers?|advis[eo]rs?|contributors?|members?|experts?)\b|^\W*(\w+ )?service[- ]users?\W*$|\buser representative"
    r"|survivor[- ]researchers?|self-advocates?\b|experts? through experience|(patient|parent|eular|omeract|family|carer|lived experience)[\w ()/-]{0,20} research partner|patiente?s? partenaires?|patientenvertret", I)
GROUP2 = re.compile(
    r"selbsthilfe|association (fran[cç]aise )?(de|des) (patients|malades)|asociaci[oó]n (\w+ )?de (pacientes|enfermos)|associazione (\w+ )?(pazienti|malati)|patientforening|pati[eë]nten(vereniging|organisatie)"
    r"|self-help group|(network|association|organi[sz]ation|society|alliance|union|federation|community|coalition|forum)s? (of|for) (the )?(people|persons|women|men|adults|youth|young people|patients) (living )?with|people living with [\w/ ]{2,30} (network|association|society|organi[sz]ation|alliance)"
    r"|service[- ]users?[' ]*(research enterprise|association|council|network|group|panel|forum)", I)
PUBLIC2 = re.compile(
    r"\b(public|lay|ppie?|consumer)[- /]+(and [\w]+ )?(representatives?|partners?|members?|authors?|co-?authors?|advis[eo]rs?|co-?applicants?|contributors?|reviewers?|researchers?|co-?researchers?|co-?investigators?|group|panel)\b"
    r"|community[- ](partners?|(co-?)?researchers?|co-?authors?|members?|advisors?)\b|peer[- ](co-?)?researchers?\b|\b(youth|young (person'?s?|persons'?|people'?s?))[- ](advisory|advisors?|partners?|co-?researchers?)\b", I)
NOT2 = re.compile(
    r"family (foundation|medicine|practice)|(patient|family)[- ]+(and|&)[- ]+(family|patient)[- ]+(cent(ere|re|er)d|engagement|experience|education|support|services|relations|resource)|perspective on medicin|family advisory health|bureau du patient|office of (the )?child|advocate services"
    r"|service[- ]users? (and carer )?(engagement|involvement)|(institute|department|school|cent(er|re)|division|faculty|college|laborator\w+) (of|for) [\w ,&-]*(public|community|consumer|family)|center for diabetes|german cent|partner site|public (health|policy|affairs|administration)"
    r"|community (health|medicine|college|hospital)|member of (the )?(public service|parliament|academy)", I)
COLLECTIVE = re.compile(
    r"(patients?'?|parents?'?|family|carers?|youth|consumers?|public|lived[- ]experience|young people'?s?)[\w &/,-]{0,25} (advisory|advisors?|panel|council|partners?|representatives?|advocates?|reference group|involvement|contributors?|co-?researchers?)"
    r"|lived[- ]experience|experts? by experience|patient[- ]led|patients?'? (organi[sz]ations?|associations?|alliance|network)|\bppie\b|\bppi (\w+ )?(group|panel|members?|partners?|contributors?|team|representatives?|committee)", I)
GROUP = re.compile(
    r"patient[- ]?led research|patients?['’]?s?,? (support )?(organi[sz]ations?|associations?|alliance|society|network|group|forum|coalition)\b"
    r"|patient advoca(cy|te)|\bePAG\b|(patient|family|disease|syndrome|parkinson'?s|scleroderma|aphasia|ichthyosis|planus|nutrition|atresia|long[- ]haulers|cancer|myeloma|disorder|alpha-1|\bcah|lymphoma|leuk[a]?emia|kidney|lupus|arthritis)[\w ]{0,25} support groups?"
    r"|support group for (carers|parents|people|patients)|survivor corps|long[- ]?covid[- ](scotland|ireland|europe|families|deutschland|schweiz|kids|canada|justice|australia)"
    r"|(covid[-\d ]*|utah )long[- ]haulers?|apr[eè]s ?j ?20|abscent|myalgic encephalomyelitis action|german association for me/cfs"
    r"|long ?covid (support|sos|kids|belgium|physio)|body politic|open medicine foundation|solve m\.?e|\bme association|eurordis"
    r"|national organi[sz]ation for rare|cancer survivor network|lived experience australia|interconnect support group", I)
PUBLIC = re.compile(
    r"(public|ppie?)[- )]*(and patient )?(contributors?|members?|partners?|representatives?|panel|group|advisory|involvement)|patient and public|patient[/ ]public|public and patient"
    r"|(consumer|community)[- ]+(advocates?|representatives?|member)|citizen scientist", I)
# Wordings that look right and are not. Every entry came from reading real records.
NOT = re.compile(
    r"patient advocate'?s chronicle|family advisory health|patient and carer experience|family cent(ere|re|er)d care|survivor (studies|study|committee|clinic|program|cent(er|re))|academy of the expert patient|support group, hospital|scientific research works|peer support group \(srws|systematic review|support group,.{0,60}(physics|leidos|laboratory|biostatistics|institute of the max planck)"
    r"|computer support|joint support group|community support group|survivorship (centre|center|research)|global medical affairs"
    r"|(involvement|engagement)( and engagement)?( \(ppie?\))? (lead|manager|officer|coordinator|team|partnership)\b", I)
ORG_NAME = re.compile(r"patient advocates? foundation|cancer survivor (network|canada)|patient advoca\w+ (special interest )?group|patient[- ]led research|open medicine foundation|lived experience australia", I)  # an employer or group, not a role

FLAGSHIP = re.compile(
    r"^(the new england journal of medicine|the lancet\b.*|lancet \(london.*|jama\b.*|bmj \(clinical research.*|nature|nature (medicine|genetics|communications|biotechnology|human behaviour|reviews.*|mental health|health)"
    r"|science \(new york.*|science (advances|translational medicine)|cell|annals of internal medicine|plos medicine|cmaj.*|journal of clinical oncology.*|proceedings of the national academy.*)", I)


def pieces(aff):
    return [p.strip(" .") for p in re.split(r"[;|]", aff) if p.strip(" .")]


STREET = re.compile(
    r"(?:(?<=[,;(])|(?<=\. )|^)\s*(?:(?:#|no\.? ?|apt\.? ?|apartment |unit |flat |suite |ste\.? )?\d+[a-z]?(?:[-/]\d+[a-z]?)? +(?:[\w.'’-]+ +){0,4}"
    r"(?:st|street|rd|road|ave|avenue|dr|drive|ln|lane|blvd|boulevard|ct|court|cir|circle|way|pl|place|ter|terrace|pkwy|parkway|hwy|highway|close|crescent|cres|grove|gardens|row|sq|square|trail|trl|mews|walk|hill|loop|point|gate|wharf|quay|house)\b\.?(?: (?:[nsew]{1,2}|north|south|east|west)\b\.?)?"
    r"|(?:apt|apartment|unit|flat|suite|ste|p\.? ?o\.? box|box)\b\.? *#?[\w-]*\d[\w-]*|#\s?\w{1,5})\s*(?=[,;.)]|$)[,;]?", I)


STREET2 = re.compile(  # no comma after the street, then street-first styles: Hegarstrasse 3, Rue des Lilas 14, Via Roma 8
    r"(?<=[,;(] )\d+[a-z]? (?:[A-Z][\w'’-]+ ){1,3}(?:Road|Street|Avenue|Lane|Drive|Close|Rd|Ave)\b[ ,]*(?:#\w+)?"
    r"|(?<=[,;(] )(?:[\w.'’ -]*(?:stra(?:ss|ß)e|str\.|straat|laan|weg|gatan|vej|gade|vägen|veien)|(?:rue|via|viale|calle|c/|avenida|avenue|rua|piazza|place|plaza|boulevard) [\w.'’ -]+?),? \d+[a-z]?(?:[-/]\d+)?(?=[,;)]|$)[,;]?"
    r"|(?<=[,;(] )\d+[a-z]?(?: ?bis)?,? (?:rue|avenue|av\.?|boulevard|bd|place|chemin|impasse|allée) [^,;]+[,;]?", I)
POSTCODE = re.compile(r"[, ]+(?:[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}|[A-Z]\d[A-Z] ?\d ?[A-Z] ?\d)\b")  # UK and Canadian codes point to a few homes


def street(text):
    """Some patients can only give PubMed a home address. Leave out house numbers, streets and full postcodes; keep the town."""
    text = re.sub(r"\W*Electronic address:.*$", "", text)
    out = POSTCODE.sub("", STREET2.sub("", STREET.sub("", STREET.sub("", text))))
    return re.sub(r"\s+,", ",", re.sub(r" {2,}", " ", re.sub(r",\s*(?=[,.;)]|$)", "", out))).strip(" ,;") if out != text else text


def crop(piece, size=200):
    """Shared address blocks can run to thousands of characters. Keep the part that names the role."""
    if len(piece) <= size:
        return piece
    m = next((m for m in (rx.search(piece) for rx in (PATIENT, GROUP, PUBLIC, PATIENT2, GROUP2, PUBLIC2)) if m), None)
    a = max(0, m.start() - 40) if m else 0
    return ("… " if a else "") + piece[a:a + size].strip() + " …"


def kind(piece):
    if NOT.search(piece):
        return None
    if ORG_NAME.search(piece):
        return "group"
    for k, rx in (("patient", PATIENT), ("group", GROUP), ("public", PUBLIC)):
        m = rx.search(piece)
        if m:
            # "Patient Advocacy Group" and "Patient and Public Involvement representative" are not patient roles
            return k
    if not NOT2.search(piece):
        for k, rx in (("patient", PATIENT2), ("group", GROUP2), ("public", PUBLIC2)):
            if rx.search(piece):
                return k
    return None


def belongs(piece, author, surnames):
    """Some journals give every author one shared address block and mark people as "Patient partner (Beaulieu)"."""
    named = {s for par in re.findall(r"\(([^)]*)\)", piece) for s in re.split(r"[,&]| and ", par) if s.strip() in surnames for s in [s.strip()]}
    return not named or any(author["name"].endswith(s) for s in named)


def shared(aff, i, rec):
    """True when one address string covers several authors. Some journals print a single block for everyone and
    PubMed files it under author 1, so it can't show which author holds the patient role."""
    me = rec["authors"][i - 1]["name"].split() or [""]
    if len(rec["authors"]) == 1 or re.search(r"\([^)]*\b" + re.escape(me[-1]) + r"\b[^)]*\)", aff):
        return False
    initials = [re.sub(r"[^A-Z]", "", x) for x in re.findall(r"\(((?:[A-Z]\.?[ -]?){2,4})\)", aff)]
    if len(aff) > 250 or (initials and not any(x[0] == me[0][:1] and x[-1] == me[-1][:1] for x in initials if len(aff) > 60 and x not in ("USA", "UK", "US", "PPI"))
                          and any(x not in ("USA", "UK", "US", "PPI", "NHS") and any(a["name"] and x[0] == a["name"][0] and x[-1] == a["name"].split()[-1][0] for a in rec["authors"]) for x in initials)):
        return True
    others = [a["name"] for n, a in enumerate(rec["authors"], 1) if n != i and a["name"] and not a["group"]]
    return any(len(x.split()[-1]) > 3 and x.split()[-1] != me[-1] and re.search(r"\b" + re.escape(x.split()[-1]) + r"\b", aff) and re.search(r"\b" + re.escape(x.split()[0][0]), aff) for x in others)


def judge(rec):
    surnames = {a["name"].split()[-1] for a in rec["authors"] if a["name"] and not a["group"]}
    found = []
    for i, a in enumerate(rec["authors"], 1):
        if a["group"] and COLLECTIVE.search(a["name"]) and not NOT.search(a["name"]):
            found.append({"n": i, "kind": "group", "says": crop(a["name"])})
            continue
        best = None
        for aff, p in ((aff, q) for aff in a["affs"] for q in pieces(aff)):
            k = kind(p)
            if k and belongs(p, a, surnames) and (best is None or "patient group public".split().index(k) < "patient group public".split().index(best[0])):
                best = (k, p, aff)
        if best:
            found.append({"n": 0 if shared(best[2], i, rec) else i, "kind": best[0], "says": crop(street(best[1]))})  # 0: position unknown
    return found


TOPICS = [(n, re.compile(rx, I)) for n, rx in [
    ("Long COVID", r"long[- ]?covid|post[- ]?(acute )?covid|post-acute sequelae|long[- ]?haul"), ("ME/CFS", r"chronic fatigue|myalgic"),
    ("Cancer", r"cancer|neoplas|carcinom|tumou?r|oncolog|leuk[a]?emia|lymphoma|myeloma|melanoma|sarcoma|glioma"),
    ("Mental health", r"mental (health|disorder|illness)|psychiat|psychosis|schizophren|depressi|suicid|anxiety|bipolar|eating disorder|anorexia|self-harm|psycholog.* distress"),
    ("Brain and nerves", r"stroke|parkinson|dementia|alzheimer|multiple sclerosis|epilep|migraine|headache|neuropath|motor neuron|amyotrophic|huntington|ataxia|brain injur|cerebral palsy|aphasia|spinal cord"),
    ("Arthritis and autoimmune", r"arthrit|rheumat|lupus|scleroderma|systemic sclerosis|vasculit|sj[oö]gren|psoria|spondyl|myositis|gout"),
    ("Diabetes and hormones", r"diabet|thyroid|endocrin|obes|insulin|adrenal|polycystic ovar"), ("Heart and blood vessels", r"cardi|heart|hypertens|atrial|aort"),
    ("Lungs", r"asthma|copd|pulmonary|respirator|cystic fibrosis|lung(?! cancer| neoplasm)|bronchiect"), ("Kidney", r"kidney|\brenal|dialysis|nephro|glomerul"),
    ("Gut and liver", r"crohn|colitis|inflammatory bowel|celiac|coeliac|\bliver|hepat|gastro|irritable bowel"), ("HIV and infection", r"\bhiv\b|tubercul|hepatitis|sepsis|infectio|covid-19|antimicrobial"),
    ("Blood conditions", r"h[a]?emophil|sickle|thalass|bleeding disorder|anemia|anaemia"), ("Rare disease", r"rare (disease|disorder|condition)|orphan drug|duchenne|gaucher|amyloidosis|lysosom|ehlers"),
    ("Pain", r"\bpain\b|fibromyalg"), ("Pregnancy and women's health", r"pregnan|birth|matern|perinatal|endometrio|menopaus|gyn[a]?ecolog|infertil"),
    ("Children", r"\bchild|p[a]?ediatr|neonat|adolescen|infant"), ("Doing research with patients", r"patient (and public )?(involvement|engagement|partner|participation)|public involvement|co-?production|co-?design|community-based participatory|research priorit|core outcome"),
]]


def topics(rec, lc):
    text = " | ".join([rec["title"]] + rec["keywords"] + rec["mesh"])
    return [n for n, rx in TOPICS if rx.search(text) or (n == "Long COVID" and rec["pmid"] in lc)]


def org_piece(rec, orgs):
    """The exact affiliation in which an organisation from the innovation index's list appears."""
    norm = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower())
    out = {}
    for i, a in enumerate(rec["authors"], 1):
        for org in orgs:
            hit = next(((p, aff) for aff in a["affs"] for p in pieces(aff) if norm(org).strip() in norm(p)), None)
            if hit:
                out.setdefault(hit[0][:200], []).extend([] if shared(hit[1], i, rec) else [i])
                break
    return out


def entry(r, own, lc):
    """One row of the database, or the reason this record is not in it."""
    if re.search(r"correction|erratum|retraction of", " ".join(r["types"]), I):
        return None, "correction or retraction notice"
    mine = own.get(r["pmid"], {})
    base = {"id": r["pmid"], "t": r["title"].rstrip("."), "j": r["journal_short"] or r["journal"], "d": r["doi"], "a": r["added"], "n": len(r["authors"])}
    tail = {"w": topics(r, lc)}
    if FLAGSHIP.match(r["journal"]): tail["b"] = 1
    if r.get("pmcid"): tail["o"] = int(re.sub(r"\D", "", r["pmcid"]))  # a free copy in PubMed Central
    if any("Retracted" in t for t in r["types"]): tail["x"] = 1
    f, said = judge(r), check(r)
    if mine.get("said") and not said:
        said = (mine["said"], mine["where"], bool(re.search(r"clinical academic|clinical experience|physician|doctor", mine["said"])))
    if said and said[2]: tail["c"] = 1
    kinds = {x["kind"] for x in f}
    k = next((x for x in ("patient", "group", "public") if x in kinds), None)
    if k != "patient" and said:  # an author's own statement is stronger than a group or public affiliation
        return base | {"k": "patient", "e": said[1], "f": 0, "s": [[said[0][:320], []]]} | tail, None
    if k:
        lines = {}
        for x in f:
            if x["kind"] == k: lines.setdefault(x["says"], []).extend([x["n"]] * bool(x["n"]))
        first = f[0]["n"] == 1 and f[0]["kind"] in ("patient", "group")
        return base | {"k": k, "e": "byline", "f": int(first), "s": [[s, n] for s, n in list(lines.items())[:3]]} | tail, None
    o = org_piece(r, mine["orgs"]) if "orgs" in mine else {}
    if not o and mine.get("groups"):
        o = {s: [] for s in mine["groups"] if not NOT.search(s)}
    if o:
        return base | {"k": "group", "e": "byline", "f": int(any(1 in v for v in o.values())), "s": [[s, n] for s, n in list(o.items())[:3]]} | tail, None
    return None, "no byline or statement fits the rules"


def main():
    raw = json.load(open(D / "raw.json"))
    own, lc = json.load(open(D / "own.json"))["papers"], set(json.load(open(D / "long_covid_ids.json")))
    own = own | suggested()
    for i, x in json.load(open(D / "fulltext.json")).items():  # named inside the article (fulltext.py)
        own[i] = {**x, **own.get(i, {})}
    hide = {x.strip() for x in open(D / "hide.txt") if x.strip().isdigit()}
    path, held_path = OUT, D / "held.json"
    rows, held = {}, set()
    if not raw["full"]:  # weekly run: keep everything already there, replace only what was fetched again
        old = json.load(open(path))
        rows, held = {p["id"]: p for p in old["papers"]}, set(json.load(open(held_path)))
    before = set(rows)
    for r in raw["records"]:
        e, why = entry(r, own, lc)
        rows.pop(r["pmid"], None); held.discard(r["pmid"])
        if e: rows[r["pmid"]] = e
        else: held.add(r["pmid"])
    for i in hide & set(rows):
        rows.pop(i); held.add(i)
    out = sorted(rows.values(), key=lambda x: (x["a"], int(x["id"])), reverse=True)
    if len(out) < 0.98 * len(before):
        raise SystemExit(f"STOP: the list would shrink from {len(before)} to {len(out)}.")
    head = {"updated": raw["until"], "since": "2000-01-01", "read": len(rows) + len(held), "held": len(held)}
    with open(path, "w") as fh:  # one record per line, so a diff shows exactly which papers changed
        fh.write('{"about":' + json.dumps(head) + ',"papers":[\n' + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in out) + "\n]}\n")
    held_path.write_text(json.dumps(sorted(held, key=int), indent=0) + "\n")
    n = lambda k: sum(x["k"] == k for x in out)
    print(f'{head["read"]} read = {len(out)} in database + {len(held)} held | patient {n("patient")}, group {n("group")}, public {n("public")} | new {len(set(rows) - before)}')


if __name__ == "__main__":
    main()
