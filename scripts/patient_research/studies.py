"""Open studies supported by a patient organisation or condition charity, for the map.

ClinicalTrials.gov is searched for every name in groups.txt, as lead sponsor or collaborator. Searching for
"patient-led" doesn't work: it mostly finds trials of patients managing their own follow-up care.
A failed request stops the script before anything is written, so the map keeps last week's studies.

Contact names, phone numbers and emails in the registry are never requested.

Usage: python3 studies.py    ->  tools/data/patient-research/studies.json
"""
import datetime as dt, json, pathlib, re, time, unicodedata, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "tools/data/patient-research/studies.json"
API = "https://clinicaltrials.gov/api/v2/studies?"
FIELDS = ("NCTId BriefTitle OverallStatus StudyFirstPostDate LeadSponsorName LeadSponsorClass CollaboratorName CollaboratorClass Condition HealthyVolunteers MinimumAge MaximumAge "
          "StudyType BriefSummary DetailedDescription EligibilityCriteria ArmGroupDescription InterventionDescription "
          "LocationStatus LocationCity LocationState LocationCountry LocationGeoPoint").split()
OPEN = ("RECRUITING", "NOT_YET_RECRUITING")


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return " " + re.sub(r"[^a-z0-9]+", " ", s.lower().replace("ø", "o")).strip() + " "


def groups():
    return [l.strip() for l in (HERE / "groups.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]


def supporter(name, wanted):
    n = norm(name)
    return any(n == norm(g[1:]) if g[0] == "=" else norm(g) in n for g in wanted)


def get(params, tries=5):
    url = API + urllib.parse.urlencode(params)
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "patient-paper-feed/0.1"}), timeout=60) as r:
                return json.load(r)
        except Exception as e:
            err = e
            time.sleep(2 * (a + 1))
    raise RuntimeError(f"registry request failed after {tries} tries: {err!r}")


def search(names):
    out, token = {}, ""
    q = " OR ".join(f'AREA[LeadSponsorName]"{n}" OR AREA[CollaboratorName]"{n}"' for n in names)
    while True:
        d = get({"filter.overallStatus": "|".join(OPEN), "filter.advanced": q, "fields": "|".join(FIELDS), "pageSize": 200} | ({"pageToken": token} if token else {}))
        for s in d["studies"]:
            out[s["protocolSection"]["identificationModule"]["nctId"]] = s["protocolSection"]
        token = d.get("nextPageToken")
        if not token:
            return out


def fetch(wanted):
    names = [re.sub(r'["()\[\]]', " ", g.lstrip("=")) for g in wanted]
    found = {}
    with ThreadPoolExecutor(4) as pool:
        for part in pool.map(search, [names[i:i + 20] for i in range(0, len(names), 20)]):
            found |= part
    return found


REMOTE = re.compile(r"\b(virtual|remote|online|telehealth|tele-?medicine|video)\W+(?!reality)(\w+\W+){0,2}(visits?|sessions?|follow[- ]?ups?|assessments?|surveys?|questionnaires?|meetings?|calls?|coaching)\b"
                    r"|\b(completed|conducted|done|delivered|administered|supervised)\W+(\w+\W+){0,2}(remotely|online|virtually|at home)\b|\bhome-based\b", re.I)


def record(p):
    """Title and descriptions. Entry criteria are left out: they mention phones and home equipment for other reasons."""
    d, a = p.get("descriptionModule", {}), p.get("armsInterventionsModule", {})
    parts = [p["identificationModule"]["briefTitle"], d.get("briefSummary"), d.get("detailedDescription")]
    return "\n".join(filter(None, parts + [x.get("description") for x in a.get("armGroups", []) + a.get("interventions", [])]))


def age(e):
    lo, hi = (re.sub(r" Years?$", "", e.get(k) or "") for k in ("minimumAge", "maximumAge"))
    if hi:
        hi += " years" if hi.isdigit() else ""
        return f"{lo} to {hi}" if lo else f"up to {hi}"
    return f"{lo} and over" if lo else "any age"


def build(found, wanted, online):
    """One row per study. Places are shared, so a city appears once however many studies it has."""
    places, index, rows, lost = [], {}, [], []
    for nct, p in sorted(found.items()):
        s = p["sponsorCollaboratorsModule"]
        lead, others = s["leadSponsor"]["name"], [c["name"] for c in s.get("collaborators", [])]
        by = [n for n in dict.fromkeys([lead] + others) if supporter(n, wanted)]
        if not by:
            continue
        txt, e = record(p), p.get("eligibilityModule", {})
        at = []
        for l in p.get("contactsLocationsModule", {}).get("locations", []):
            if l.get("status", OPEN[0]) not in OPEN:
                continue
            key = (l.get("city", ""), l.get("state", ""), l.get("country", ""))
            if key not in index:
                g = l.get("geoPoint")
                index[key] = len(places)
                places.append([*key, *([round(g["lat"], 2), round(g["lon"], 2)] if g else [None, None])])
            if index[key] not in at:
                at.append(index[key])
        r = {"id": nct, "t": p["identificationModule"]["briefTitle"], "c": p.get("conditionsModule", {}).get("conditions", [])[:4], "by": by, "lead": lead,
             "open": p["statusModule"]["overallStatus"] == OPEN[0], "type": p.get("designModule", {}).get("studyType", "").capitalize(), "h": bool(e.get("healthyVolunteers")), "age": age(e), "p": at}
        r["d"] = p["statusModule"].get("studyFirstPostDateStruct", {}).get("date", "")
        co = [x["name"] for x in [s["leadSponsor"]] + s.get("collaborators", []) if x.get("class") == "INDUSTRY" and x["name"] not in by]
        if co:
            r["co"] = co  # companies the registry lists on the study
        if nct in online:
            if norm(online[nct]) in norm(txt):
                r["o"] = online[nct]
            else:
                lost.append(nct)
        if "o" not in r and REMOTE.search(txt):
            r["r"] = True
        rows.append(r)
    good = {(c, n): (la, lo) for c, st, n, la, lo in places if la is not None and st != n}
    for q in places:  # no position, or the middle of the country because the record repeats it as the state
        if q[3] is None or q[1] == q[2]:
            q[3], q[4] = good.get((q[0], q[2]), (q[3], q[4]))
        q[1] = "" if q[1] == q[2] else q[1]
    return places, rows, lost


def main():
    wanted = groups()
    online = dict(re.split(r"\s*\|\s*", l.strip(), maxsplit=1) for l in (HERE / "online.txt").read_text().splitlines() if l.startswith("NCT"))
    places, rows, lost = build(fetch(wanted), wanted, online)
    old = json.loads(OUT.read_text())["studies"] if OUT.exists() else []
    if len(rows) < 0.6 * len(old):  # half the studies don't close in a week; something is wrong with the reply
        raise SystemExit(f"only {len(rows)} studies, had {len(old)}: not saved")
    OUT.write_text(json.dumps({"updated": dt.date.today().isoformat(), "groups": len(wanted), "places": places, "studies": rows}, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(len(rows), "studies,", len(places), "places,", sum("o" in r for r in rows), "online only,", sum("r" in r for r in rows), "partly remote; online wording gone:", lost)


if __name__ == "__main__":
    main()
