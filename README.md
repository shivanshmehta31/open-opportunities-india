# Open Opportunities India

A free, auto-updating portal of **internships and fresher / entry-level jobs open to India**, pulled straight from company career boards and free job APIs. No server, no database, no monthly bill: GitHub Actions fetches the data every 6 hours and GitHub Pages hosts the site.

## What it does

- Reads public career-board feeds (no key needed): **Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee**
- Adds **Remotive** (remote jobs), **SimplifyJobs** (GitHub internship lists) and, with a free key, **Adzuna India**. **Jooble** is supported but off by default.
- Keeps only roles in Indian cities or remote roles open to India (US/EU-only remote roles are dropped)
- Tags every role: Internship / Entry level / Experienced, category (SWE, Data & AI, Product, Design…), job type, top skills
- Removes duplicates (the employer's own board wins over aggregators)
- Drops roles automatically once the employer closes them; if a feed fails, its last good listings are kept for up to 3 days
- **Jobs**: search, level and city chips, category/type/date/source filters, job detail view, shareable links to a search or a single job
- **Companies**: every company hiring, with role counts and category/city breakdowns
- **Programs**: GSoC, PM Internship Scheme, NITI Aayog, LFX and more (hand-curated in `data/programs.json`)
- **My tracker**: save roles, track status (Applied → Interview → Offer), download as CSV — stored only on the visitor's device
- **Resources**: fake-internship warning signs, resume checklist, cold email / professor email / NOC letter templates
- **Get alerts**: five RSS feeds, optional Telegram/WhatsApp channel buttons, add-to-home-screen
- **About**: how it works, feed status, suggest-a-company form, disclaimer
- Installable on phones (web manifest), SEO basics (sitemap, robots, Open Graph)
- Optional daily **Telegram / Discord digest**

Pure Python standard library: nothing to `pip install`.

## Deploy in 10 minutes

1. Create a new **public** GitHub repo and push this folder to `main`.
2. **Settings → Actions → General → Workflow permissions** → choose *Read and write permissions*.
3. **Actions** tab → *Update listings* → **Run workflow**. The first run takes 1–3 minutes.
4. **Settings → Pages** → Source: *Deploy from a branch* → Branch: `gh-pages` / root → Save.
5. Your portal is live at `https://<your-username>.github.io/<repo-name>/` and refreshes every 6 hours.

### Optional free keys (Settings → Secrets and variables → Actions)

| Secret | Where to get it | What it adds |
|---|---|---|
| `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | developer.adzuna.com (free sign-up) | Thousands of Indian listings from many job sites. Runs once a day, 20 calls, inside the free limits. |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | @BotFather on Telegram; add the bot as admin of your channel | Daily morning digest of new internships and fresher roles |
| `DISCORD_WEBHOOK_URL` | Discord channel → Integrations → Webhooks | Same digest on Discord |
| `JOOBLE_API_KEY` | jooble.org/api/about | Small extra feed (the free key has a low request cap, so it's off by default) |

## Growing the listings — the important part

Coverage depends on how many companies are in `config/sources.json`. Each company you add brings in all its open India roles, every run, for free.

```bash
python -m pipeline.add https://jobs.lever.co/acme "Acme"
python -m pipeline.add https://boards.greenhouse.io/acme "Acme"
python -m pipeline.add https://jobs.ashbyhq.com/acme "Acme" --remote-ok   # hires remote worldwide
```

To find a company's board: open its careers page and click any job. If the link goes to `greenhouse.io`, `lever.co`, `ashbyhq.com`, `smartrecruiters.com`, `workable.com` or `recruitee.com`, the word after the domain is the slug. Companies with their own in-house careers site (Infosys, TCS, Flipkart and similar) can't be read this way; list them under *Programs* or link out.

After every run, the **Sources** tab (and `site/data/meta.json`) lists feeds that failed. A 404 means a wrong or retired slug: fix or remove it. The starter list is a starting point; a few slugs may need correcting on the first run.

Students can suggest companies through the issue form (*Issues → New issue → Add a company or program*).

## Site settings

Edit `config/site.json`: site name, tagline, URL, maintainer, and your Telegram/WhatsApp channel links (buttons appear on the *Get alerts* page once filled in).

## Clean out dead companies

After a run, download `data/meta.json` from the live site and run:

```bash
python -m pipeline.prune meta.json      # removes boards that returned 404
```

## Run locally

```bash
python -m unittest discover -s tests -v                    # tests (offline)
python -m pipeline.build --fixtures tests/fixtures         # demo data with fictional companies
python -m pipeline.build                                   # live fetch
cd site && python -m http.server 8000                      # open http://localhost:8000
```

## Files

```
config/sources.json      companies per ATS + feed settings
data/programs.json       hand-curated programs (edit freely)
pipeline/sources.py      one fetcher per source
pipeline/normalize.py    India filter, level/category/skill tagging
pipeline/build.py        merge, dedupe, expiry, writes site/data/*.json + feed.xml
pipeline/notify.py       Telegram / Discord digest
pipeline/add.py          add a company from its careers URL
site/index.html          the portal (single file, no framework)
.github/workflows/update.yml   schedule + deploy
```

## Rules to stay on the right side of sources

- Only official public feeds and APIs are used. Don't add scrapers for Internshala, Naukri, LinkedIn or Unstop: their terms forbid it. The Programs tab links to them instead.
- Adzuna listings are labelled "Jobs by Adzuna" and Remotive listings link back to Remotive, as their terms require. Adzuna's free tier is meant for development; read their terms before running at scale.
- Every listing links to the employer's own page. The site never collects applications or personal data. Saved jobs live only in the visitor's browser.

MIT licence.
