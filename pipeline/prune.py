"""Remove companies whose careers board no longer exists (HTTP 404) from config.

    python -m pipeline.prune site/data/meta.json      # after a local run
    python -m pipeline.prune meta.json --dry-run      # just list them
"""
import json
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config" / "sources.json"


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    meta = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    dead = {o for o, h in meta.get("health", {}).items()
            if not h.get("ok") and ("HTTP 404" in h.get("error", "") or "HTTP 410" in h.get("error", ""))}
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    removed = []
    for ats, companies in cfg["ats"].items():
        removed += [f"{ats}:{c['slug']}" for c in companies if f"{ats}:{c['slug']}" in dead]
        cfg["ats"][ats] = [c for c in companies if f"{ats}:{c['slug']}" not in dead]
    print(f"{len(removed)} dead boards: " + ", ".join(removed) if removed else "No dead boards.")
    if removed and "--dry-run" not in argv:
        CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("config/sources.json updated.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
