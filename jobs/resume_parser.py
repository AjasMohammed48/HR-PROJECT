"""Read a resume (PDF or Word) and pull out profile details.

Runs entirely on this server: no outside service sees the file. Contact details
(email, phone, links) are found reliably; name, role, location and experience
are best guesses, which is why the profile page lets people review them.
"""
import io
import re

from .phone import COUNTRY_CODES, DEFAULT_CC, join_phone, national_digits

MAX_PAGES = 6
MAX_CHARS = 60_000

FIELDS = [  # (key, label) in the order shown to people
    ("full_name", "Full name"),
    ("email", "Email"),
    ("phone", "Mobile number"),
    ("location", "Location"),
    ("current_role", "Current role"),
    ("experience", "Experience"),
    ("notice_period", "Notice period"),
    ("skills", "Key skills"),
    ("linkedin_url", "LinkedIn profile"),
    ("portfolio_url", "Portfolio or website"),
]


class UnreadableResume(Exception):
    pass


# ---------------------------------------------------------------- text

def extract_text(fileobj, filename):
    name = (filename or "").lower()
    data = fileobj.read(6 * 1024 * 1024)
    try:
        if name.endswith(".pdf") or data[:5] == b"%PDF-":
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            parts = []
            for page in reader.pages[:MAX_PAGES]:
                parts.append(page.extract_text() or "")
                if sum(map(len, parts)) > MAX_CHARS:
                    break
            text = "\n".join(parts)
        elif name.endswith(".docx"):
            import docx
            doc = docx.Document(io.BytesIO(data))
            lines = [p.text for p in doc.paragraphs]
            for table in doc.tables:  # many resume templates put contact details in tables
                for row in table.rows:
                    lines.append("  ".join(c.text for c in row.cells))
            text = "\n".join(lines)
        else:
            raise UnreadableResume("Only PDF and .docx files can be read automatically.")
    except UnreadableResume:
        raise
    except Exception as exc:  # corrupt or encrypted files
        raise UnreadableResume("This file couldn't be opened.") from exc
    text = text[:MAX_CHARS].replace(" ", " ").replace("​", "")
    if len(re.sub(r"\s", "", text)) < 40:
        raise UnreadableResume("No text was found. The resume may be a scanned image.")
    return text


# ---------------------------------------------------------------- fields

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
LINKEDIN_RE = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/in/([A-Za-z0-9\-_%]+)", re.I)
URL_RE = re.compile(r"(?:https?://|www\.)[^\s,;|<>()]+|\b(?:github\.com|behance\.net|dribbble\.com|gitlab\.com)/[^\s,;|<>()]+", re.I)
PHONE_RE = re.compile(r"(?<![\w/])(\+?\(?\d{1,4}\)?[\s.\-]?(?:\d[\s.\-]?){6,13}\d)(?![\w/])")
YEARS_RE = re.compile(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b", re.I)
NOTICE_RE = re.compile(r"notice\s*period\s*[:\-–]?\s*([A-Za-z0-9 ]{2,25})", re.I)

HEADINGS = {
    "skills": re.compile(r"^\s*(?:key\s+|technical\s+|core\s+|professional\s+)?(?:skills?|skill\s*set|competencies|expertise|technologies|tools)\s*[:\-]?\s*$", re.I),
    "experience": re.compile(r"^\s*(?:work\s+|professional\s+)?(?:experience|employment(?:\s+history)?|work\s+history)\s*[:\-]?\s*$", re.I),
    "other": re.compile(r"^\s*(?:education|qualifications?|projects?|certifications?|achievements|awards|languages|hobbies|interests|references|personal\s+(?:details|information)|declaration|summary|profile|objective|about\s+me|contact)\s*[:\-]?\s*$", re.I),
}

TITLE_WORDS = (
    "developer", "engineer", "manager", "accountant", "executive", "analyst", "designer", "consultant",
    "officer", "specialist", "lead", "intern", "associate", "assistant", "administrator", "architect",
    "technician", "teacher", "nurse", "coordinator", "supervisor", "director", "head", "representative",
    "recruiter", "programmer", "scientist", "strategist", "marketer", "writer", "editor", "agent",
    "cashier", "clerk", "operator", "driver", "chef", "pharmacist", "auditor", "trainer", "tester",
    "founder", "owner", "advisor", "planner", "controller", "buyer", "secretary", "receptionist",
)
CITIES = (
    "Chennai", "Coimbatore", "Madurai", "Tiruchirappalli", "Trichy", "Salem", "Tirunelveli", "Vellore",
    "Bengaluru", "Bangalore", "Hyderabad", "Mumbai", "Pune", "Delhi", "New Delhi", "Noida", "Gurugram", "Gurgaon",
    "Kolkata", "Ahmedabad", "Jaipur", "Kochi", "Cochin", "Thiruvananthapuram", "Trivandrum", "Kozhikode",
    "Calicut", "Thrissur", "Kannur", "Malappuram", "Kollam", "Palakkad", "Kottayam", "Mangalore", "Mysore", "Mysuru",
    "Visakhapatnam", "Vijayawada", "Lucknow", "Chandigarh", "Indore", "Bhopal", "Nagpur", "Surat", "Goa",
    "Dubai", "Abu Dhabi", "Sharjah", "Ajman", "Al Ain", "Doha", "Riyadh", "Jeddah", "Dammam", "Kuwait",
    "Muscat", "Manama", "Singapore", "Kuala Lumpur", "Colombo", "London", "Toronto",
)
STATES = ("Tamil Nadu", "Kerala", "Karnataka", "Telangana", "Andhra Pradesh", "Maharashtra", "UAE",
          "United Arab Emirates", "Qatar", "Saudi Arabia", "Oman", "Bahrain", "India")
BAD_NAME_WORDS = {"resume", "curriculum", "vitae", "cv", "profile", "contact", "email", "phone", "mobile",
                  "address", "summary", "objective", "page"}


def _lines(text):
    return [re.sub(r"\s+", " ", ln).strip(" •·|-–—\t") for ln in text.splitlines() if ln.strip()]


def _email(text):
    m = EMAIL_RE.search(text)
    return m.group(0).strip(".").lower() if m else ""


def _linkedin(text):
    m = LINKEDIN_RE.search(text.replace(" ", ""))
    return f"https://www.linkedin.com/in/{m.group(1).rstrip('/')}" if m else ""


def _portfolio(text, email):
    domain = email.split("@")[-1] if email else ""
    for m in URL_RE.finditer(text):
        url = m.group(0).rstrip(".,/")
        low = url.lower()
        if "linkedin.com" in low or (domain and domain in low) or "@" in low:
            continue
        return url if low.startswith("http") else "https://" + url
    return ""


def _phone(text):
    codes = sorted((c for c, _ in COUNTRY_CODES), key=len, reverse=True)
    for m in PHONE_RE.finditer(text):
        raw = m.group(1)
        digits = re.sub(r"\D", "", raw)
        if not 8 <= len(digits) <= 15:
            continue
        if re.fullmatch(r"(19|20)\d{2}(19|20)\d{2}", digits):  # "2018 2021" date ranges
            continue
        if raw.strip().startswith("+") or (raw.strip().startswith("00") and len(digits) > 11):
            digits = digits[2:] if raw.strip().startswith("00") else digits
            for cc in codes:
                if digits.startswith(cc) and 6 <= len(digits) - len(cc) <= 12:
                    return join_phone(cc, digits[len(cc):])
            continue
        local = national_digits(DEFAULT_CC, digits)
        if len(local) == 10 and local[0] in "6789":  # Indian mobile
            return join_phone(DEFAULT_CC, local)
        if len(digits) == 12 and digits.startswith("91"):
            return join_phone("91", digits[2:])
    return ""


def _name(lines, email):
    for ln in lines[:8]:
        if EMAIL_RE.search(ln) or re.search(r"\d", ln) or len(ln) > 40:
            continue
        words = ln.replace(".", " ").split()
        if not 2 <= len(words) <= 4:
            continue
        if any(w.lower() in BAD_NAME_WORDS for w in words):
            continue
        if any(w.lower().strip(",") in TITLE_WORDS for w in words):
            continue
        if all(re.fullmatch(r"[A-Za-z][A-Za-z'\-]*", w) for w in words):
            return " ".join(w if not w.isupper() or len(w) <= 2 else w.capitalize() for w in words)
    if email:  # fall back to "priya.raman@..." -> "Priya Raman"
        local = re.split(r"[._\-]", email.split("@")[0])
        parts = [p for p in local if p.isalpha() and len(p) > 1]
        if len(parts) >= 2:
            return " ".join(p.capitalize() for p in parts[:3])
    return ""


def _title(lines):
    def looks_like_title(ln):
        low = ln.lower()
        return (len(ln) <= 70 and not EMAIL_RE.search(ln) and not re.search(r"\d{4,}", ln)
                and any(re.search(rf"\b{w}s?\b", low) for w in TITLE_WORDS))

    def headline(ln):
        # "Full Stack Developer with 4 years ..." -> "Full Stack Developer"
        return re.split(r"\s+(?:with|having|at|for|in)\s+|\s+[|•·–—-]\s+|[.,;:(]", ln, maxsplit=1)[0].strip()
    # 1) a headline near the top, under the name
    for ln in lines[1:6]:
        head = headline(ln)
        if len(head.split()) <= 6 and looks_like_title(head):
            return head
    # 2) the first title inside the experience section
    in_exp = False
    for ln in lines:
        if HEADINGS["experience"].match(ln):
            in_exp = True
            continue
        if in_exp and (HEADINGS["other"].match(ln) or HEADINGS["skills"].match(ln)):
            break
        if in_exp and looks_like_title(ln):
            return re.split(r"\s+[|•·–—]\s+|\s+-\s+|,\s*\d", ln)[0].strip(" ,")[:80]
    return ""


def _location(lines):
    head = "\n".join(lines[:25])
    m = re.search(r"(?:location|address|based in|city)\s*[:\-]\s*([^\n|]{3,60})", head, re.I)
    if m:
        return m.group(1).strip(" ,.")[:60]
    for city in CITIES:
        m = re.search(rf"\b{re.escape(city)}\b(?:\s*,\s*({'|'.join(map(re.escape, STATES))}))?", head)
        if m:
            return m.group(0).strip()
    return ""


def _experience(text):
    best = 0.0
    for m in YEARS_RE.finditer(text):
        around = text[max(0, m.start() - 60): m.end() + 60].lower()
        if "experience" in around or "exp" in around:
            try:
                best = max(best, float(m.group(1)))
            except ValueError:
                pass
    if 0 < best <= 45:
        n = int(best) if best == int(best) else best
        return f"{n} year{'s' if best != 1 else ''}"
    return ""


def _notice(text):
    m = NOTICE_RE.search(text)
    if not m:
        return ""
    val = m.group(1).strip()
    if re.match(r"immediate", val, re.I):
        return "Immediate"
    m2 = re.match(r"(\d{1,3})\s*(days?|weeks?|months?)", val, re.I)
    return f"{m2.group(1)} {m2.group(2).lower()}" if m2 else ""


def _skills(lines, text, known):
    found, seen = [], set()

    def add(s):
        s = " ".join(s.split()).strip(" .,:;-–•·")
        if 1 < len(s) <= 40 and s.lower() not in seen and not re.search(r"\b(19|20)\d{2}\b", s):
            seen.add(s.lower())
            found.append(s)

    in_skills = False
    for ln in lines:
        if HEADINGS["skills"].match(ln):
            in_skills = True
            continue
        if in_skills and (HEADINGS["experience"].match(ln) or HEADINGS["other"].match(ln)):
            break
        if in_skills:
            ln = re.sub(r"^[A-Za-z &/]{2,30}:\s*", "", ln)  # "Languages: Python, Java"
            for part in re.split(r"[,|•·;/]| {2,}", ln):
                if len(part.split()) <= 4:
                    add(part)
        if len(found) >= 25:
            break
    # Well-known skills mentioned anywhere, ignoring place names ("Tamil Nadu") and
    # ones already covered by a longer skill ("GST" inside "GST Filing").
    low = text.lower()
    for place in STATES + CITIES:
        low = re.sub(rf"\b{re.escape(place.lower())}\b", " ", low)
    for k in known:
        if len(found) >= 25:
            break
        kl = k.lower()
        if kl in seen or any(re.search(rf"(?<!\w){re.escape(kl)}(?!\w)", f.lower()) for f in found):
            continue
        if re.search(rf"(?<![\w+#.]){re.escape(kl)}(?![\w+#])", low):
            add(k)
    return ", ".join(found[:20])


def parse(text, known_skills=()):
    lines = _lines(text)
    email = _email(text)
    return {
        "full_name": _name(lines, email),
        "email": email,
        "phone": _phone(text),
        "location": _location(lines),
        "current_role": _title(lines),
        "experience": _experience(text),
        "notice_period": _notice(text),
        "skills": _skills(lines, text, known_skills),
        "linkedin_url": _linkedin(text),
        "portfolio_url": _portfolio(text, email),
    }


def read_resume(fileobj, filename, known_skills=()):
    return parse(extract_text(fileobj, filename), known_skills)
