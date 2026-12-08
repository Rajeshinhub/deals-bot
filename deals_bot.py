"""Telegram affiliate deals bot (manual queue + optional RSS feeds).
Secrets: TG_TOKEN, TG_CHAT (e.g. @mychannel), AMAZON_TAG (e.g. mytag-21)
Add deals to deals.txt, one per line:  https://www.amazon.in/dp/XXXX | Short title or offer
"""
import html
import json
import os
import re
import time
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import feedparser
import requests

TOKEN = os.environ["TG_TOKEN"]
CHAT = os.environ["TG_CHAT"]
AMAZON_TAG = os.environ.get("AMAZON_TAG", "")

FEEDS = []  # optional: RSS feeds you are allowed to reuse
DEALS_FILE = "deals.txt"
STATE_FILE = "posted.json"
MAX_POSTS_PER_RUN = 3
SHORTENERS = ("amzn.to", "amzn.in", "link.amazon", "a.co", "bit.ly", "fkrt.it", "tinyurl.com")
HEADERS = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"}


def load_state():
    try:
        with open(STATE_FILE) as f:
            return set(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def save_state(seen):
    with open(STATE_FILE, "w") as f:
        json.dump(sorted(seen)[-2000:], f)


def resolve(url):
    if urlparse(url).netloc.lower() in SHORTENERS:
        for method in (requests.head, requests.get):
            try:
                r = method(url, allow_redirects=True, timeout=15, headers=HEADERS)
                if "amazon." in urlparse(r.url).netloc.lower():
                    return r.url
            except requests.RequestException:
                pass
    return url


def add_affiliate(url):
    url = resolve(url)
    p = urlparse(url)
    if "amazon." in p.netloc.lower() and AMAZON_TAG:
        m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", p.path)
        if m:
            return f"https://{p.netloc}/dp/{m.group(1)}?tag={AMAZON_TAG}"
        keep = {k: v[0] for k, v in parse_qs(p.query).items() if k in ("th", "psc")}
        keep["tag"] = AMAZON_TAG
        return urlunparse(p._replace(query=urlencode(keep)))
    return url


def send(text):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={"chat_id": CHAT, "text": text, "parse_mode": "HTML"},
        timeout=20,
    )
    r.raise_for_status()


def manual_deals():
    try:
        lines = open(DEALS_FILE, encoding="utf-8").read().splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        url, _, title = line.partition("|")
        url = url.strip()
        if url.startswith("http"):
            yield url, url, (title.strip() or "Deal of the day")


def feed_deals():
    for feed_url in FEEDS:
        for e in feedparser.parse(feed_url).entries:
            key = e.get("id") or e.get("link")
            if key and e.get("link"):
                yield key, e.link, e.title.strip()


def main():
    seen = load_state()
    posted = 0
    for key, url, title in list(manual_deals()) + list(feed_deals()):
        if key in seen:
            continue
        link = add_affiliate(url)
        if "amazon" in urlparse(link).netloc.lower() and "tag=" not in link:
            print(f"SKIPPED (could not add affiliate tag): {url}")
            continue
        send(f"🔥 <b>{html.escape(title)}</b>\n\n🛒 {html.escape(link)}\n\n"
             "<i>Affiliate link: I may earn a commission.</i>")
        seen.add(key)
        posted += 1
        time.sleep(3)
        if posted >= MAX_POSTS_PER_RUN:
            break
    save_state(seen)
    print(f"Posted {posted} deals")


if __name__ == "__main__":
    main()
