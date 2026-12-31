"""Find patient authors who are named only inside the article: "AB (patient partner) reviewed the draft".

Studies that read whole articles find that about half of patient authors don't show in the byline (Woolley 2026).
Europe PMC can search the author-contribution and competing-interest sections of open articles. This step finds
candidates there, reads the same sections in PubMed Central's copy, and keeps a paper only when the statement ties a patient role to the initials or name of one of its authors.

Usage: python3 fulltext.py [days=60]      articles first published or added in the last N days
       python3 fulltext.py 2000-01-01     everything since that date        ->  fulltext.json {pmid: {said, where}}
"""
import datetime as dt, json, pathlib, re, sys, urllib.parse, unicodedata
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from fetch import get

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "fulltext.json"
API = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
PMC = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
# Searched in the contribution and competing-interest sections.
SECTION = ["patient partner", "patient partners", "patient author", "patient authors", "patient co-author", "patient co-authors",
           "patient research partner", "patient research partners", "patient representative", "patient representatives", "patient advocate",
           "patient advocates", "patient contributor", "patient contributors", "patient advisor", "patient advisors", "patient expert",
           "patient experts", "patient co-investigator", "patient co-applicant", "patient member", "patient collaborator", "patient researcher",
           "patient researchers", "expert by experience", "experts by experience", "lived experience", "living experience", "parent partner",
           "parent representative", "parent advocate", "family partner", "caregiver partner", "carer representative", "service user researcher",
           "service user representative"]  # "is a patient" can't be searched: Europe PMC ignores small words
# Searched anywhere in the article, because many journals label these sections in ways Europe PMC does not index.
ANYWHERE = ["patient partner", "patient partners", "patient research partner", "patient research partners", "patient co-author", "patient co-authors",
            "patient co-investigator", "patient co-applicant", "patient co-researcher", "patient co-researchers", "authors with lived experience"]
JOURNALS = ["2056-7529", "1369-7625"]  # Research Involvement and Engagement; Health Expectations

ROLE = (r"(?i:(?:expert |former |cancer |trained |independent |lead |our |two |three |four )?(?:patients?|parents?|famil(?:y|ies)|care-?givers?|carers?|service[- ]users?|survivors?)(?:[ /,&-]+(?:and |or )?(?:public|family|parents?|care-?givers?|carers?|patients?))?"
        r"[- ]+(?:research )?(?:partners?|authors?|co-?authors?|representatives?|advocates?|contributors?|advis[eo]rs?|experts?|co-?investigators?|co-?applicants?|co-?researchers?|members?|collaborators?|researchers?|leads?)"
        r"|experts?[- ]by[- ]experience|(?:people|persons?|individuals?|members?|authors?|researchers?|co-?authors?) with (?:lived|living)[- ]experiences?|patients? with lived experience)")
HINT = re.compile(ROLE + r"|(?i:lived|living|patients?\b|parents? of|person|people|survivors?|carers?|caregivers?|diagnosed)")
TITLES = re.compile(r"contribut|competing|conflict|disclos|declaration|interest|authors?.{0,3} information|about the authors?|biograph", re.I)


def plain(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def clean(el):
    return re.sub(r"\s+", " ", " ".join(el.itertext())).strip()


def names(root):
    """Each author as the ways a statement may name them: initials in several styles, or first and last name."""
    out = []
    for c in root.findall(".//article-meta//contrib-group/contrib"):
        if c.get("contrib-type", "author") != "author":
            continue
        last, first = c.findtext("name/surname"), c.findtext("name/given-names")
        if not last or not first: continue
        last, first = (re.sub(r"[^\w\s'.-]", "", plain(x)).strip() for x in (last, first))
        fi = "".join(w[0] for w in re.split(r"[\s.\-]+", first) if w).upper()
        caps = "".join(w[0] for w in re.split(r"[\s\-']+", last) if w)
        if not fi or not caps: continue
        ini = {fi + caps.upper(), fi[0] + caps.upper(), fi + caps[-1].upper(), fi[0] + caps[-1].upper(), fi + caps[0].upper(), fi[0] + caps[0].upper()}
        if re.match(r"Mc[A-Z]|Mac[A-Z]|O'[A-Z]", last): ini |= {fi + "M" + last[2].upper(), fi[0] + "M" + last[2].upper()} if last.startswith("Mc") else set()
        out.append((ini, first.split()[0], last))
    return out


def who(auth):
    """One pattern that matches any author of this paper, however the statement writes them."""
    ini = sorted({i for a in auth for i in a[0] if 2 <= len(i) <= 5 and i not in ("PPI", "UK", "US", "MS", "CF", "PD", "HIV", "NHS", "AI", "MD", "RA", "OA")}, key=len, reverse=True)
    dotted = [r"\.?[ -]?".join(i) + r"\.?" for i in ini if i.isalpha()]
    full = [re.escape(f) + r"(?: [\w.'-]+){0,2} " + re.escape(l) for _, f, l in auth]
    return r"(?:\b(?:" + "|".join(full + dotted) + r")(?![\w]))"


BAD = re.compile(r"recruit|interview|consult(?:ed|ing) with|liais|worked with|working with|engag(?:ed|ing)|thank|payment|honorari|\bfees?\b|grant|funded by|employ|liaison|coordinat|facilitat|supported by|support from|input from|feedback from|on behalf of|together with (?:the )?patient|led the patient|participants? (?:who|with)", re.I)


def roles(text, auth):
    """The part of a statement that says one of these authors is a patient, carer or person with lived experience. Or None."""
    if not auth: return None
    text = plain(text)
    if not HINT.search(text): return None
    w = who(auth)
    some = rf"{w}(?:(?:,| and|, and| &|;) ?{w})*"
    tests = [
        rf"{some} ?[(\[,:-]+ ?(?:an? |the |our |as an? )?(?:[\w-]+ ){{0,2}}{ROLE}\b",                               # AB (patient partner)
        rf"\b{ROLE} ?[(\[:,]+ ?{some}",                                                                           # patient partners (AB, CD)
        rf"\b{ROLE},? {some}",                                                                                    # patient partner AB
        rf"{some},? (?:who )?(?:is|are|was|were|acted as|served as|serves as|contributed as|participated as|joined as|as|both|identif(?:y|ies) as|brought|provided)(?: also| both| all)?(?: an?| the| our)?(?: [\w-]+){{0,3}} {ROLE}\b",
        rf"{some},? (?:who )?(?:has|have|had|brings?|brought|contributed|declares?|discloses?|reports?)(?: also| both| all| their| her| his| personal| own| the| that (?:they|she|he) ha(?:s|ve)){{0,3}} (?:lived|living)[- ]experiences?\b",
        rf"{some},? (?:who )?(?:is|are|was)(?: also| both)?(?: an?)?(?: [\w-]+){{0,2}} (?:patients?|parents? of an? (?:child|son|daughter)|person with|people with|survivors?|carers?|caregivers?)\b(?! (?:safety|recruit|care|engagement|involvement|and public))(?: (?:living )?with\b)?",
        rf"{some},? (?:who )?(?:lives?|living|is living|are living) with\b|{some},? (?:was|were|has been|have been|is|are) diagnosed with\b",
    ]
    tests += [
        rf"{some},? (?:[A-Z][A-Za-z.]{{1,6}},? ?){{1,3}}\((?:an? )?(?:[\w-]+ ){{0,2}}{ROLE}\b",                          # Ann Lee, BSc (patient partner)
        rf"{some},?(?: [\w,'-]+){{1,24}}? (?:as|in the role of|from|through (?:the|their) lens (?:as|of)),? (?:an? |the |our |their |her |his )?(?:[\w-]+ ){{0,2}}{ROLE}\b",  # AB wrote a section as a patient partner
        rf"{some},? (?:contributed|provided|brought|offered|gave|represented|wrote|shared)(?: [\w-]+){{0,6}} {ROLE}(?:'?s'?)? (?:perspectives?|voices?|views?|viewpoints?|reflections?|insights?|experiences?|roles?)\b",
        rf"\b{ROLE},? (?:on this paper |of this paper )?(?:include|are|were) {some}",                                    # Authors with lived experience include AB
        rf"{some},? represent(?:s|ed|ing) an? (?:[\w-]+ ){{0,1}}{ROLE}\b",
    ]
    for t in tests:
        for m in re.finditer(t, text):
            if BAD.search(m.group(0)): continue
            a, b = max(text.rfind(". ", 0, m.start()) + 2, m.start() - 60, 0) if text.rfind(". ", 0, m.start()) >= 0 else max(0, m.start() - 60), m.end()
            end = text.find(". ", b); end = len(text) if end < 0 else end + 1
            return ("… " if a and text[a - 2:a] != ". " else "") + text[a:min(end, b + 120)].strip() + (" …" if end > b + 120 else "")
    return None


def candidates(since, until):
    """{pmid: pmcid}. One search per phrase: a single long search times out."""
    tests = [f'({f}:"{p}")' for f in ("AUTH_CON", "COMP_INT") for p in SECTION] + [f'"{p}"' for p in ANYWHERE] + [f"ISSN:{j}" for j in JOURNALS]

    def search(t):
        out, cur, n = {}, "*", 0
        while True:
            q = f"{t} AND SRC:MED AND OPEN_ACCESS:y AND FIRST_IDATE:[{since} TO {until}]"
            r = json.loads(get(API + "search?" + urllib.parse.urlencode({"query": q, "format": "json", "resultType": "lite", "pageSize": 1000, "cursorMark": cur})))
            rows = r["resultList"]["result"]
            n += len(rows)
            out |= {x["pmid"]: x["pmcid"] for x in rows if x.get("pmid") and x.get("pmcid")}
            if not rows or r.get("nextCursorMark", cur) == cur: break
            cur = r["nextCursorMark"]
        if n < r["hitCount"]:
            raise SystemExit(f"STOP: Europe PMC counts {r['hitCount']} articles for {t} but returned {n}.")
        return out
    with ThreadPoolExecutor(4) as ex:
        return {k: v for part in ex.map(search, tests) for k, v in part.items()}


def sections(root):
    """[(where, text)]: only the sections in which authors describe themselves."""
    out = []
    for el in root.iter():
        if el.tag not in ("sec", "notes", "ack", "fn", "app", "bio"): continue
        text = clean(el)
        head = " ".join([clean(t) for t in el.findall("title")] + [el.get(k) or "" for k in ("fn-type", "notes-type", "sec-type")] + ([text[:60]] if el.tag == "fn" else []))
        if (el.tag == "bio" or TITLES.search(head)) and len(text) < 12000:
            out.append(("conflict statement" if re.search(r"compet|conflict|interest|disclos", head, re.I) else "contribution statement", text))
    return out


def read(root):
    auth = names(root)
    return next(((w, s) for w, s in ((w, roles(t, auth)) for w, t in sections(root)) if s), None)


def articles(todo):
    """(pmid, article) for each open article, 25 at a time from PubMed Central. A missing one comes back as (pmid, None)."""
    ids = list(todo.items())

    def batch(part):
        body = urllib.parse.urlencode({"db": "pmc", "retmode": "xml", "id": ",".join(c[3:] for _, c in part)}).encode()
        got = {}
        for art in ET.fromstring(get(PMC, body)).iter("article"):
            for i in art.findall("front/article-meta/article-id"):
                if i.get("pub-id-type") == "pmid": got[i.text.strip()] = art
        return [(p, got.get(p)) for p, _ in part]
    with ThreadPoolExecutor(3) as ex:
        for i in range(0, len(ids), 300):  # a few batches in memory at a time
            for part in ex.map(batch, [ids[j:j + 25] for j in range(i, min(i + 300, len(ids)), 25)]):
                yield from part


def main(arg):
    today = dt.date.today()
    since = dt.date.fromisoformat(arg) if "-" in arg else today - dt.timedelta(days=int(arg))
    old = json.load(open(OUT)) if OUT.exists() else {}
    todo, new, missing = candidates(since, today), {}, 0
    for pmid, art in articles(todo):
        if art is None:
            missing += 1
            continue
        old.pop(pmid, None)
        if hit := read(art):
            new[pmid] = {"said": hit[1], "where": hit[0]}
    if missing > 0.05 * len(todo) + 3:
        raise SystemExit(f"STOP: {missing} of {len(todo)} articles did not download.")
    old |= new
    OUT.write_text(json.dumps(dict(sorted(old.items(), key=lambda x: int(x[0]))), indent=0, ensure_ascii=False) + "\n")
    print(f"{len(todo)} articles read since {since}, {missing} missing, {len(new)} name a patient author | {len(old)} in fulltext.json")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "60")
