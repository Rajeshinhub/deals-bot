"""
RS Daily Loots and Deals — scheduled Telegram publisher.

Environment variables:
  TG_TOKEN  Telegram bot token (GitHub Actions secret)
  TG_CHAT   Channel username, e.g. @rs_dailydeals_india

deals.txt format (one deal per line):
  https://www.amazon.in/... | Product title | Optional short note

IMPORTANT:
- Paste the exact Amazon Special Link generated in Associates Central.
- This bot deliberately does NOT create, rewrite, shorten, or append affiliate tags.
- Do not add prices/discount claims unless you verify them immediately before posting.
"""

import html
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import requests

TOKEN = os.environ["TG_TOKEN"]
CHAT = os.environ.get("TG_CHAT", "@rs_dailydeals_india")
DEALS_FILE = Path("deals.txt")
STATE_FILE = Path("posted.json")
MAX_POSTS_PER_RUN = int(os.environ.get("MAX_POSTS_PER_RUN", "1"))
DISCLOSURE = "As an Amazon Associate I earn from qualifying purchases. #ad"

# Accept common Amazon domains and Amazon short-link hosts. Keep the original URL unchanged.
ALLOWED_HOSTS = {
    "amazon.in", "www.amazon.in", "amzn.in", "amzn.to",
    "a.co", "link.amazon", "www.amazon.com"
}

def load_seen():
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return set(data if isinstance(data, list) else [])
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

def save_seen(seen):
    STATE_FILE.write_text(
        json.dumps(sorted(seen), indent=2) + "\n",
        encoding="utf-8"
    )

def valid_amazon_link(url):
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return parsed.scheme == "https" and (
            host in ALLOWED_HOSTS or host.endswith(".amazon.in")
        )
    except ValueError:
        return False

def read_deals():
    if not DEALS_FILE.exists():
        print("deals.txt not found")
        return []
    rows = []
    for line_no, raw in enumerate(DEALS_FILE.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|", 2)]
        url = parts[0]
        title = parts[1] if len(parts) > 1 and parts[1] else "Deal of the day"
        note = parts[2] if len(parts) > 2 else ""
        if not valid_amazon_link(url):
            print(f"Skipping line {line_no}: not a recognised HTTPS Amazon link")
            continue
        rows.append((url, title, note))
    return rows

def telegram_send(url, title, note):
    safe_title = html.escape(title)
    safe_note = html.escape(note)
    message = f"🔥 <b>{safe_title}</b>\n\n"
    if safe_note:
        message += f"{safe_note}\n\n"
    message += f'🛒 <a href="{html.escape(url, quote=True)}">View deal on Amazon</a>\n\n'
    message += f"<i>{html.escape(DISCLOSURE)}</i>"
    response = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={
            "chat_id": CHAT,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": False
        },
        timeout=25
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram API error: {payload}")
    return payload

def main():
    seen = load_seen()
    posted_now = 0
    for url, title, note in read_deals():
        # Exact URL is the de-duplication key; no affiliate URL rewriting.
        if url in seen:
            continue
        telegram_send(url, title, note)
        seen.add(url)
        posted_now += 1
        print(f"Posted: {title}")
        if posted_now >= MAX_POSTS_PER_RUN:
            break
    save_seen(seen)
    print(f"Finished. Posted {posted_now} deal(s).")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
