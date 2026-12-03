"""Main entry point: fetch every source, merge, and write the site's data files.

    python -m pipeline.build                 # live run (used by GitHub Actions)
    python -m pipeline.build --prev old.json # keep first-seen dates from last run
    python -m pipeline.build --fixtures tests/fixtures   # offline demo build
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import sources
from .feeds import write_rss, write_sitemap
from .http import FetchError
from .normalize import dedupe_key

ROOT = Path(__file__).resolve().parent.parent
SITE_DATA = ROOT / "site" / "data"

# When two sources list the same role, keep the one closest to the employer.
SOURCE_RANK = {"Greenhouse": 0, "Lever": 0, "Ashby": 0, "SmartRecruiters": 0, "Workable": 0,
               "Recruitee": 0, "SimplifyJobs": 1, "Remotive": 2, "Adzuna": 3, "Jooble": 4}
CARRY_OVER_DAYS = 3        # keep a failed source's old jobs this long
AGGREGATOR_MAX_AGE = 45    # drop Adzuna/Jooble posts older than this (days)


def now_utc():
    return datetime.now(timezone.utc)


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _skip():
    raise FetchError("skipped: not scheduled this hour", "skipped")


def build_tasks(cfg, hour_utc):
    """Return list of (origin, callable) to run."""
    tasks = []
    for ats, companies in cfg.get("ats", {}).items():
        fn = sources.ATS_FETCHERS[ats]
        for c in companies:
            tasks.append((f"{ats}:{c['slug']}", lambda fn=fn, c=c: fn(c)))
    for name, fcfg in cfg.get("feeds", {}).items():
        if not fcfg.get("enabled", True):
            continue
        hours = fcfg.get("run_at_utc_hours")  # e.g. [0] = once a day, to save quota
        if hours is not None and hour_utc not in hours:
            tasks.append((name, _skip))
            continue
        fn = sources.FEED_FETCHERS[name]
        tasks.append((name, lambda fn=fn, fcfg=fcfg: fn(fcfg)))
    return tasks


def run_fixtures(fixture_dir):
    """Offline mode: feed saved API responses through the same parsers."""
    from unittest import mock
    fixture_dir = Path(fixture_dir)
    mapping = load_json(fixture_dir / "map.json", {})

    def fake_get_json(url, **_):
        for needle, fname in mapping.items():
            if needle in url:
                return load_json(fixture_dir / fname, {})
        raise FetchError(f"HTTP 404 for {url}", 404)

    cfg = load_json(fixture_dir / "sources.json", {})
    env = {"ADZUNA_APP_ID": "demo", "ADZUNA_APP_KEY": "demo"}
    with mock.patch.object(sources, "get_json", fake_get_json), mock.patch.dict("os.environ", env):
        return run_all(cfg, hour_utc=0, workers=1)


def run_all(cfg, hour_utc, workers=12):
    jobs, health = [], {}
    tasks = build_tasks(cfg, hour_utc)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(fn): origin for origin, fn in tasks}
        for fut in as_completed(futs):
            origin = futs[fut]
            try:
                got = fut.result()
                jobs.extend(got)
                health[origin] = {"ok": True, "count": len(got)}
            except Exception as e:  # one bad slug must never break the build
                status = getattr(e, "status", None)
                health[origin] = {"ok": False, "skipped": status == "skipped", "error": str(e)[:200]}
    return jobs, health


def merge(fresh, health, prev_jobs, now):
    today = now.date().isoformat()
    prev_by_id = {j["id"]: j for j in prev_jobs}

    # 1. carry over jobs from sources that failed or were skipped this run
    failed = {o for o, h in health.items() if not h["ok"]}
    cutoff = (now - timedelta(days=CARRY_OVER_DAYS)).date().isoformat()
    carried = [j for j in prev_jobs if j.get("origin") in failed and j.get("last_seen", "") >= cutoff]

    # 2. stamp first/last seen
    for j in fresh:
        old = prev_by_id.get(j["id"])
        j["first_seen"] = old["first_seen"] if old else today
        j["last_seen"] = today
    all_jobs = fresh + carried

    # 3. drop stale aggregator listings
    old_cut = (now - timedelta(days=AGGREGATOR_MAX_AGE)).date().isoformat()
    all_jobs = [j for j in all_jobs if not (j["source"] in ("Adzuna", "Jooble") and j["posted"] and j["posted"] < old_cut)]

    # 4. dedupe, keeping the most direct source
    best = {}
    for j in all_jobs:
        k = dedupe_key(j)
        if k not in best or SOURCE_RANK.get(j["source"], 9) < SOURCE_RANK.get(best[k]["source"], 9):
            best[k] = j
    out = list(best.values())
    for j in out:
        j["is_new"] = j["first_seen"] >= (now - timedelta(days=1)).date().isoformat()
    out.sort(key=lambda j: (j["posted"] or j["first_seen"]), reverse=True)
    return out


def summarize(jobs, health, programs, now):
    def count(field):
        d = {}
        for j in jobs:
            d[j[field]] = d.get(j[field], 0) + 1
        return dict(sorted(d.items(), key=lambda kv: -kv[1]))
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "total": len(jobs),
        "new_today": sum(j["is_new"] for j in jobs),
        "companies": len({j["company"] for j in jobs}),
        "programs": len(programs),
        "by_level": count("level"), "by_category": count("category"),
        "by_source": count("source"), "by_type": count("type"),
        "sources_ok": sum(h["ok"] for h in health.values()),
        "sources_failed": sorted(o for o, h in health.items() if not h["ok"] and not h.get("skipped")),
        "health": dict(sorted(health.items())),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config" / "sources.json"))
    ap.add_argument("--prev", default=str(SITE_DATA / "jobs.json"), help="previous jobs.json for first-seen dates")
    ap.add_argument("--out", default=str(SITE_DATA))
    ap.add_argument("--fixtures", help="offline demo: folder of saved API responses")
    ap.add_argument("--site-url", default="")
    args = ap.parse_args(argv)

    now = now_utc()
    if args.fixtures:
        fresh, health = run_fixtures(args.fixtures)
    else:
        fresh, health = run_all(load_json(args.config, {}), hour_utc=now.hour)

    prev = load_json(args.prev, [])
    jobs = merge(fresh, health, prev if isinstance(prev, list) else [], now)
    programs = load_json(ROOT / "data" / "programs.json", [])
    meta = summarize(jobs, health, programs, now)
    meta["demo"] = bool(args.fixtures)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out / "programs.json").write_text(json.dumps(programs, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    site = load_json(ROOT / "config" / "site.json", {})
    site_url = args.site_url or site.get("site_url", "")
    (out / "site.json").write_text(json.dumps(site, ensure_ascii=False, indent=1), encoding="utf-8")
    write_rss(jobs, out.parent / "feed.xml", site_url)
    write_sitemap(out.parent, site_url, meta["generated_at"])

    print(f"{meta['total']} jobs from {meta['companies']} companies "
          f"({meta['new_today']} new). Sources ok: {meta['sources_ok']}, failed: {len(meta['sources_failed'])}")
    for o in meta["sources_failed"]:
        print(f"  ! {o}: {health[o]['error']}")
    if meta["total"] == 0 and not args.fixtures:
        print("No jobs at all — refusing to publish an empty site.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
