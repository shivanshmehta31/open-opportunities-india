"""RSS feeds (one per audience) and a sitemap for search engines."""
from datetime import datetime, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape

FEEDS = {
    "feed.xml": ("Internships & fresher jobs", lambda j: j["level"] in ("Internship", "Entry level")),
    "feed-internships.xml": ("Internships", lambda j: j["level"] == "Internship"),
    "feed-freshers.xml": ("Fresher / entry-level jobs", lambda j: j["level"] == "Entry level"),
    "feed-data-ai.xml": ("Data & AI roles (early career)",
                         lambda j: j["category"] == "Data & AI" and j["level"] in ("Internship", "Entry level")),
    "feed-remote.xml": ("Remote roles open to India",
                        lambda j: j["remote"] and j["level"] in ("Internship", "Entry level")),
}


def _rss(title, jobs, site_url, limit=150):
    items = []
    for j in jobs[:limit]:
        d = j["posted"] or j["first_seen"]
        try:
            pub = format_datetime(datetime.fromisoformat(d).replace(tzinfo=timezone.utc))
        except ValueError:
            pub = ""
        t = f'{j["title"]} — {j["company"]} ({j["location"] or "India"})'
        desc = f'{j["level"]} · {j["type"]} · {j["category"]}. {j["snippet"]}'
        items.append(
            f"<item><title>{escape(t)}</title><link>{escape(j['url'])}</link>"
            f"<guid isPermaLink=\"false\">{j['id']}</guid><pubDate>{pub}</pubDate>"
            f"<description>{escape(desc)}</description></item>")
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            f"<title>Open Opportunities India — {escape(title)}</title>"
            f"<link>{escape(site_url)}</link>"
            "<description>Auto-updated roles open to candidates in India.</description>"
            + "".join(items) + "</channel></rss>")


def write_rss(jobs, path, site_url=""):
    """Write every feed into path's folder (path is the main feed.xml)."""
    folder = path.parent
    for name, (title, keep) in FEEDS.items():
        (folder / name).write_text(_rss(title, [j for j in jobs if keep(j)], site_url), encoding="utf-8")


def write_sitemap(folder, site_url, generated_at):
    if not site_url:
        return
    pages = ["", "#companies", "#programs", "#resources", "#alerts", "#about"]
    urls = "".join(f"<url><loc>{escape(site_url + p)}</loc><lastmod>{generated_at[:10]}</lastmod></url>"
                   for p in pages)
    (folder / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + urls + "</urlset>", encoding="utf-8")
    (folder / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {site_url}sitemap.xml\n", encoding="utf-8")
