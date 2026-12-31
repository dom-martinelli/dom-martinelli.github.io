"""Step 3: write an RSS feed for all papers and one per topic, plus alerts.json, the PubMed
wording behind the "Get alerts" button.

Usage: python3 feeds.py        reads papers.json  ->  feeds/*.xml, alerts.json
"""
import datetime as dt, json, pathlib, re
from email.utils import format_datetime
from xml.sax.saxutils import escape

from fetch import GROUP_PHRASES, ROLE_PHRASES
from rules import TOPICS

OUT = pathlib.Path(__file__).resolve().parents[2] / "tools/data/patient-research"
PAGE = "https://dom-martinelli.github.io/tools/patient-research.html"

# Each topic in PubMed's own words. PubMed can't run the patterns in rules.py, so an alert is close to a topic, not identical.
PUBMED = {
    "Long COVID": '"long covid" OR "long haul" OR "post covid" OR "post acute covid 19 syndrome"',
    "ME/CFS": '"chronic fatigue" OR "myalgic encephalomyelitis"',
    "Cancer": 'cancer OR neoplasms OR tumor OR oncology OR leukemia OR lymphoma OR myeloma OR melanoma OR sarcoma OR glioma',
    "Mental health": '"mental health" OR "mental disorders" OR psychiatry OR psychosis OR schizophrenia OR depression OR suicide OR anxiety OR bipolar OR "eating disorders"',
    "Brain and nerves": 'stroke OR parkinson OR dementia OR alzheimer OR "multiple sclerosis" OR epilepsy OR migraine OR headache OR neuropathy OR "motor neuron disease" OR "amyotrophic lateral sclerosis" OR ataxia OR "brain injury" OR "cerebral palsy" OR aphasia OR "spinal cord"',
    "Arthritis and autoimmune": 'arthrit* OR rheumat* OR lupus OR scleroderma OR "systemic sclerosis" OR vasculit* OR sjogren* OR psoria* OR spondyl* OR myositis OR gout',
    "Diabetes and hormones": 'diabetes OR thyroid OR endocrine OR obesity OR insulin OR adrenal OR "polycystic ovary syndrome"',
    "Heart and blood vessels": 'heart OR cardiac OR cardiovascular OR cardiology OR hypertension OR "atrial fibrillation" OR aortic',
    "Lungs": 'asthma OR copd OR pulmonary OR respirator* OR "cystic fibrosis" OR bronchiect* OR lung*',
    "Kidney": 'kidney* OR renal OR dialysis OR hemodialysis OR nephro* OR glomerul* OR nephri*',
    "Gut and liver": 'crohn* OR colitis OR "inflammatory bowel" OR celiac OR coeliac OR liver OR hepat* OR gastro* OR "irritable bowel"',
    "HIV and infection": 'hiv OR tuberculosis OR hepatitis OR sepsis OR infection OR infectious OR "covid 19" OR antimicrobial',
    "Blood conditions": 'hemophil* OR haemophil* OR sickle OR thalass* OR "bleeding disorder" OR "bleeding disorders" OR anemia OR anaemia',
    "Rare disease": '"rare disease" OR "rare diseases" OR "rare disorder" OR "rare condition" OR "orphan drug" OR duchenne OR amyloidosis OR lysosomal OR "ehlers danlos"',
    "Pain": 'pain OR fibromyalgia',
    "Pregnancy and women's health": 'pregnancy OR birth OR maternal OR perinatal OR endometriosis OR menopause OR gynecology OR infertility',
    "Children": 'child OR children OR childhood OR pediatric OR paediatric OR neonatal OR adolescent OR infant',
    "Doing research with patients": '"patient involvement" OR "patient engagement" OR "patient participation" OR "patient partners" OR "public involvement" OR coproduction OR "co-design" OR "core outcome" OR "research priorities"',
}

# Left out of the alert: fewer than 6 in 10 records with these words belong on the site, and PubMed can't apply rules.py.
LOOSE = {"cancer survivor", "patient perspective", "patient and family", "patient family", "family caregiver", "carer", "mother of", "father of", "public author", "support group"}


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("'", "")).strip("-")


def feed(name, papers, updated):
    title = "Patient Research Observatory" + (f": {name}" if name else "")
    when = lambda d: format_datetime(dt.datetime.fromisoformat(d + "T12:00:00+00:00"))
    items = "".join(
        f'<item><title>{escape(p["t"])}</title><link>https://pubmed.ncbi.nlm.nih.gov/{p["id"]}/</link>'
        f'<guid isPermaLink="false">pmid-{p["id"]}</guid><pubDate>{when(p["a"])}</pubDate>'
        f'<description>{escape(p["j"])}. The record says: {escape(p["s"][0][0])}</description></item>\n' for p in papers[:50])
    file = f'{slug(name) if name else "all"}.xml'
    (OUT / "feeds" / file).write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        f'<title>{escape(title)}</title><link>{PAGE}</link><description>New PubMed papers with patients, carers or patient organisations among the authors</description>'
        f'<atom:link href="https://dom-martinelli.github.io/tools/data/patient-research/feeds/{file}" rel="self" type="application/rss+xml"/>'
        f'<lastBuildDate>{when(updated)}</lastBuildDate>\n{items}</channel></rss>\n', encoding="utf-8")


def main():
    names = [n for n, _ in TOPICS]
    if set(names) != set(PUBMED):
        raise SystemExit(f"STOP: topics without PubMed words: {set(names) ^ set(PUBMED)}")
    d = json.load(open(OUT / "papers.json"))
    (OUT / "feeds").mkdir(exist_ok=True)
    feed("", d["papers"], d["about"]["updated"])
    for n in names:
        feed(n, [p for p in d["papers"] if n in p["w"]], d["about"]["updated"])
    tw = lambda q: "(" + " OR ".join(x + "[tw]" for x in q.split(" OR ")) + ")"
    who = "(" + " OR ".join(f'"{p}"[ad]' for p in ROLE_PHRASES + GROUP_PHRASES if p not in LOOSE) + ")"
    (OUT / "alerts.json").write_text(json.dumps({"who": who, "topics": {n: {"q": tw(PUBMED[n]), "feed": slug(n)} for n in names}}, ensure_ascii=False, indent=0) + "\n")
    print(f"{len(names) + 1} feeds and the alert wording written")


if __name__ == "__main__":
    main()
