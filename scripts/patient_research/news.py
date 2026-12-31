"""Headlines about patients changing research, care or policy, from patient organisations and free news sites.

Only the headline, date, source and link are kept. The rules below drop fundraising runs, job adverts, minutes and
event notices. A site that refuses scripts is not used. Headlines stay for a year. Ids or links in hide.txt never show.

Usage: python3 news.py    ->  tools/data/patient-research/news.json
"""
import datetime as dt, html, json, pathlib, re, urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "tools/data/patient-research/news.json"
I = re.I

# name, feed, about. "org" = a patient organisation reporting on its own field; "press" = a news site, held to a stricter rule.
SOURCES = [
    ("Global Genes", "https://globalgenes.org/feed/", "Rare disease", "org"),
    ("EURORDIS", "https://www.eurordis.org/feed/", "Rare disease", "org"),
    ("Rare Voices Australia", "https://www.rarevoices.org.au/feed", "Rare disease", "org"),
    ("Parent Project Muscular Dystrophy", "https://www.parentprojectmd.org/feed/", "Duchenne muscular dystrophy", "org"),
    ("Cure SMA", "https://curesma.org/feed/", "Spinal muscular atrophy", "org"),
    ("National Breast Cancer Coalition", "https://www.stopbreastcancer.org/feed/", "Breast cancer", "org"),
    ("ME Association", "https://meassociation.org.uk/feed/", "ME/CFS", "org"),
    ("International Alliance of Patients' Organizations", "https://www.iapo.org.uk/rss.xml", "All conditions", "org"),
    ("Society for Participatory Medicine", "https://e-patients.net/feed/", "All conditions", "org"),
    ("The Sick Times", "https://thesicktimes.org/feed/", "Long COVID", "press"),
    ("Disability Scoop", "https://www.disabilityscoop.com/feed/", "Disability", "press"),
    ("KFF Health News", "https://kffhealthnews.org/feed/", "All conditions", "press"),
]
# An outcome or an action: money, policy, data, research, publication
ACTION = re.compile(
    r"\b(patient|parent|famil(y|ies)|advoca\w+|community|communities|caregivers?|lived experience)[\w' -]{0,40}\b(advanc|lead|led\b|driv|launch|fund|found|win|won\b|push|urge|call|demand|shap|publi|report|secur|partner|sue\b)"
    r"|\b(urges?|backs?|approves?|passes|adopts?|calls? (for|on)|response to|responds?|statement|petition|testif\w+|lawsuit|legal case)\b"
    r"|\b(action plan|newborn screening|policy|legislation|parliament|congress|fda|ema|nice guid\w+|national plan)\b"
    r"|\b(invests?|investment|awards?|grants?|research fund\w*|\$[\d.,]+)\b|\b(registry|patient[- ](led|driven|reported)|data collection|publication|peer-reviewed|research (update|progress|insights|priorit\w+))\b", I)
PEOPLE = re.compile(r"\b(patients?|parents?|advoca\w+|caregivers?|carers?|activists?|protest\w*|lived experience|support group|patient[- ]led|founders?|mom|dad|mother|father)\b", I)
SKIP = re.compile(
    r"\b(marathon|\d+k\b|walk|swim|run for|hiring|vacanc\w+|job|minutes|webinar|conference|congress on|workshop|anniversary|symposium|e?news(letter)?\b|podcast|recap|giving tuesday|donat\w+|raffle|gala|auction|save the date"
    r"|registration|agenda|covid-19 trends|spotlight:|watch:|listen to|quiz|holiday|christmas|happy new year|impact report|annual meeting|honou?rs|celebrat\w+|life and memory|leadership programme|open call|q&a|faq|biogen|use your voice|update for our community|your generosity|office hours|research updates,)\b", I)


def keep(title, about, kind):
    if SKIP.search(title): return False
    return bool(ACTION.search(title)) and (kind == "org" or bool(PEOPLE.search(title)))


def read(src):
    name, url, about, kind = src
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "patient-paper-feed/0.1"})
        raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "ignore")
    except Exception as e:
        return name, None, str(e)[:80]
    out = []
    for it in re.findall(r"(?s)<item[ >](.*?)</item>", raw):
        g = lambda t: html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", (re.search(rf"(?s)<{t}[^>]*>(.*?)</{t}>", it) or ["", ""])[1])).strip()
        title, link = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", g("title"))), g("link").split("?utm")[0]
        try: day = parsedate_to_datetime(g("pubDate")).date().isoformat()
        except Exception: continue
        if link.startswith("https://") and title: out.append({"t": title, "u": link, "a": day, "by": name, "w": about, "ok": keep(title, about, kind)})
    return name, out, ""


def main():
    hide = {x.strip() for x in open(HERE / "hide.txt") if x.startswith("http")}
    old = json.loads(OUT.read_text())["news"] if OUT.exists() else []
    rows, failed, seen = {x["u"]: x for x in old}, [], 0
    with ThreadPoolExecutor(6) as pool:
        for name, items, err in pool.map(read, SOURCES):
            if items is None: failed.append(f"{name}: {err}"); continue
            seen += len(items)
            for x in items:
                ok = x.pop("ok")
                if ok: rows[x["u"]] = x
                else: rows.pop(x["u"], None)
    if len(failed) > len(SOURCES) / 2: raise SystemExit(f"STOP: most feeds failed, last week's headlines stay up: {failed}")
    floor = (dt.date.today() - dt.timedelta(365)).isoformat()
    today = dt.date.today().isoformat()
    out = sorted((x for x in rows.values() if floor <= x["a"] <= today and x["u"] not in hide), key=lambda x: (x["a"], x["u"]), reverse=True)
    OUT.write_text('{"updated":"%s","news":[\n' % today + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in out) + "\n]}\n", encoding="utf-8")
    print(f"{len(out)} headlines kept, {seen} read this time; feeds that failed: {failed or 'none'}")


if __name__ == "__main__":
    main()
