"""python3 test_rules.py . Every line is real wording from PubMed (names removed)."""
from rules import judge, kind, topics
from selfsaid import check

CASES = {
 "patient": ["Patient author", "Patient, Partner, UK", "MG Patient Author, London, UK", "Patient/patient advocate author - Vancouver (Canada)", "Patient and caregiver partner",
   "Outcome Measures in Rheumatology (OMERACT) Patient Research Partner, Bristol", "Person with Lived Experience, Canada", "Expert by Experience, Leeds, UK", "Parent Representative",
   "Former ICU patient and PPI contributor, Galway", "Susan G. Komen Research Advocate, Birmingham, AL", "Patient Partner Platform, CanVECTOR, Canada", "Independent Patient Research Advocate, CA",
   "RECOVER Patient, Caregiver, or Community Representative, USA", "Not applicable (patient representative)", "Expert patient, Chicago, IL", "Person with Long COVID, Public Health, UK", "Person With Lived Experience (PWLE), Centre for Outcomes Research", "Expert patient, Lyon, France"],
 "group": ["Survivor Corps, Washington, DC", "Long COVID Scotland, Aberdeen, UK", "Association #ApresJ20 Covid Long France, Lucé", "Toronto and District Multiple Myeloma Support Group", "Unique - Rare Chromosome Disorder Support Group, Oxted, UK",
   "Leukemia Patient Advocates Foundation (LePAF) Bern", "Nottingham Support Group for Carers of Children with Eczema", "Patient-Led Research Collaborative, Washington, DC", "Patient Advocate Foundation, Hampton, VA", "EURORDIS - Rare Diseases Europe, Paris", "Dutch FD/MAS Patients Association",
   "Ottawa Scleroderma Support Group, Ottawa", "European Patient Advocacy Group (ePAG)", "Open Medicine Foundation, Agoura Hills", "Italian Patient's Organization for ARM (AIMAR)", "European Patients Forum, Brussels", "InterConnect Support Group, Chicago, Illinois"],
 "public": ["Public Contributor, London, UK", "Patient and Public Involvement Representative, Sheffield", "Consumer Representative, Melbourne", "Citizen Scientist, Washington, UK", "PPIE Group, University of Southampton"],
 None: ["Centre for Childhood Cancer Survivor Studies, University of Birmingham", "Eating Disorder Support Group, Hospital das Clinicas", "Integrative Bioinformatics Support Group, National Institute of Environmental Health Sciences", "Scientific Research WorkS Peer Support Group (SRWS-PSG), Osaka, Japan", "Detector Support Group, Experimental Nuclear Physics Division, Jefferson Lab",
   "Human Performance Cell, Joint Support Group, New Zealand Army", "Australian Research Centre for Cancer Survivorship, UNSW", "PP&B Computer Support Group, Fritz-Haber Institute",
   "Natural Products Support Group, Leidos Biomedical Research", "Patient and Public Involvement Lead, South Shields, UK", "Department of Medicine, McMaster University", "Department of Patient Safety, Oslo", "TPAC Consulting and The Patient Advocate's Chronicle Washington DC USA"],
}
bad = [(want, kind(c), c) for want, cs in CASES.items() for c in cs if kind(c) != want]
block = "Department of Medicine (Hopkins, Xie), McMaster; Patient partner and person living with PCC (Beaulieu), Montreal"
got = judge({"authors": [{"name": n, "group": False, "affs": [block]} for n in ("A Hopkins", "B Xie", "C Beaulieu")]})
if [g["n"] for g in got] != [3]: bad.append(("only author 3", got, "shared address block"))
# A patient role in an address that covers several authors must not make author 1 the patient.
SHARED = [(0, "Anna Balaban; Deborah Collyar", "Mayo Clinic; Deborah Collyar, Patient Advocate in Research, Danville, CA"), (0, "Anna Basch; Diane Paul", "Memorial Hospital, New York; Patient Advocate, New York, NY (DP)"),
  (0, "Anna Li; Ben Ho", "Oxford University Hospitals, Oxford. " * 8 + "Patient representative, UK"), (1, "Mike Bleskie; Ann Lee", "Patient partner (Bleskie), Ottawa, Ont"),
  (1, "Kai Sole", "Patient author. " + "Long biography. " * 30), (1, "Rose Hill; Ann Lee", "Patient Partner, Holiday, FL, USA")]
for want, names, aff in SHARED:
    g = judge({"authors": [{"name": n, "group": False, "affs": [aff] if k == 0 else []} for k, n in enumerate(names.split("; "))]})
    if [x["n"] for x in g] != [want]: bad.append((want, g, aff[:80]))
# Statements in which an author says they are a patient, and lookalikes. Initials changed.
SAID = [(1, "coi", "AB has lived experience of Long COVID."), (1, "coi", "Competing interests: CD lives with adrenal cancer."), (1, "coi", "XY was diagnosed with ME/CFS in 2006."),
  (1, "coi", "All authors have lived experience of diabetes."), (1, "coi", "She is also a person with Long COVID."), (0, "coi", "AB received a grant from the National Association of People Living with HIV."),
  (0, "coi", "The authors declare no competing interests."), (0, "coi", "EF received payment for a legal case about a person with dementia."),
  (1, "abstract", "This article is co-authored by a patient living with asthma and a physician."), (1, "abstract", "Both the authors live with ME/CFS."), (1, "title", "When the Physician Becomes the Patient"),
  (0, "abstract", "She was diagnosed with herpes zoster and treated."), (0, "abstract", "Communication from physician to patient was poor."), (0, "abstract", "Diaries were written by the patient, visitors and staff.")]
for want, field, s in SAID:
    if bool(check({"pmid": "0", "title": "", "abstract": "", "coi": ""} | {field: s})) != bool(want): bad.append((want, not want, s))
# Topic words must not match inside other words.
TOPIC_CASES = [("Remote delivery of exercise", []), ("Adrenal crisis", ["Diabetes and hormones"]), ("Liver transplant", ["Gut and liver"]), ("End-stage renal disease", ["Kidney"])]
for title, want in TOPIC_CASES:
    if topics({"title": title, "keywords": [], "mesh": [], "pmid": "0"}, set()) != want: bad.append((want, "other topics", title))
# Watch lists: the disease a title names, under its everyday name, and headlines worth keeping
from lists import names, rare
from news import keep
KNOWN = names()
RARE = [("Living with haemophilia A in Ireland", ["Hemophilia"]), ("Advanced non-small cell lung cancer", []), ("Bronchiectasis unrelated to cystic fibrosis", []), ("Late-onset Pompe disease", ["Pompe disease"]),
  ("Scleroderma and myasthenia gravis", ["Systemic sclerosis", "Myasthenia gravis"]), ("Crohn's disease and colitis", []), ("Lyme disease in children", []), ("Interstitial lung diseases", ["Interstitial lung disease"])]
for title, want in RARE:
    if rare(title, KNOWN) != want: bad.append((want, rare(title, KNOWN), title))
NEWS = [(1, "org", "European Parliament overwhelmingly backs an EU Action Plan on Rare Diseases"), (1, "org", "CURE SYNGAP1 announces $111,960 investment"), (0, "org", "Amsterdam Marathon: 31st October 2027"),
  (0, "org", "Rare Voices Australia Is Hiring: Grants Coordinator"), (0, "press", "Medicaid Changes Are Coming. Here's What To Know"), (1, "press", "Patients sue insurer and push Congress for a new policy")]
for want, kind_, title in NEWS:
    if keep(title, "", kind_) != bool(want): bad.append((want, not want, title))
# Home addresses are not repeated
from rules import street
STREETS = [("Independent Patient Researcher, 12 Oak Rd, Boulder, CO 80303, United States", "Independent Patient Researcher, Boulder, CO 80303, United States"), ("Patient Partner, 6 Elm Circle, #B, St. Paul, MN, USA", "Patient Partner, St. Paul, MN, USA"),
  ("Patient advocate, 11A Lynn Street, Brunswick, Victoria 3056 Australia", "Patient advocate, Brunswick, Victoria 3056 Australia"), ("Patient author, London, UK", "Patient author, London, UK"), ("Independent Patient Advocate, 9 Marsh Road Downham Market, Norfolk PE38 9ZZ, UK", "Independent Patient Advocate, Downham Market, Norfolk, UK"),
  ("Patient Network, Bergstrasse 3, 8032 Zurich, Switzerland", "Patient Network, 8032 Zurich, Switzerland"), ("Patient partner, 7 rue des Lilas, Paris, France", "Patient partner, Paris, France"), ("Association #ApresJ20 Covid Long France", "Association #ApresJ20 Covid Long France")]
for raw, want in STREETS:
    if street(raw) != want: bad.append((want, street(raw), raw))
# Grants: a named patient group or a patient on the team counts; a general promise doesn't
from updates import reason, tidy
from lists import country
WHY = [(1, "A patient representative is a co-applicant on the study."), (1, "We have a formal partnership with the TMJ Association, a patient advocacy organization."), (1, "A co-investigator with lived experience of bipolar disorder is part of our research team."),
  (0, "We will engage patient advocacy groups and industry partners."), (0, "Working with Mayo Foundation investigators and patient advocates focused on myeloma."), (0, "Findings will be shared with the Stroke Association, a patient advocacy organization."),
  (0, "A member of our team has expertise in working with young patients.")]
for want, text in WHY:
    if bool(reason(text, [])) != bool(want): bad.append((want, reason(text, []), text))
PLACE = [("Patient author, Toronto, ON", "Canada"), ("Patient partner, Leeds, UK", "United Kingdom"), ("Patient advocate, Oakland, CA", "United States"), ("Patient, Ottawa, ON, Canada", "Canada"), ("Patient author", ""), ("Patient, Utrecht, the Netherlands.", "Netherlands")]
for text, want in PLACE:
    if country(text) != want: bad.append((want, country(text), text))
if tidy("UNIV OF NORTH CAROLINA") != "University of North Carolina": bad.append(("tidy", tidy("UNIV OF NORTH CAROLINA"), ""))
# Statements inside the article: the role has to belong to one of the paper's own authors
import fulltext as ft
TEAM = [({"SG", "SLG"}, "Sarah", "Green"), ({"MB", "MJB"}, "Maria", "Bell"), ({"KO"}, "Kim", "Olsen")]
INSIDE = [(1, "MB (Patient representative) reviewed the draft."), (1, "SG and KO are patient partners and read the final draft."), (1, "Kim Olsen, BSc (patient partner), contributed to study design."),
  (1, "SG wrote a section of the paper and provided reflections as an expert by experience."), (1, "KO is a carer of a person with brain injury."), (1, "M.B.: patient research partner."), (1, "Authors with lived experience include KO."),
  (0, "SG consulted with the three patient partners."), (0, "MB and KO recruited the patient representatives."), (0, "ZZ (patient partner) reviewed the draft."), (0, "SG received speaking fees from the Patient Expert Center."),
  (0, "We thank the patient partners. KO drafted the paper."), (0, "MB is a patient safety researcher.")]
for want, text in INSIDE:
    if bool(ft.roles(text, TEAM)) != bool(want): bad.append((want, ft.roles(text, TEAM), text))
WIDER = [(0, "Patient and Carer Experience, Clinical Governance, Sydney"), (1, "Family Advisor, Leeds, UK"), (1, "Patientenvertretung, Essen, Germany"), (0, "Former manager of Patient and Family Centred Care, Calgary"), (0, "Family Advisory Health Centres, Ravenna, Italy")]
for want, text in WIDER:
    if (kind(text) == "patient") != bool(want): bad.append((want, kind(text), text))
TOTAL = len(INSIDE) + len(WIDER) + len(WHY) + len(PLACE) + 1 + sum(map(len, CASES.values())) + len(STREETS) + len(RARE) + len(NEWS) + 1 + len(SHARED) + len(SAID) + len(TOPIC_CASES)
for b in bad: print("FAIL want %s got %s: %s" % b)
print("%d of %d pass" % (TOTAL - len(bad), TOTAL))
raise SystemExit(bool(bad))
