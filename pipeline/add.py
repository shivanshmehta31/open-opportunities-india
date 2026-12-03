"""Add a company from its careers-board URL.

    python -m pipeline.add https://jobs.lever.co/acme "Acme" [--remote-ok]
"""
import json
import re
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config" / "sources.json"
PATTERNS = [
    ("greenhouse", r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?([\w-]+)"),
    ("greenhouse", r"boards-api\.greenhouse\.io/v1/boards/([\w-]+)"),
    ("lever", r"jobs\.lever\.co/([\w.-]+)"),
    ("ashby", r"jobs\.ashbyhq\.com/([\w.%-]+)"),
    ("smartrecruiters", r"(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)"),
    ("workable", r"apply\.workable\.com/([\w-]+)"),
    ("recruitee", r"([\w-]+)\.recruitee\.com"),
]


def detect(url):
    for ats, rx in PATTERNS:
        m = re.search(rx, url, re.I)
        if m:
            return ats, m.group(1)
    return None, None


def main(argv):
    if len(argv) < 1:
        print(__doc__)
        return 1
    url, name = argv[0], (argv[1] if len(argv) > 1 and not argv[1].startswith("--") else "")
    ats, slug = detect(url)
    if not ats:
        print("Couldn't recognise that careers board. Supported: Greenhouse, Lever, Ashby, "
              "SmartRecruiters, Workable, Recruitee.")
        return 1
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    lst = cfg["ats"].setdefault(ats, [])
    if any(c["slug"].lower() == slug.lower() for c in lst):
        print(f"{slug} is already in {ats}.")
        return 0
    entry = {"slug": slug, "name": name or slug.replace("-", " ").title()}
    if "--remote-ok" in argv:
        entry["remote_ok"] = True
    lst.append(entry)
    CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Added {entry['name']} ({ats}:{slug}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
