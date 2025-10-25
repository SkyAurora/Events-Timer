
# RSL Events Feed (GitHub Pages)

This repo auto-builds `rsl_events.json` hourly and publishes it to GitHub Pages so your widget can use a stable URL.

## Quick start (easiest via web UI)

1. Create a new GitHub repo (e.g., **rsl-feed**).
2. Upload these files to the repo root (drag & drop):
   - `rsl_calendar_merge_scraper.py`
   - `.github/workflows/rsl-feed.yml`
   - `README.md` (this file)
3. In the repo: **Settings → Pages → Source: GitHub Actions**.
4. (Optional) **Settings → Secrets and variables → Actions**:
   - Secret `HELLHADES_URL` = paste the current HellHades fusion page URL (or leave blank).
   - Variables (optional): `RSL_FEED_DAYS` (default 7), `RSL_FEED_ASSUME_HOUR` (default 9), `RSL_FEED_TZ` (`UTC`).
5. Go to **Actions**, open **RSL Event Feed (Pages)**, click **Run workflow**.

When it finishes, your feed URL will look like:
```
https://<username>.github.io/<repo>/rsl_events.json
```
Paste that into your widget (Set Remote Feed URL). Done.
