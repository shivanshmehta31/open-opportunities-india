"""Post today's new internships / fresher roles to Telegram and/or Discord.

Set repository secrets (all optional):
  TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID   (e.g. @your_channel)
  DISCORD_WEBHOOK_URL
  SITE_URL                                 (link added at the end of the digest)
"""
import json
import os
import sys
from pathlib import Path

from .http import get_json

ROOT = Path(__file__).resolve().parent.parent


def digest(jobs, site_url, limit=15):
    new = [j for j in jobs if j.get("is_new") and j["level"] in ("Internship", "Entry level")]
    if not new:
        return None
    lines = [f"🆕 {len(new)} new internships & fresher roles today"]
    for j in new[:limit]:
        lines.append(f"• {j['title']} — {j['company']} ({j['location'] or 'India'})\n  {j['url']}")
    if len(new) > limit:
        lines.append(f"…and {len(new) - limit} more")
    if site_url:
        lines.append(f"\nBrowse all: {site_url}")
    return "\n".join(lines)


def main():
    jobs = json.loads((ROOT / "site" / "data" / "jobs.json").read_text(encoding="utf-8"))
    text = digest(jobs, os.environ.get("SITE_URL", ""))
    if not text:
        print("Nothing new to announce.")
        return 0
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and chat:
        get_json(f"https://api.telegram.org/bot{tok}/sendMessage", method="POST",
                 body={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}, retries=0)
        print("Sent Telegram digest.")
    hook = os.environ.get("DISCORD_WEBHOOK_URL")
    if hook:
        get_json(hook, method="POST", body={"content": text[:1900]}, retries=0)
        print("Sent Discord digest.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
