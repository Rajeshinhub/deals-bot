"""
RS Daily Loots & Deals — candidate selector + Telegram publisher.

Pre-Creators-API mode:
- Reads candidate deals you have verified and added to deals.csv.
- Selects a mix of products marked "trending" and "budget".
- Applies the configured INR price range.
- Posts at most one fresh deal per scheduled run.
- Never scrapes Amazon or fabricates/re-writes affiliate links.

When Amazon Creators API access becomes available, a separate API-backed
candidate importer can populate deals.csv. Until then, product discovery
from Amazon search results must be done manually and the exact Special Link
must be generated in Associates Central.
"""

import csv
import html
import json
import os
import random
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlparse

import requests

TOKEN = os.environ["TG_TOKEN"]
CHAT = os.environ.get("TG_CHAT", "@rs_dailydeals_india")
CSV_FILE = Path("deals.csv")
STATE_FILE = Path("posted.json")

MIN_PRICE = int(os.environ.get("MIN_PRICE_INR", "500"))
MAX_PRICE = int(os.environ.get("MAX_PRICE_INR", "999"))
MAX_POSTS_PER_RUN = int(os.environ.get("MAX_POSTS_PER_RUN", "1"))
MAX_LINK_AGE_HOURS = int(os.environ.get("MAX_LINK_AGE_HOURS", "48"))
DISCLOSURE = "As an Amazon Associate I earn from qualifying purchases. #ad"

ALLOWED_HOSTS = {
    "amazon.in", "www.amazon.in", "amzn.in", "amzn.to",
    "a.co", "link.amazon", "www.amazon.com"
}

def load_state():
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"posted": []}
    except (FileNotFoundError, json.JSONDecodeError):
        return {"posted": []}

def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

def valid_special_link(url):
    """Basic domain/scheme check only; it cannot prove an Associates tag is present."""
    try:
        parsed = urlparse(url.strip())
        host = (parsed.hostname or "").lower()
        return parsed.scheme == "https" and (
            host in ALLOWED_HOSTS or host.endswith(".amazon.in")
        )
    except ValueError:
        return False

def parse_datetime(value):
    # Require ISO-8601 timestamp with timezone, e.g. 2026-12-08T15:30:00+05:30
    dt = datetime.fromisoformat(value.strip())
    if dt.tzinfo is None:
        raise ValueError("verified_at must include a timezone offset")
    return dt.astimezone(timezone.utc)

def load_candidates():
    if not CSV_FILE.exists():
        print("deals.csv not found; no candidates to post.")
        return []

    candidates = []
    now = datetime.now(timezone.utc)

    with CSV_FILE.open(newline="", encoding="utf-8-sig") as f:
        for row_num, row in enumerate(csv.DictReader(f), start=2):
            try:
                url = (row.get("special_link") or "").strip()
                title = (row.get("title") or "").strip()
                category = (row.get("category") or "").strip()
                kind = (row.get("kind") or "").strip().lower()
                price = int(float(row.get("price_inr") or "0"))
                verified_at = parse_datetime(row.get("verified_at") or "")
                note = (row.get("note") or "").strip()

                if not valid_special_link(url):
                    raise ValueError("special_link must be an HTTPS Amazon URL")
                if not title or not category:
                    raise ValueError("title and category are required")
                if kind not in {"trending", "budget"}:
                    raise ValueError("kind must be trending or budget")
                if not MIN_PRICE <= price <= MAX_PRICE:
                    raise ValueError(f"price must be between ₹{MIN_PRICE} and ₹{MAX_PRICE}")
                if now - verified_at > timedelta(hours=MAX_LINK_AGE_HOURS):
                    raise ValueError("price/link verification is too old")
                if verified_at > now + timedelta(minutes=5):
                    raise ValueError("verified_at cannot be in the future")

                candidates.append({
                    "id": (row.get("id") or url).strip(),
                    "special_link": url,
                    "title": title,
                    "category": category,
                    "kind": kind,
                    "price_inr": price,
                    "verified_at": verified_at.isoformat(),
                    "note": note,
                })
            except Exception as exc:
                print(f"Skipping deals.csv row {row_num}: {exc}")

    return candidates

def choose_candidates(candidates, posted_ids, limit):
    fresh = [x for x in candidates if x["id"] not in posted_ids]
    if not fresh:
        return []

    trending = [x for x in fresh if x["kind"] == "trending"]
    budget = [x for x in fresh if x["kind"] == "budget"]

    # Rotate the mix based on the number of already-published deals:
    # alternate trending and budget so neither category dominates.
    state_count = len(posted_ids)
    preferred = "trending" if state_count % 2 == 0 else "budget"
    first_pool = trending if preferred == "trending" else budget
    second_pool = budget if preferred == "trending" else trending

    random.shuffle(first_pool)
    random.shuffle(second_pool)
    ordered = first_pool + second_pool

    selected = []
    for item in ordered:
        if item["id"] not in {x["id"] for x in selected}:
            selected.append(item)
        if len(selected) >= limit:
            break
    return selected

def send_telegram(item):
    title = html.escape(item["title"])
    category = html.escape(item["category"])
    note = html.escape(item["note"])
    price = item["price_inr"]
    url = html.escape(item["special_link"], quote=True)

    message = (
        f"🔥 <b>{title}</b>\n"
        f"🏷️ {category}\n"
        f"💰 Price checked: ₹{price}\n\n"
    )
    if note:
        message += f"{note}\n\n"
    message += f'🛒 <a href="{url}">Check deal on Amazon</a>\n\n'
    message += f"<i>{html.escape(DISCLOSURE)}</i>"

    response = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={
            "chat_id": CHAT,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        },
        timeout=25,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram API error: {payload}")
    return payload

def main():
    state = load_state()
    posted_ids = set(state.get("posted", []))
    candidates = load_candidates()
    selected = choose_candidates(candidates, posted_ids, MAX_POSTS_PER_RUN)

    if not selected:
        print("No eligible new deals. Add freshly verified candidates to deals.csv.")
        return 0

    for item in selected:
        send_telegram(item)
        posted_ids.add(item["id"])
        print(f"Posted [{item['kind']}]: {item['title']}")

    state["posted"] = sorted(posted_ids)
    state["last_run_utc"] = datetime.now(timezone.utc).isoformat()
    save_state(state)
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
