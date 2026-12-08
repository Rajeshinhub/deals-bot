"""Telegram affiliate deals bot.
Reads deal RSS feeds, swaps in your affiliate tag, posts new deals to your channel.
Env vars: TG_TOKEN, TG_CHAT (e.g. @mydealschannel), AMAZON_TAG (e.g. yourname-21)
"""
import html
import json
import os
import time
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import feedparser
import requests

TOKEN = os.environ["TG_TOKEN"]
CHAT = os.environ["TG_CHAT"]
AMAZON_TAG = os.environ.get("AMAZON_TAG", "")

# Add RSS feeds of deal sources you are allowed to reuse.
FEEDS = [
    # "https://example.com/deals/feed",
]
MAX_POSTS_PER_RUN = 5
STATE_FILE = "posted.json"
SHORTENERS = ("amzn.to", "bit.ly", "fkrt.it", "tinyurl.com")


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
    host = urlparse(url).netloc.lower()
    if host in SHORTENERS:
        try:
            return requests.head(url, allow_redirects=True, timeout=10).url
        except requests.RequestException:
            return url
    return url


def add_affiliate(url):
    url = resolve(url)
    p = urlparse(url)
    if "amazon." in p.netloc.lower() and AMAZON_TAG:
        keep = {k: v[0] for k, v in parse_qs(p.query).items() if k in ("th", "psc")}
        keep["tag"] = AMAZON_TAG
        return urlunparse(p._replace(query=urlencode(keep)))
    return url


def send(text):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={"chat_id": CHAT, "text": text, "parse_mode": "HTML",
              "disable_web_page_preview": False},
        timeout=20,
    )
    r.raise_for_status()


def main():
    seen = load_state()
    posted = 0
    for feed_url in FEEDS:
        for e in feedparser.parse(feed_url).entries:
            key = e.get("id") or e.get("link")
            if not key or key in seen:
                continue
            link = add_affiliate(e.link)
            title = html.escape(e.title.strip())
            send(f"🔥 <b>{title}</b>\n\n🛒 {html.escape(link)}\n\n<i>Affiliate link: I may earn a commission.</i>")
            seen.add(key)
            posted += 1
            time.sleep(3)
            if posted >= MAX_POSTS_PER_RUN:
                break
        if posted >= MAX_POSTS_PER_RUN:
            break
    save_state(seen)
    print(f"Posted {posted} deals")


if __name__ == "__main__":
    main()
