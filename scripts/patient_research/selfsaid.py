"""Find sentences where an author says in the title or abstract that they are a patient. Used by rules.py.
Strict on purpose: calling someone a patient by mistake is worse than missing a paper."""
import re

CLIN = r"(?:physician|doctor|clinician|nurse|surgeon|psychiatrist|oncologist|neurologist|radiologist|anesthesiologist|dermatologist|cardiologist|psychologist|midwife|pharmacist|physiotherapist|GP|general practitioner|medical student|healthcare professional|health care professional|resident)s?"
OWN = [
    rf"\b(?:as|am|being|(?:who|author) (?:is|was))(?: both)? an? (?:\w+ ){{0,2}}{CLIN},? (?:and|turned|as well as|but also)(?: also)? (?:an? )?(?:\w+ ){{0,2}}(?:patient|cancer survivor)s?\b",
    rf"\b{CLIN}[- ]turned[- ]patient|\b(?:when|where|as) (?:the |a )?{CLIN} becomes? (?:the |a )?patient|\b{CLIN} becomes (?:the |a )?patient",
    rf"\bas an? (?:\w+ ){{0,2}}{CLIN} (?:living with|with lived experience)",
    r"\bauthors?(?: \w+)?,? (?:who )?(?:has|have|had|with|brings?|draws? on|live|lives|living|is living|are living)(?: \w+){0,3} (?:lived|personal|first-?hand) experience of\b",
    r"\bauthors? (?:live|lives|living|is living|are living) with\b|\b(?:an?|the|one|first|lead|second|co-?) ?-?authors? (?:is|was|are) (?:also )?(?:an? )?(?:\w+ )?patients?\b(?! (?:advocate|safety))",
    r"\bauthors, (?:who|both|all)(?: of whom)? (?:are|were)(?: also)? patients",
    r"\b(?:co-?)?(?:authored|written) by (?:an? |the )?(?:\w+ )?patients?\b(?=[ ,.;]*(?:with|who|living|and (?:an?|his|her|their)|\.|$))",
    r"\bas a patient myself|\bmy (?:own )?(?:journey|experiences?) as a patient|\bmy own (?:illness|diagnosis|cancer|disease)\b",
]
RX = re.compile("|".join(f"(?:{p})" for p in OWN), re.I)
CLINRX = re.compile(rf"\b{CLIN}\b", re.I)


def sentence(title, abstract):
    """The first sentence that fits, or None. Tags are dropped first."""
    clean = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()
    for part in [clean(title)] + re.split(r"(?<=[.!?])\s+(?=[A-Z\"“])", clean(abstract)):
        if RX.search(part):
            return part
    return None


# Conflict-of-interest statements: "NAA has lived experience of Long COVID", "The author is a person living with HIV".
WHO = r"(?:\b(?:[A-Z]\.? ?-?){2,5}\b\.?|\b(?:[Aa]n? |[Tt]he |[Oo]ne |[Ff]irst |[Ll]ead |[Tt]wo |[Ss]ome |[Aa]ll |[Bb]oth |[Ss]enior |[Ss]everal )*(?:co-?)?[Aa]uthors?|\b[Ss]he|\b[Hh]e|\b[Tt]hey|\bI|\b(?:Dr|Mr|Ms|Mrs|Prof(?:essor)?)\.? [\w'’-]+(?: [\w'’-]+)?|\b[A-Z][a-zà-ÿ]+(?: [A-Z]\.?)? [A-Z][\w'’-]+)"
HAS = (r"(?:has|have|had|brings?|discloses?|declares?|reports?|reported|identif(?:y|ies) as|is|are|was|were|lives?|living)"
       r"(?: (?:also|both|that|having|being|been|personal|they|he|she|a|an|the|as|has|have|is|are|direct|own|their|his|her|expert|individuals?|with|and|themselves|herself|himself)){0,5}")
WHAT = (r"(?:lived[- ]experiences? (?:of|with|as)\b|living[- ]experiences? (?:of|with)\b|(?:a )?(?:person|people|adult|individual|patient|woman|man|parent|physician|clinician|researcher|scientist|nurse)s? (?:living )?with (?!an? (?:interest|financial|patent|research))"
        r"|(?:lives?|living) with\b|diagnosed with\b|patients? (?:authors?|partners?|representatives?|advocates?|research partners?)\b|affected patients?|expert by experience)")
COI = re.compile(rf"{WHO},? (?:who )?(?:also )?(?:{HAS} ?{WHAT}|(?:lives|live) with |acted as an? patient partner)")
# Money, jobs and organisation names that contain the same words.
COINOT = re.compile(r"(?:grants?|fees?|funding|honorari\w+|consult\w*|employ\w*|payments?|support|chair\w*|board|foundation|association|network|society|trust|charity|organi[sz]ation|council)\b[^.;]{0,60}$"
                    r"|\b(?:who|participants?|children|relatives?|cared? for|works?|working|worked) $", re.I)


def disclosure(coi, authors_only=False):
    """The statement in which an author says they have an illness, care for someone who does, or are the patient on the paper. Or None."""
    coi = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", coi or ""))
    for part in re.split(r"(?<=[a-z\)A-Z]{2}[.;])\s+(?=[A-Z])|;\s+", coi):
        m = COI.search(part)
        if m and authors_only and not re.match(r"[\w ,-]*author|I\b|(?:[A-Z]\. ?-?){2,}", m.group(0), re.I if "uthor" in m.group(0) else 0):
            continue  # in an abstract, "she was diagnosed with" is nearly always a case report
        if m and not COINOT.search(part[:m.start()] + re.split(WHAT, m.group(0))[0]):
            return part.strip()
    return None


# Read by hand on 26 Dec 2026 and found not to be an author describing their own illness (or the one they care for).
WRONG = set("""42596575 40087610 37574784 42420982 30355639 41198245 37876009 37079119 31566061 32471824 38849932 17094163 21478425 24092412
24993519 25151271 28270237 15058096 16370132 23819959 31711741 32332363 35703277 33860486 35411697 36606569 38375962 39087742 40095424 42792358 42989249 29403333 20129560 30635600 34506314 39354253 22791531 28515247 40537841 38991485 42742578 39978990 39667813""".split())


def check(rec):
    """(sentence, where it was said, whether it is a clinician) or None."""
    if rec["pmid"] in WRONG:
        return None
    for where, said in (("conflict statement", disclosure(rec["coi"])), ("abstract", disclosure(rec["abstract"], True)), ("abstract", sentence(rec["title"], rec["abstract"]))):
        if said:
            where = "title" if said.rstrip(".") == rec["title"].rstrip(".") else where
            clinician = bool(re.search(rf"{CLIN}[- ](?:turned|becomes?|and an? patient|to patient)|(?:as|being|am)(?: both)? an? (?:\w+ )?{CLIN}|patient and doctor", said, re.I))
            if len(said) > 300:  # keep the part that says it
                m = COI.search(said) or RX.search(said)
                a = max(0, m.start() - 80)
                said = ("… " if a else "") + said[a:a + 280].strip() + " …"
            return said, where, clinician
    return None
