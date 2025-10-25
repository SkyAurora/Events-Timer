
# rsl_calendar_merge_scraper.py
# Merges Fastidious calendar (https://fastidious.gg/raid/calendar) with an optional
# HellHades Fusion Guide page, outputs a de-duped JSON for the widget.
#
# Usage:
#   python rsl_calendar_merge_scraper.py --out C:\path\rsl_events.json --days 7 --assume-hour 9 --tz UTC \
#       --hellhades-url "https://hellhades.com/some-fusion-guide/"
#
# De-dupe rule: same (name + start-date) keep highest confidence; prefer HellHades for fusion-tagged items.
#
# Notes:
# - Both sources often list dates without times; we assign --assume-hour then convert to UTC for output.
# - Site structures can change; adjust selectors/regexes if parsing fails.
import json, sys, argparse, datetime as dt, re
from typing import List, Dict, Tuple

try:
    import requests
    from bs4 import BeautifulSoup
    from dateutil import tz
except Exception as e:
    print("Missing deps. Install:\n  pip install requests beautifulsoup4 python-dateutil", file=sys.stderr)
    raise

UTC = tz.gettz("UTC")
FASTIDIOUS_URL = "https://fastidious.gg/raid/calendar"

def to_utc_iso(year:int, month:int, day:int, hour:int, tzmode:str) -> str:
    naive = dt.datetime(year, month, day, hour, 0, 0)
    if tzmode.upper()=="UTC":
        aware = naive.replace(tzinfo=UTC)
    else:
        aware = naive.astimezone().astimezone(UTC)
    return aware.isoformat().replace("+00:00","Z")

def daterange_overlap(a_start:dt.date, a_end:dt.date, b_start:dt.date, b_end:dt.date) -> bool:
    return not (a_end < b_start or b_end < a_start)

def parse_dates_range(text:str, year:int) -> Tuple[dt.date, dt.date]:
    text = text.strip()
    # dd/mm - dd/mm
    m = re.search(r"(\d{1,2})[\/\.\-](\d{1,2}).*?(\d{1,2})[\/\.\-](\d{1,2})", text)
    if m:
        d1, m1, d2, m2 = map(int, m.groups())
        return dt.date(year, m1, d1), dt.date(year, m2, d2)
    # 23 Oct - 25 Oct
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3,})\b.*?(\d{1,2})\s+([A-Za-z]{3,})", text)
    if m:
        d1, mon1, d2, mon2 = m.groups()
        mon_map = {m:i for i,m in enumerate(["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"], start=1)}
        m1 = mon_map[mon1[:3].title()]; m2 = mon_map[mon2[:3].title()]
        return dt.date(year, m1, int(d1)), dt.date(year, m2, int(d2))
    # Single date "24/10" -> same start/end
    m = re.search(r"(\d{1,2})[\/\.\-](\d{1,2})", text)
    if m:
        d, m1 = map(int, m.groups())
        day = dt.date(year, m1, d)
        return day, day
    raise ValueError(f"Unrecognized date range: {text}")

def parse_fastidious_calendar(html:str, window_start:dt.date, window_end:dt.date) -> List[Dict]:
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for card in soup.find_all(["div","li","article","section","tr"]):
        text = " ".join(card.get_text(" ", strip=True).split())
        low = text.lower()
        if any(k in low for k in ["event","tournament","summon","rush","chase","golem","spider","fire","dragon","arena","path","gear","enhancement","training"]):
            m = re.search(r"(\d{1,2}[\./-]\d{1,2}.*?[\-–to]\s*\d{1,2}[\./-]\d{1,2})|(\d{1,2}[\./-]\d{1,2})|(\d{1,2}\s+[A-Za-z]{3,}\s*[\-–to]\s*\d{1,2}\s+[A-Za-z]{3,})", text)
            if not m: continue
            date_str = m.group(0)
            name = text.split(date_str)[0].strip()
            name = re.sub(r"\s{2,}", " ", name)[-120:]
            try:
                s, e = parse_dates_range(date_str, window_start.year)
            except Exception:
                continue
            if daterange_overlap(s, e, window_start, window_end):
                items.append({"name": name, "start_date": s.isoformat(), "end_date": e.isoformat(), "tag": None, "confidence": 0.75, "source": "fastidious"})
    seen = {}
    for it in items:
        key = (it["name"], it["start_date"])
        if key not in seen: seen[key] = it
    return list(seen.values())

def parse_hellhades_fusion(html:str, window_start:dt.date, window_end:dt.date) -> List[Dict]:
    soup = BeautifulSoup(html, "html.parser")
    items = []
    texts = soup.find_all(["p","li","div","span","td"])
    for el in texts:
        text = " ".join(el.get_text(" ", strip=True).split())
        if not any(k in text.lower() for k in ["event","tournament","summon","rush","chase","enhancement","training","dungeon","dragon","spider","golem","arena","cvc"]):
            continue
        # Look for line like "Summon Rush – Oct 24 - Oct 26"
        m = re.search(r"(?P<name>[\w \-\’'&/]+?)\s*[\-–:]\s*(?P<range>(\d{1,2}\s+[A-Za-z]{3,}|\w{3,}\s+\d{1,2})\s*(?:[\-–to]\s*(\d{1,2}\s+[A-Za-z]{3,}|\w{3,}\s+\d{1,2}))?)", text)
        if not m: 
            # alternate: "Summon Rush Oct 24–26" etc
            m2 = re.search(r"(?P<name>[\w \-\’'&/]+?)\s+(?P<range>\d{1,2}\s+[A-Za-z]{3,}\s*[\-–to]\s*\d{1,2}\s+[A-Za-z]{3,})", text)
            if not m2: 
                continue
            m = m2
        name = m.group("name").strip()
        rng = m.group("range")
        # Normalize month words to Month Day
        # Try several patterns
        ok = False
        for pat in [
            r"(\d{1,2})\s+([A-Za-z]{3,}).*?(\d{1,2})\s+([A-Za-z]{3,})",
            r"([A-Za-z]{3,})\s+(\d{1,2}).*?([A-Za-z]{3,})\s+(\d{1,2})",
            r"(\d{1,2})\s+([A-Za-z]{3,})",
            r"([A-Za-z]{3,})\s+(\d{1,2})",
        ]:
            m3 = re.search(pat, rng)
            if not m3: 
                continue
            parts = m3.groups()
            ok = True
            break
        if not ok:
            continue
        mon_map = {m:i for i,m in enumerate(["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"], start=1)}
        try:
            if len(parts)==4:
                # Two endpoints
                a1, a2, b1, b2 = parts
                # decide if a1 is day or month by alpha
                if a1.isdigit():
                    d1, m1 = int(a1), mon_map[a2[:3].title()]
                    d2, m2 = int(b1), mon_map[b2[:3].title()]
                else:
                    m1, d1 = mon_map[a1[:3].title()], int(a2)
                    m2, d2 = mon_map[b1[:3].title()], int(b2)
                s = dt.date(window_start.year, m1, d1)
                e = dt.date(window_start.year, m2, d2)
            else:
                # Single endpoint, same start/end
                a1, a2 = parts
                if a1.isdigit():
                    d1, m1 = int(a1), mon_map[a2[:3].title()]
                else:
                    m1, d1 = mon_map[a1[:3].title()], int(a2)
                s = dt.date(window_start.year, m1, d1)
                e = s
        except Exception:
            continue
        if daterange_overlap(s, e, window_start, window_end):
            items.append({"name": name, "start_date": s.isoformat(), "end_date": e.isoformat(), "tag": "Fusion", "confidence": 0.8, "source": "hellhades"})
    # dedupe
    seen = {}
    for it in items:
        key = (it["name"], it["start_date"])
        if key not in seen: seen[key] = it
    return list(seen.values())

def merge_and_emit(items: List[Dict], assume_hour:int, tzmode:str, out_path:str):
    # Convert to final feed structure and de-dupe by (name,start ISO day)
    def daykey(datestr): return datestr
    pick = {}
    for it in items:
        s = dt.date.fromisoformat(it["start_date"])
        e = dt.date.fromisoformat(it["end_date"])
        start_iso = to_utc_iso(s.year, s.month, s.day, assume_hour, tzmode)
        end_iso   = to_utc_iso(e.year, e.month, e.day, assume_hour, tzmode)
        key = (it["name"], daykey(it["start_date"]))
        payload = {
            "name": it["name"],
            "start": start_iso,
            "end": end_iso,
            "tag": it.get("tag"),
            "source": it.get("source"),
            "confidence": it.get("confidence", 0.7),
        }
        if key not in pick:
            pick[key] = payload
        else:
            # prefer higher confidence; prefer hellhades if both
            if (payload["source"]=="hellhades" and pick[key]["source"]!="hellhades") or (payload["confidence"] > pick[key]["confidence"]):
                pick[key] = payload
    out = sorted(pick.values(), key=lambda x: x["start"])
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"Wrote {out_path} with {len(out)} event(s).")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="rsl_events.json")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--assume-hour", type=int, default=9)
    ap.add_argument("--tz", choices=["UTC","LOCAL"], default="UTC")
    ap.add_argument("--hellhades-url", default="", help="Optional HellHades fusion guide URL")
    args = ap.parse_args()

    today = dt.date.today()
    window_start = today
    window_end = today + dt.timedelta(days=args.days)

    items: List[Dict] = []

    # Fastidious
    fr = requests.get(FASTIDIOUS_URL, timeout=20)
    fr.raise_for_status()
    items += parse_fastidious_calendar(fr.text, window_start, window_end)

    # HellHades (optional)
    if args.hellhades_url:
        try:
            hr = requests.get(args.hellhades_url, timeout=20)
            hr.raise_for_status()
            items += parse_hellhades_fusion(hr.text, window_start, window_end)
        except Exception as e:
            print(f"[hellhades] {e}", file=sys.stderr)

    merge_and_emit(items, args.assume_hour, args.tz, args.out)

if __name__ == "__main__":
    main()
