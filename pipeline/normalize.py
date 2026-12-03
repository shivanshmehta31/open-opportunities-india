"""Turn raw postings from any source into one schema, and classify them.

Every job the site shows has these fields:
  id, origin, source, company, title, location, remote, type, level,
  category, skills, posted, url, salary, snippet, first_seen, last_seen, is_new
"""
import hashlib
import html
import re
from datetime import datetime, timezone

# ---------------------------------------------------------------- location
INDIA_PLACES = [
    "india", "bengaluru", "bangalore", "mumbai", "navi mumbai", "delhi", "new delhi",
    "ncr", "delhi ncr", "gurgaon", "gurugram", "noida", "greater noida", "ghaziabad",
    "faridabad", "hyderabad", "secunderabad", "chennai", "pune", "kolkata", "ahmedabad",
    "gandhinagar", "jaipur", "kochi", "cochin", "trivandrum", "thiruvananthapuram",
    "coimbatore", "chandigarh", "mohali", "indore", "bhopal", "lucknow", "bhubaneswar",
    "nagpur", "vadodara", "surat", "mysore", "mysuru", "mangalore", "visakhapatnam",
    "vizag", "goa", "dehradun", "kanpur", "patna", "ranchi", "guwahati", "madurai",
]
_INDIA_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p in INDIA_PLACES) + r")\b", re.I)
_REMOTE_RE = re.compile(r"\b(remote|anywhere|worldwide|global|work from home|wfh|distributed)\b", re.I)
_OPEN_REGION_RE = re.compile(r"\b(worldwide|global|anywhere|apac|asia|asia[- ]pacific|south asia)\b", re.I)
_CLOSED_REGION_RE = re.compile(
    r"\b(us|usa|u\.s\.|united states|americas|north america|canada|latam|latin america|"
    r"europe|eu|emea|uk|united kingdom|germany|france|spain|poland|brazil|mexico|"
    r"australia|new zealand|japan|singapore only|est|pst|cet)\b", re.I)


def is_india_eligible(location, *, remote=False, company_remote_ok=False):
    """True if the role is in India, or remote and open to India."""
    loc = location or ""
    if _INDIA_RE.search(loc):
        return True
    if remote or _REMOTE_RE.search(loc):
        if _OPEN_REGION_RE.search(loc):
            return True
        if _CLOSED_REGION_RE.search(loc):
            return False
        # Plain "Remote": only trust it for companies known to hire globally.
        return company_remote_ok
    return False


# ---------------------------------------------------------------- level
_INTERN_RE = re.compile(
    r"\b(intern|interns|internship|summer trainee|industrial trainee|apprentice|apprenticeship|co-?op|"
    r"summer analyst|summer associate|student|working student|fellowship)\b", re.I)
_ENTRY_RE = re.compile(
    r"\b(new grad|new graduate|graduate|grad|fresher|freshers|entry[- ]level|junior|jr\.?|"
    r"early career|campus|university hire|associate|trainee|management trainee|"
    r"202[4-8] (batch|grads?|graduates?|passouts?))\b"
    r"|\b(engineer|developer|analyst|sde|scientist|consultant)[ -]?(i|1)\b", re.I)
_STRONG_SENIOR_RE = re.compile(
    r"\b(senior|sr\.?|staff|principal|lead|head|director|vp|vice president|chief|"
    r"architect|manager ii|iii|iv|v)\b", re.I)
_SENIOR_RE = re.compile(r"\b(manager|ii|2|3|expert|specialist)\b", re.I)
_SDE_LEVEL_RE = re.compile(r"\b(sde|mts|swe|l)\s?-?\s?([2-6]|ii|iii|iv)\b", re.I)
# "3+ years of experience", "experience of 2-4 yrs", "(Experience : 6-9 yrs)"
_YEARS = r"(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?(?:years|yrs|year)\b"
_EXP_AFTER_RE = re.compile(_YEARS + r"[^.\n]{0,40}?experience", re.I)
_EXP_BEFORE_RE = re.compile(r"experience[^.\n]{0,30}?" + _YEARS, re.I)


def min_years(text):
    """Smallest 'N years of experience' requirement mentioned, or None."""
    nums = [int(m.group(1)) for rx in (_EXP_AFTER_RE, _EXP_BEFORE_RE) for m in rx.finditer(text or "")]
    nums = [n for n in nums if n <= 25]
    return min(nums) if nums else None


def classify_level(title, text="", hint=""):
    """hint: the source's own experience label, if it has one (e.g. 'Entry Level')."""
    t = (title or "").replace("_", " ")
    h = (hint or "").lower()
    if _INTERN_RE.search(t) or "intern" in h:
        return "Internship"
    strong = _STRONG_SENIOR_RE.search(t) or _SDE_LEVEL_RE.search(t)
    if strong:
        return "Experienced"
    yrs = min_years(f"{t}. {text or ''}")
    if yrs is not None:
        return "Entry level" if yrs <= 1 else "Experienced" if yrs >= 3 else (
            "Entry level" if _ENTRY_RE.search(t) else "Not specified")
    if any(w in h for w in ("entry", "graduate", "fresher", "junior")) or _ENTRY_RE.search(t):
        return "Entry level"
    if any(w in h for w in ("senior", "mid", "director", "executive", "experienced")) or _SENIOR_RE.search(t):
        return "Experienced"
    return "Not specified"


# ---------------------------------------------------------------- category
CATEGORIES = [
    ("Design", r"\b(design|designer|ux|ui|visual|illustrat|motion graphics|creative)\b"),
    ("Data & AI", r"\b(data|machine learning|ml|ai|artificial intelligence|deep learning|"
                  r"nlp|computer vision|llm|genai|analytics|scientist|mlops|research scientist)\b"),
    ("Product", r"\b(product manager|product owner|apm|product management|product analyst)\b"),
    ("Software Engineering", r"\b(engineer|engineering|developer|sde|software|backend|back-end|"
                             r"frontend|front-end|full[- ]?stack|mobile|android|ios|devops|sre|"
                             r"cloud|platform|infrastructure|qa|test|security|firmware|embedded|"
                             r"programmer|web)\b"),
    ("Research", r"\b(research|researcher|phd)\b"),
    ("Business & Ops", r"\b(sales|marketing|operations|ops|finance|accounting|hr|human resources|"
                       r"recruit|talent|business|account|customer|support|success|content|"
                       r"legal|policy|consultant|strategy|growth|community|partnerships)\b"),
]
_CAT_RES = [(name, re.compile(rx, re.I)) for name, rx in CATEGORIES]


def classify_category(title):
    for name, rx in _CAT_RES:
        if rx.search(title or ""):
            return name
    return "Other"


# ---------------------------------------------------------------- skills
SKILLS = {
    "Python": r"\bpython\b", "Java": r"\bjava\b", "JavaScript": r"\bjavascript\b",
    "TypeScript": r"\btypescript\b", "React": r"\breact(\.js)?\b", "Node.js": r"\bnode(\.js)?\b",
    "Go": r"\bgolang\b", "C++": r"c\+\+", "SQL": r"\bsql\b", "AWS": r"\baws\b",
    "GCP": r"\bgcp\b|google cloud", "Azure": r"\bazure\b", "Kubernetes": r"\bkubernetes\b|\bk8s\b",
    "Docker": r"\bdocker\b", "PyTorch": r"\bpytorch\b", "TensorFlow": r"\btensorflow\b",
    "LLMs": r"\bllms?\b|generative ai|genai", "Spark": r"\bspark\b", "Kotlin": r"\bkotlin\b",
    "Swift": r"\bswift\b", "Flutter": r"\bflutter\b", "Django": r"\bdjango\b",
    "Spring": r"\bspring( boot)?\b", "Figma": r"\bfigma\b", "Excel": r"\bexcel\b",
    "Power BI": r"\bpower ?bi\b", "Tableau": r"\btableau\b", "Rust": r"\brust\b",
}
_SKILL_RES = [(name, re.compile(rx, re.I)) for name, rx in SKILLS.items()]


def extract_skills(text, limit=6):
    found = [name for name, rx in _SKILL_RES if rx.search(text or "")]
    return found[:limit]


# ---------------------------------------------------------------- text
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def clean_text(raw):
    """HTML (possibly double-escaped, as Greenhouse sends it) -> plain text."""
    if not raw:
        return ""
    s = html.unescape(html.unescape(str(raw)))
    s = _TAG_RE.sub(" ", s)
    return _WS_RE.sub(" ", html.unescape(s)).strip()


def snippet(text, n=260):
    text = clean_text(text)
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


# ---------------------------------------------------------------- dates
def to_iso_date(value):
    """Accept ISO strings, 'YYYY-MM-DD HH:MM:SS UTC', or epoch s/ms. Return YYYY-MM-DD or ''."""
    if value in (None, "", 0):
        return ""
    try:
        if isinstance(value, (int, float)):
            ts = value / 1000 if value > 1e11 else value
            return datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()
        s = str(value).strip().replace(" UTC", "").replace("Z", "+00:00")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return s
        s = s.replace(" ", "T", 1) if re.match(r"\d{4}-\d{2}-\d{2} \d", s) else s
        return datetime.fromisoformat(s).date().isoformat()
    except (ValueError, OverflowError, OSError):
        m = re.search(r"\d{4}-\d{2}-\d{2}", str(value))
        return m.group(0) if m else ""


# ---------------------------------------------------------------- type
def employment_type(raw, level, title=""):
    r = (raw or "").lower().replace("_", "").replace("-", "").replace(" ", "")
    if level == "Internship" or "intern" in r:
        return "Internship"
    if "parttime" in r or re.search(r"\bpart[- ]time\b", title, re.I):
        return "Part-time"
    if "contract" in r or "temporary" in r or "freelance" in r or re.search(r"\bcontract\b", title, re.I):
        return "Contract"
    return "Full-time"


# ---------------------------------------------------------------- build
def make_job(*, origin, source, company, title, location, url, posted="", remote=False,
             raw_type="", text="", salary="", level_hint="", extra_tags=None):
    """Create a normalized job dict. `text` is plain or HTML description."""
    title = clean_text(title)
    body = clean_text(text)
    level = classify_level(title, body[:3000], level_hint)
    loc = clean_text(location) or ("Remote" if remote else "")
    is_remote = bool(remote or _REMOTE_RE.search(loc))
    job = {
        "id": hashlib.sha1(f"{origin}|{url}|{title}".encode()).hexdigest()[:12],
        "origin": origin,
        "source": source,
        "company": clean_text(company),
        "title": title,
        "location": loc,
        "remote": is_remote,
        "type": employment_type(raw_type, level, title),
        "level": level,
        "category": classify_category(title),
        "skills": extract_skills(f"{title} {body[:4000]}"),
        "posted": to_iso_date(posted),
        "url": url,
        "salary": clean_text(salary),
        "snippet": snippet(body),
    }
    if extra_tags:
        job["skills"] = (job["skills"] + list(extra_tags))[:8]
    return job


def dedupe_key(job):
    city = (job["location"] or "").split(",")[0]
    raw = f'{job["company"]}|{job["title"]}|{city}'.lower()
    return re.sub(r"[^a-z0-9|]", "", raw)
