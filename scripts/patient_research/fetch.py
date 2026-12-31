"""Step 1: pull every PubMed record whose affiliations, conflict statement or abstract
may say that an author is a patient.

Usage: python3 fetch.py [days=30]        records added in the last N days
       python3 fetch.py 2000-01-01       full rebuild from that date      ->  raw.json
Wide on purpose. rules.py decides what counts; this step only has to avoid missing papers.
"""
import datetime as dt, json, pathlib, re, sys, time
import urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"

ROLE_PHRASES = [
    "patient author", "patient authors", "patient co-author", "patient partner", "patient partners", "patient research partner",
    "patient advocate", "patient advocates", "patient representative", "patient representatives", "patient contributor",
    "patient collaborator", "patient expert", "expert patient", "patient advisor", "patient adviser", "patient researcher",
    "patient advisory", "patient and public involvement", "patient and public contributor", "public contributor", "PPI contributor",
    "PPI representative", "PPI member", "PPIE", "lived experience", "living experience", "lived expertise", "expert by experience",
    "experts by experience", "caregiver partner", "caregiver advocate", "carer representative", "family partner", "parent partner",
    "parent advocate", "parent representative", "consumer representative", "consumer advocate", "community representative",
    "citizen scientist", "survivor advocate", "cancer survivor", "research advocate", "person with", "patient reference group",
    # added 31 Dec 2026 after counting real bylines the first list missed
    "patient investigator", "patient co-investigator", "patient co-applicant", "patient co-researcher", "patient member", "patient consultant",
    "patient ambassador", "patient champion", "patient leader", "patient reviewer", "e-patient", "independent patient", "patient perspective",
    "patient and family", "patient family", "family advisory", "family advisor", "family representative", "family caregiver", "family member", "carer",
    "caregiver author", "parent author", "parent advisor", "parent co-investigator", "parent of", "mother of", "father of", "service user",
    "service users", "user representative", "survivor researcher", "self-advocate", "expert through experience", "research partner",
    "patient partenaire", "patients partenaires", "patientenvertreter", "patientenvertretung", "people living with",
    "public representative", "public partner", "public member", "public author", "public co-author", "public advisor", "public adviser",
    "public co-applicant", "lay member", "lay representative", "lay author", "lay contributor", "lay reviewer", "PPI partner", "PPI co-applicant", "PPI group",
    "consumer partner", "consumer researcher", "consumer author", "consumer co-investigator", "community partner", "community researcher", "peer researcher",
    "youth advisory", "youth advisor", "youth partner", "young persons advisory",
]
GROUP_PHRASES = [
    "patient-led research collaborative", "patient organization", "patient organisation", "patient association", "patients association",
    "patient alliance", "patient advocacy", "patient society", "patient network", "patient council", "support group",
    "long covid support", "long covid sos", "long covid kids", "body politic", "open medicine foundation", "solve m.e.",
    "me association", "european patients forum", "EURORDIS", "national organization for rare disorders", "survivor corps",
    "long covid scotland", "long covid europe", "long covid ireland", "long covid families", "long haulers", "apresj20", "abscent",
    "selbsthilfe", "association de patients", "asociación de pacientes", "associazione pazienti", "patientforeningen", "patientenvereniging", "self-help group",
]
# Patient groups that sign as one collective author, "Lupus Patient Advisory Group", have no affiliation to search.
COLLECTIVE = ["patient advisory", "patient advisory group", "patient advisory board", "lived experience", "public advisory", "PPI", "patient involvement",
              "patient partners group", "patient representatives", "patient panel", "patient council", "patient organisation", "patient organization",
              "family advisory", "youth advisory", "consumer advisory", "community advisory", "patient advocates", "patient led", "patient reference"]


def get(url, data=None, tries=5):
    """Raises after the last try. A failed request must never look like an empty result."""
    for a in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "patient-paper-feed/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = e
            time.sleep(1.5 * (a + 1))
    raise RuntimeError(f"PubMed request failed after {tries} tries: {err!r}")


def text(el):
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip() if el is not None else ""


def parse(art):
    cit = art.find("MedlineCitation")
    a = cit.find("Article")
    authors = []
    for au in a.findall("AuthorList/Author"):
        cn = au.find("CollectiveName")
        name = text(cn) if cn is not None else " ".join(x for x in (au.findtext("ForeName"), au.findtext("LastName")) if x)
        # Emails sit inside affiliation strings. Drop them here so they never reach disk or the page.
        affs = [re.sub(r"\s*(Electronic address:)?\s*\S+@\S+", "", text(x)).strip() for x in au.findall("AffiliationInfo/Affiliation")]
        authors.append({"name": name, "group": cn is not None, "affs": affs})
    added = next(d for d in art.findall("PubmedData/History/PubMedPubDate") if d.get("PubStatus") in ("entrez", "pubmed"))
    ids = {x.get("IdType"): x.text for x in art.findall("PubmedData/ArticleIdList/ArticleId")}
    return {
        "pmid": cit.findtext("PMID"), "title": text(a.find("ArticleTitle")), "journal": a.findtext("Journal/Title") or "",
        "journal_short": a.findtext("Journal/ISOAbbreviation") or "", "doi": ids.get("doi"), "pmcid": ids.get("pmc"),
        "added": "%04d-%02d-%02d" % tuple(int(added.findtext(k)) for k in ("Year", "Month", "Day")),
        "types": [text(t) for t in a.findall("PublicationTypeList/PublicationType")],
        "keywords": [text(k) for k in cit.findall("KeywordList/Keyword")],
        "mesh": [text(m) for m in cit.findall("MeshHeadingList/MeshHeading/DescriptorName")],
        "abstract": " ".join(text(t) for t in a.findall("Abstract/AbstractText")),
        "coi": text(cit.find("CoiStatement")), "authors": authors,
    }


TEXT_SEARCHES = [f'"{p}"[cois]' for p in (
    "lived experience", "living experience", "living with", "lives with", "are patients", "person with", "people with", "diagnosed with",
    "expert by experience", "patient author", "patient partner", "patient representative", "patient advocate")] + [
    '("health expect"[ta] AND contribution[tiab])', '"physician becomes patient"[tiab:~2]', '"doctor becomes patient"[tiab:~2]',
    '"physician turned patient"[tiab:~1]', '"doctor turned patient"[tiab:~1]', '"authored by a patient"[tiab:~2]', '"author is a patient"[tiab:~1]',
    '"physician and a patient"[tiab:~0]', '"patient authors"[tiab]', '"authors live with"[tiab:~1]', '"authors lived experience"[tiab:~6]',
    '"author lived experience"[tiab:~6]']


def window(since, until, terms):
    """Ids added between two dates. PubMed returns at most 9,999 per search, so main() asks one year at a time."""
    q = "(" + " OR ".join(terms) + f") AND {since:%Y/%m/%d}:{until:%Y/%m/%d}[edat]"
    body = urllib.parse.urlencode({"db": "pubmed", "retmode": "json", "retmax": 9999, "term": q}).encode()
    res = json.loads(get(EUTILS + "esearch.fcgi", body))["esearchresult"]
    if len(res["idlist"]) != int(res["count"]):
        sys.exit(f"STOP: PubMed has {res['count']} hits for {since} to {until} but returned {len(res['idlist'])}.")
    time.sleep(0.4)
    return res["idlist"]


def records(ids):
    def batch(i):
        time.sleep(0.4 * (i // 100 % 3))  # stay under PubMed's 3 requests a second
        b = urllib.parse.urlencode({"db": "pubmed", "retmode": "xml", "id": ",".join(ids[i:i + 100])}).encode()
        return [parse(x) for x in ET.fromstring(get(EUTILS + "efetch.fcgi", b)).iter("PubmedArticle")]

    with ThreadPoolExecutor(3) as ex:
        recs = [r for part in ex.map(batch, range(0, len(ids), 100)) for r in part]
    missing = set(ids) - {r["pmid"] for r in recs}
    print(f"{len(ids)} asked for, {len(recs)} parsed, {len(missing)} without an article record {sorted(missing)[:5]}")
    if len(missing) > 0.02 * len(ids):
        sys.exit("STOP: more than 2% of records did not download.")
    return recs


def suggested():
    """add.txt as {id: wording}, in the shape rules.entry() reads."""
    out = {}
    for line in open(HERE / "add.txt", encoding="utf-8"):
        if line.strip() and not line.startswith("#"):
            pmid, kind, says, where = [x.strip() for x in line.split("|")]
            if not pmid.isdigit() or kind not in ("patient", "group"):
                raise SystemExit(f"add.txt: cannot read {line!r}")
            out[pmid] = {"said": says, "where": where} if kind == "patient" else {"groups": [says]}
    return out


def main(arg):
    today = dt.date.today()
    full = "-" in arg
    since = dt.date.fromisoformat(arg) if full else today - dt.timedelta(days=int(arg))
    ids, a = [], since
    while a <= today:
        b = min(dt.date(a.year, 12, 31), today)
        ids += window(a, b, [f'"{p}"[Affiliation]' for p in ROLE_PHRASES + GROUP_PHRASES])
        ids += window(a, b, TEXT_SEARCHES + [f'"{p}"[cn]' for p in COLLECTIVE])
        a = b + dt.timedelta(days=1)
    ids = list(dict.fromkeys(ids))
    print(f"{len(ids)} records added {since} to {today}")
    # Papers from the two earlier projects (own.json) are fetched on a full rebuild only.
    own = json.load(open(HERE / "own.json"))["papers"] if full and (HERE / "own.json").exists() else {}
    extra = list(own | suggested())
    if (HERE / "fulltext.json").exists():  # patient authors named only inside the article (fulltext.py)
        page = HERE.parents[1] / "tools/data/patient-research/papers.json"
        seen = set() if full or not page.exists() else {p["id"] for p in json.load(open(page))["papers"]}
        extra += [p for p in json.load(open(HERE / "fulltext.json")) if p not in seen]
    recs = records(list(dict.fromkeys(ids + extra)))
    json.dump({"since": str(since), "until": str(today), "full": full, "hits": ids, "records": recs}, open(HERE / "raw.json", "w"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "30")
