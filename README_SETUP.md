# RS Daily Loots — Mix of Trending + Budget Deals

## Current mode: Pre-Creators-API
This project does not scrape Amazon. It selects and schedules products that you
have checked and entered in `deals.csv`. It preserves the exact Amazon Special
Link you paste. It cannot verify that a URL is a valid affiliate Special Link,
so generate it in Amazon Associates Central and test it before adding it.

Amazon Creators API access is not available to this account yet. When access is
granted, an API importer can be added to populate the same CSV format.

## Setup
1. Replace `deals_bot.py` with this version.
2. Add `.github/workflows/scheduled-deals.yml`.
3. Add/update `requirements.txt` (`requests>=2.31,<3`).
4. Add GitHub Actions secrets:
   - `TG_TOKEN` = Telegram bot token
   - `TG_CHAT` = `@rs_dailydeals_india`
5. Ensure the bot is a channel admin with permission to post.
6. Commit `deals.csv` and `posted.json`.
7. Run **Actions → RS Daily Loots Scheduled Publisher → Run workflow** to test.

## deals.csv columns
`id,special_link,title,category,kind,price_inr,verified_at,note`

- `kind`: `trending` or `budget`
- `price_inr`: only ₹500–₹999 is accepted by the included workflow
- `verified_at`: ISO 8601 timestamp with timezone, e.g. `2026-12-08T20:00:00+05:30`
- `special_link`: exact Amazon Special Link created by Associates Central
- `note`: optional factual short description

Only use products you have actually checked. Price and availability can change.
The bot rejects entries whose price/link check is older than 48 hours.

## Product discovery before API access
Use Associates Central / Amazon's permitted product-linking tools to find a product,
check its current price and availability, then generate its Special Link. Paste that
link and product details into `deals.csv`. Do not scrape Amazon pages or invent links.
The "trending" label is a human editorial tag, not live sales-rank data.

## Selection logic
The script alternates its preference between `trending` and `budget` candidates,
while accepting only prices from ₹500 to ₹999. It posts one new item per workflow run.
Four runs are scheduled daily at 08:30, 12:30, 16:30 and 20:30 IST.

GitHub Actions schedule triggers can be delayed. `workflow_dispatch` enables manual tests.
