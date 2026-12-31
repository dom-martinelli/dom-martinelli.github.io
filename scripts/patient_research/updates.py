"""Grants and government notices that involve patients, written as short plain entries for the Updates tab.

A grant is kept for one of two reasons, and the sentence that shows it is kept word for word:
  1. the money went to a patient organisation in groups.txt
  2. the public summary names a patient organisation as a partner, or says a patient or carer is on the research team
"We will engage patient advocacy groups", with no group named, isn't enough: most applications say it.

Sources: NIH RePORTER (US), NIHR Open Data (UK, Open Government Licence v3.0), Federal Register (FDA meetings).
posts.txt holds the site's own posts: date | title | link | condition | one line. Links in hide.txt never show.
A source that fails keeps last week's entries.

Usage: python3 updates.py    ->  tools/data/patient-research/updates.json
"""
import datetime as dt, json, re, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from lists import names, rare
from studies import HERE, groups, supporter

OUT = HERE.parents[1] / "tools/data/patient-research/updates.json"
TODAY = dt.date.today()
FLOOR = (TODAY - dt.timedelta(365)).isoformat()
I = re.I

NAMED = re.compile(r"\b(?:[A-Z][\w'’&.-]*[ -]){1,6}(?:Association|Foundations?|Alliance|Society|Coalition|Trust)\b|\b(?:Cure|Hope for|Fight)[ -]?[A-Z][\w-]+")
WITH = re.compile(r"\b(partner\w*|collaborat\w+|support of|sponsored|join(s|ed|ing)?|relationships? with|pledged|interactions? with|work(s|ed|ing)? with|co-?(led|designed|developed))\b", I)
LATER = re.compile(r"\b(disseminat\w+|awareness|social media|shared with|promoted|promising results|pilot projects)\b", I)
NOT_PATIENT = re.compile(r"Mayo|Kaiser|CureGN|National Science|Critical Path|Gates|Wellcome|Medical (Association|Society)|College|Research Society|NHS|Hospital|Foundation Trust|Oncology|University|American Society|Clinical|Fund\b")
GROUP = re.compile(r"\b(patients?|parents?|advoca\w+|famil(y|ies)|lived experience|community|foundation)\b", I)
WHO = r"(?:patients?|carers?|caregivers?|parents?|service users?|public|lived experience|experts? by experience|people with|person with)"
ROLE = r"(?:co-?applicants?|co-?investigators?|co-?leads?|co-?principal|(?:part|members?) of (?:the|our) (?:core )?(?:research |study |project )?team)"
ONTEAM = re.compile(rf"\b{WHO}\b[^.;]{{0,90}}\b{ROLE}\b|\b{ROLE}\b[^.;]{{0,60}}\b{WHO}\b|\bled by (?:a )?(?:recently diagnosed )?(?:patient|carer|parent|people with|someone with)", I)
NOT_TEAM = re.compile(r"\b(expertise in|experience (in|of) (working|public|patient and public)|to feel|working with (young )?patients|clinical co-?|discuss\w*|PPI lead|involvement lead|lead for|engagement lead)\b", I)


def sentences(text):
    text = re.sub(r"\s+", " ", text or "")
    return [s.strip() for s in re.split(r"(?<=[.;?!])\s+(?=[A-Z0-9(•])", text)]


def reason(text, wanted):
    """The first sentence that shows patients or a named patient organisation taking part, or nothing."""
    for s in sentences(text):
        if ONTEAM.search(s) and not NOT_TEAM.search(s):
            return s
    for s in sentences(text):
        if not GROUP.search(s) or not WITH.search(s) or LATER.search(s): continue
        for m in NAMED.finditer(s):
            n = re.sub(r"^(?:The|Our|With|And|From) ", "", m[0])
            if NOT_PATIENT.search(n): continue
            if supporter(n, wanted) or re.search(r"(?i)\b(patient|parent|family)[- ](advoca\w+|led|organi[sz]ation|foundation|group|support)|advocacy (group|organi[sz]ation)", s):
                return s
    return ""


def crop(s, size=230):
    """Long sentences are cut around the words that matter; the cut is marked."""
    if len(s) <= size: return s
    m = ONTEAM.search(s) or next((x for x in NAMED.finditer(s) if not NOT_PATIENT.search(x[0])), None)
    a = max(0, min(m.start() - 60, len(s) - size)); b = a + size
    if a: a = s.find(" ", a) + 1
    if b < len(s): b = s.rfind(" ", 0, b)
    return ("… " if a else "") + s[a:b].strip(" ,;") + (" …" if b < len(s) else "")


def tidy(name):
    """GRANTEE NAMES IN CAPITALS, as people write them."""
    if name != name.upper(): return name
    out = " ".join(w if re.fullmatch(r"[A-Z]\.?", w) else w.capitalize() for w in name.split())
    for a, b in ((r"\bUniv\b", "University"), (r"\bHosp\b", "Hospital"), (r"\bFdn\b", "Foundation"), (r"\bInst\b", "Institute"), (r"\bSch\b", "School"), (r"\bMed\b", "Medical"), (r"\bCtr\b|\bCent\b", "Center"),
                 (r"\bRes\b", "Research"), (r"\bCan\b", "Cancer"), (r"\bSan Fran\b", "San Francisco"), (r"\bScis?\b", "Sciences"), (r",? Inc\.?$", ""), (r"\bNhs\b", "NHS"), (r"\b(Of|And|At|The|For|In)\b", lambda m: m[0].lower())):
        out = re.sub(a, b, out)
    return re.sub(r"-([a-z])", lambda m: "-" + m[1].upper(), out[0].upper() + out[1:])


def sentence_case(t):
    return t if t != t.upper() or len(t.split()) < 3 else t.capitalize()


def ask(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers={"User-Agent": "patient-paper-feed/0.1", "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def nih():
    wanted, rows = groups(), {}
    api, dates = "https://api.reporter.nih.gov/v2/projects/search", {"from_date": FLOOR, "to_date": TODAY.isoformat()}
    text = ['"patient advocacy organization"', '"patient advocacy organizations"', '"patient advocacy group"', '"patient advocacy groups"', '"advocacy organization"', '"patient partners"', '"patient organization"',
            '"patient organizations"', '"patient-led"', '"patient foundation"', '"patient advocates"', '"patient co-investigator"', '"parent advocates"']
    jobs = [{"advanced_text_search": {"operator": "advanced", "search_field": "projecttitle,abstracttext", "search_text": q}} for q in text]
    clean = [g.lstrip("=") for g in wanted]
    jobs += [{"org_names": clean[i:i + 20]} for i in range(0, len(clean), 20)]
    def one(c): return ask(api, {"criteria": c | {"award_notice_date": dates}, "limit": 300})["results"]
    with ThreadPoolExecutor(3) as pool:
        for part in pool.map(one, jobs):
            for x in part: rows[x["appl_id"]] = x
    best = {}
    for x in rows.values():
        if x.get("subproject_id"): continue  # the administrative parts of a larger grant
        to = x["organization"]["org_name"] or ""
        ours = supporter(re.sub(r"\bFDN\b", "Foundation", to), wanted)
        why = "" if ours else reason(x["abstract_text"], wanted)
        if not (ours or why): continue
        k = x["core_project_num"] or x["project_num"]
        if k in best and best[k]["a"] >= x["award_notice_date"][:10]: continue
        best[k] = {"k": "grant", "t": sentence_case(x["project_title"].strip()), "u": f"https://reporter.nih.gov/project-details/{x['appl_id']}", "a": x["award_notice_date"][:10], "by": "NIH, United States",
                   "to": tidy(to), "m": f"${x['award_amount']:,.0f}" if (x["award_amount"] or 0) > 1000 else "", "why": crop(why), "org": bool(ours)}
    return list(best.values())


def nihr():
    base = "https://nihr.opendatasoft.com/api/explore/v2.1/catalog/datasets/nihr-summary-view/records?"
    wanted, rows, at = groups(), [], 0
    while True:
        r = ask(base + urllib.parse.urlencode({"where": f"start_date>=date'{FLOOR}' and start_date<=date'{TODAY}'", "limit": 100, "offset": at, "order_by": "start_date desc"}))
        for x in r["results"]:
            to = x["contracted_organisation"] or ""
            ours, why = supporter(to, wanted), reason(x["plain_english_abstract"], wanted)
            if ours or why:
                rows.append({"k": "grant", "t": x["project_title"].strip(), "u": x["funding_and_awards_link"], "a": x["start_date"], "by": "NIHR, United Kingdom", "to": tidy(to),
                             "m": f"£{float(x['award_amount_from_dh']):,.0f}" if x["award_amount_from_dh"] else "", "why": "" if ours else crop(why), "org": bool(ours)})
        at += 100
        if at >= r["total_count"]: return rows


MEETING = re.compile(r"patient[- ](focused|engagement|experience)|rare disease|patient", I)


def fda():
    rows = {}
    for term in ('"patient-focused drug development"', '"patient engagement advisory committee"', '"rare disease" "public meeting"', '"patient experience data"', '"patient advocacy"'):
        q = [("per_page", 60), ("order", "newest"), ("conditions[publication_date][gte]", FLOOR), ("conditions[term]", term), ("conditions[agencies][]", "food-and-drug-administration")]
        q += [("fields[]", f) for f in ("title", "publication_date", "html_url", "comments_close_on")]
        for x in ask("https://www.federalregister.gov/api/v1/documents.json?" + urllib.parse.urlencode(q)).get("results", []):
            if not MEETING.search(x["title"]) or not re.search(r"meeting|request for|docket|comment", x["title"], I): continue
            parts = [p.strip() for p in x["title"].split(";")]
            kind = "public meeting" if re.search("public meeting", x["title"], I) else "request for comments"
            rows[x["html_url"]] = {"k": "gov", "t": f"FDA {kind}: {parts[0]}", "u": x["html_url"], "a": x["publication_date"], "by": "US Food and Drug Administration", "end": x["comments_close_on"] or ""}
    return list(rows.values())


def posts():
    out = []
    for l in (HERE / "posts.txt").read_text(encoding="utf-8").splitlines():
        if not l.strip() or l.startswith("#"): continue
        day, title, link, about, line = [x.strip() for x in l.split("|", 4)]
        dt.date.fromisoformat(day)
        if not link.startswith("https://"): raise SystemExit(f"posts.txt: {title!r} needs an https link")
        out.append({"k": "post", "t": title, "u": link, "a": day, "by": "Dominic Martinelli", "w": about, "why": line})
    return out


def main():
    old = json.loads(OUT.read_text())["updates"] if OUT.exists() else []
    hide = {x.strip() for x in open(HERE / "hide.txt") if x.startswith("http")}
    known, rows, note = names(), [], []
    for name, job, mine in (("NIH", nih, lambda x: x["by"].startswith("NIH,")), ("NIHR", nihr, lambda x: x["by"].startswith("NIHR")), ("FDA", fda, lambda x: x["k"] == "gov"), ("posts", posts, lambda x: False)):
        had = [x for x in old if mine(x)]
        try: got = job()
        except Exception as e:
            got, err = None, repr(e)[:90]
        if got is None or (name != "FDA" and len(got) < 0.5 * len(had)):  # half of a year of grants doesn't vanish in a week
            note.append(f"{name} kept from last week ({err if got is None else f'only {len(got)} of {len(had)}'})"); got = had
        else: note.append(f"{name} {len(got)}")
        rows += got
    for x in rows:
        if not x.get("w"): x["w"] = (rare(x["t"] + ". " + x.get("why", ""), known) or [""])[0]
    rows = sorted((x for x in rows if x["u"] not in hide and (x["k"] == "post" or FLOOR <= x["a"])), key=lambda x: (x["a"], x["u"]), reverse=True)
    OUT.write_text('{"updated":"%s","updates":[\n' % TODAY + ",\n".join(json.dumps({k: v for k, v in x.items() if v not in ("", False)}, ensure_ascii=False, separators=(",", ":")) for x in rows) + "\n]}\n", encoding="utf-8")
    print("; ".join(note))


if __name__ == "__main__":
    main()
