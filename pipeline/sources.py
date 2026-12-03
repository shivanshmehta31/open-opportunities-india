"""One fetcher per free data source. Each returns a list of normalized jobs.

ATS feeds (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee) are
public, need no key, and list only currently-open roles. Aggregators (Adzuna,
Jooble) need free keys and have rate limits. Remotive and SimplifyJobs are open.
"""
import os
import urllib.parse

from .http import FetchError, get_json
from .normalize import is_india_eligible, make_job


def _keep(job, remote_ok):
    return is_india_eligible(job["location"], remote=job["remote"], company_remote_ok=remote_ok)


# ------------------------------------------------------------------ Greenhouse
def greenhouse(c):
    data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{c['slug']}/jobs?content=true")
    out = []
    for j in data.get("jobs", []):
        locs = [(j.get("location") or {}).get("name", "")]
        locs += [o.get("location") or o.get("name", "") for o in j.get("offices", [])]
        loc = " / ".join(dict.fromkeys(x for x in locs if x))
        job = make_job(origin=f"greenhouse:{c['slug']}", source="Greenhouse",
                       company=c.get("name") or c["slug"], title=j.get("title", ""),
                       location=loc, url=j.get("absolute_url", ""),
                       posted=j.get("first_published") or j.get("updated_at"),
                       text=j.get("content", ""))
        if _keep(job, c.get("remote_ok")):
            out.append(job)
    return out


# ------------------------------------------------------------------ Lever
def lever(c):
    data = get_json(f"https://api.lever.co/v0/postings/{c['slug']}?mode=json")
    out = []
    for j in data if isinstance(data, list) else []:
        cat = j.get("categories") or {}
        locs = [cat.get("location", "")] + list(cat.get("allLocations") or [])
        loc = " / ".join(dict.fromkeys(x for x in locs if x))
        job = make_job(origin=f"lever:{c['slug']}", source="Lever",
                       company=c.get("name") or c["slug"], title=j.get("text", ""),
                       location=loc, url=j.get("hostedUrl", ""), posted=j.get("createdAt"),
                       remote=(j.get("workplaceType") == "remote"),
                       raw_type=cat.get("commitment", ""),
                       text=j.get("descriptionPlain") or j.get("description", ""))
        if _keep(job, c.get("remote_ok")):
            out.append(job)
    return out


# ------------------------------------------------------------------ Ashby
def ashby(c):
    data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{c['slug']}?includeCompensation=true")
    out = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location", "")] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        loc = " / ".join(dict.fromkeys(x for x in locs if x))
        comp = (j.get("compensation") or {}).get("compensationTierSummary", "")
        job = make_job(origin=f"ashby:{c['slug']}", source="Ashby",
                       company=c.get("name") or c["slug"], title=j.get("title", ""),
                       location=loc, url=j.get("jobUrl") or j.get("applyUrl", ""),
                       posted=j.get("publishedAt"),
                       remote=bool(j.get("isRemote")) or j.get("workplaceType") == "Remote",
                       raw_type=j.get("employmentType", ""),
                       text=j.get("descriptionPlain") or j.get("descriptionHtml", ""), salary=comp)
        if _keep(job, c.get("remote_ok")):
            out.append(job)
    return out


# ------------------------------------------------------------------ SmartRecruiters
def smartrecruiters(c, max_pages=5):
    out, offset = [], 0
    for _ in range(max_pages):
        data = get_json(f"https://api.smartrecruiters.com/v1/companies/{c['slug']}/postings"
                        f"?country=in&limit=100&offset={offset}")
        rows = data.get("content", [])
        for j in rows:
            l = j.get("location") or {}
            loc = ", ".join(x for x in [l.get("city"), l.get("region"), "India"] if x)
            job = make_job(origin=f"smartrecruiters:{c['slug']}", source="SmartRecruiters",
                           company=(j.get("company") or {}).get("name") or c.get("name") or c["slug"],
                           title=j.get("name", ""), location=loc,
                           url=f"https://jobs.smartrecruiters.com/{c['slug']}/{j.get('id')}",
                           posted=j.get("releasedDate"), remote=bool(l.get("remote")),
                           raw_type=(j.get("typeOfEmployment") or {}).get("label", ""),
                           level_hint=(j.get("experienceLevel") or {}).get("label", ""))
            out.append(job)  # already filtered to India by the API
        offset += 100
        if len(rows) < 100:
            break
    return out


# ------------------------------------------------------------------ Workable
def workable(c):
    data = get_json(f"https://apply.workable.com/api/v1/widget/accounts/{c['slug']}?details=true")
    out = []
    for j in data.get("jobs", []):
        locs = [", ".join(x for x in [j.get("city"), j.get("country")] if x)]
        locs += [", ".join(x for x in [l.get("city"), l.get("country")] if x) for l in j.get("locations") or []]
        loc = " / ".join(dict.fromkeys(x for x in locs if x))
        job = make_job(origin=f"workable:{c['slug']}", source="Workable",
                       company=c.get("name") or data.get("name") or c["slug"],
                       title=j.get("title", ""), location=loc,
                       url=j.get("url") or j.get("shortlink", ""),
                       posted=j.get("published_on") or j.get("created_at"),
                       remote=bool(j.get("telecommuting")), raw_type=j.get("employment_type", ""),
                       text=j.get("description", ""))
        if _keep(job, c.get("remote_ok")):
            out.append(job)
    return out


# ------------------------------------------------------------------ Recruitee
def recruitee(c):
    data = get_json(f"https://{c['slug']}.recruitee.com/api/offers/")
    out = []
    for j in data.get("offers", []):
        loc = j.get("location") or ", ".join(x for x in [j.get("city"), j.get("country")] if x)
        s = j.get("salary") or {}
        sal = f"{s.get('min')}–{s.get('max')} {s.get('currency', '')}/{s.get('period', '')}" if s.get("min") else ""
        job = make_job(origin=f"recruitee:{c['slug']}", source="Recruitee",
                       company=j.get("company_name") or c.get("name") or c["slug"],
                       title=j.get("title", ""), location=loc, url=j.get("careers_url", ""),
                       posted=j.get("published_at"), remote=bool(j.get("remote")),
                       raw_type=j.get("employment_type_code", ""), text=j.get("description", ""),
                       salary=sal)
        if _keep(job, c.get("remote_ok")):
            out.append(job)
    return out


# ------------------------------------------------------------------ Remotive
def remotive(cfg):
    data = get_json(f"https://remotive.com/api/remote-jobs?limit={cfg.get('limit', 400)}")
    out = []
    for j in data.get("jobs", []):
        region = j.get("candidate_required_location", "") or "Worldwide"
        job = make_job(origin="remotive", source="Remotive", company=j.get("company_name", ""),
                       title=j.get("title", ""), location=f"Remote ({region})", url=j.get("url", ""),
                       posted=j.get("publication_date"), remote=True,
                       raw_type=j.get("job_type", ""), text=j.get("description", ""),
                       salary=j.get("salary", ""))
        if is_india_eligible(job["location"], remote=True, company_remote_ok=False):
            out.append(job)
    return out


# ------------------------------------------------------------------ Adzuna (free key)
def adzuna(cfg):
    app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        raise FetchError("skipped: ADZUNA_APP_ID / ADZUNA_APP_KEY not set", "skipped")
    out, calls = [], 0
    for q in cfg.get("queries", []):
        for page in range(1, cfg.get("pages_per_query", 1) + 1):
            if calls >= cfg.get("max_calls_per_run", 20):
                return out
            params = urllib.parse.urlencode({
                "app_id": app_id, "app_key": app_key, "results_per_page": 50,
                "what": q, "max_days_old": cfg.get("max_days_old", 14),
                "content-type": "application/json"})
            data = get_json(f"https://api.adzuna.com/v1/api/jobs/in/search/{page}?{params}")
            calls += 1
            for j in data.get("results", []):
                lo, hi = j.get("salary_min"), j.get("salary_max")
                sal = ""
                if lo and str(j.get("salary_is_predicted")) != "1":
                    sal = f"₹{int(lo):,}" + (f"–₹{int(hi):,}" if hi and hi != lo else "") + " /yr"
                out.append(make_job(origin="adzuna", source="Adzuna",
                                    company=(j.get("company") or {}).get("display_name", ""),
                                    title=j.get("title", ""),
                                    location=(j.get("location") or {}).get("display_name", "India"),
                                    url=j.get("redirect_url", ""), posted=j.get("created"),
                                    raw_type=j.get("contract_time") or j.get("contract_type", ""),
                                    text=j.get("description", ""), salary=sal))
            if len(data.get("results", [])) < 50:
                break
    return out


# ------------------------------------------------------------------ Jooble (free key, small cap)
def jooble(cfg):
    key = os.environ.get("JOOBLE_API_KEY")
    if not key:
        raise FetchError("skipped: JOOBLE_API_KEY not set", "skipped")
    out = []
    for q in cfg.get("queries", [])[: cfg.get("max_calls_per_run", 3)]:
        data = get_json(f"https://jooble.org/api/{key}", method="POST",
                        body={"keywords": q, "location": "India"})
        for j in data.get("jobs", []):
            out.append(make_job(origin="jooble", source="Jooble", company=j.get("company", ""),
                                title=j.get("title", ""), location=j.get("location", "India"),
                                url=j.get("link", ""), posted=j.get("updated"),
                                raw_type=j.get("type", ""), text=j.get("snippet", ""),
                                salary=j.get("salary", "")))
    return out


# ------------------------------------------------------------------ SimplifyJobs (GitHub JSON)
def simplify(cfg):
    out = []
    for url in cfg.get("urls", []):
        data = get_json(url, timeout=40)
        for j in data if isinstance(data, list) else []:
            if not j.get("active", True) or j.get("is_visible") is False:
                continue
            loc = " / ".join(j.get("locations") or [])
            job = make_job(origin="simplify", source="SimplifyJobs", company=j.get("company_name", ""),
                           title=j.get("title", ""), location=loc, url=j.get("url", ""),
                           posted=j.get("date_posted"))
            if is_india_eligible(loc, remote=job["remote"], company_remote_ok=False):
                out.append(job)
    return out


ATS_FETCHERS = {
    "greenhouse": greenhouse, "lever": lever, "ashby": ashby,
    "smartrecruiters": smartrecruiters, "workable": workable, "recruitee": recruitee,
}
FEED_FETCHERS = {"remotive": remotive, "adzuna": adzuna, "jooble": jooble, "simplify": simplify}
