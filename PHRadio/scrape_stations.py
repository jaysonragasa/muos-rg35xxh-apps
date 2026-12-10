#!/usr/bin/env python3
"""
Scrape all Philippine radio stations from https://onlineradio.ph/
including direct stream URLs, logos, cities, frequencies, regions, and genres.
Outputs stations.json ready for the Anbernic muOS PH Radio player.
"""

import concurrent.futures
import html as html_mod
import json
import os
import re
import sys
import time
import urllib.request
from collections import defaultdict

BASE_URL = "https://onlineradio.ph"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def fetch(url: str, retries: int = 3) -> str:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception as exc:
            last_err = exc
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


SCARD_RE = re.compile(
    r'<div\s+class="scard-art"([^>]+)>',
    re.S,
)
ATTR_RE = re.compile(r'data-([a-z0-9-]+)="([^"]*)"')
PAGE_RE = re.compile(r'href="[^"]*[?&]page=(\d+)"')
H1_RE = re.compile(r'<h1[^>]*>(.*?)</h1>', re.S)
TAG_RE = re.compile(r'<[^>]+>')


def clean_html_text(s: str) -> str:
    return re.sub(r'\s+', ' ', html_mod.unescape(TAG_RE.sub('', s))).strip()


def parse_cards(page_html: str) -> list[dict]:
    cards = []
    for m in SCARD_RE.finditer(page_html):
        attrs = dict(ATTR_RE.findall(m.group(1)))
        if not attrs.get("id") or not attrs.get("stream-url"):
            continue
        cards.append({
            "id": int(attrs["id"]),
            "stream_id": int(attrs["stream-id"]) if attrs.get("stream-id", "").isdigit() else 0,
            "title": html_mod.unescape(attrs.get("title", "")).strip(),
            "stream_url": html_mod.unescape(attrs.get("stream-url", "")).strip(),
            "logo": html_mod.unescape(attrs.get("logo", "")).strip(),
            "meta": html_mod.unescape(attrs.get("meta", "")).strip(),
            "href": html_mod.unescape(attrs.get("href", "")).strip(),
        })
    return cards


def max_page_num(page_html: str) -> int:
    pages = [int(p) for p in PAGE_RE.findall(page_html)]
    return max(pages) if pages else 1


def parse_meta(meta: str) -> tuple[str, str, str]:
    """Parse meta like 'Manila · 96.3 FM' into (city, frequency, band)."""
    parts = [p.strip() for p in re.split(r'\s*[·•|]\s*', meta) if p.strip()]
    city = ""
    freq = ""
    for p in parts:
        if re.search(r'\b(FM|AM|kHz|MHz)\b', p, re.I) or re.match(r'^\d+(\.\d+)?$', p):
            freq = p if not freq else f"{freq}, {p}"
        elif not city:
            city = p
        else:
            city = f"{city}, {p}"
    band = "Online"
    if re.search(r'\bFM\b', freq, re.I):
        band = "FM"
    elif re.search(r'\bAM\b', freq, re.I):
        band = "AM"
    return city, freq, band


def slug_to_label(slug: str) -> str:
    special = {
        "national-capital-region": "Metro Manila (NCR)",
        "calabarzon": "CALABARZON",
        "mimaropa": "MIMAROPA",
        "soccsksargen": "SOCCSKSARGEN",
        "cordillera-administrative-region": "Cordillera (CAR)",
        "bangsamoro-autonomous-region-in-muslim-mindanao": "BARMM",
        "top-40": "Top 40",
        "r-n-b": "R&B",
        "rnb": "R&B",
        "opm": "OPM",
        "edm": "EDM",
        "k-pop": "K-Pop",
        "j-pop": "J-Pop",
        "hip-hop": "Hip-Hop",
        "80s": "80s",
        "90s": "90s",
        "70s": "70s",
        "60s": "60s",
        "00s": "2000s",
    }
    if slug in special:
        return special[slug]
    return " ".join(w.capitalize() for w in slug.split("-") if w)


def scrape_paginated_ids(base_url: str) -> list[int]:
    """Fetch page 1..N of a genre or region listing and return all station IDs."""
    html1 = fetch(base_url)
    ids = [c["id"] for c in parse_cards(html1)]
    last_page = max_page_num(html1)
    if last_page > 1:
        for p in range(2, last_page + 1):
            sep = "&" if "?" in base_url else "?"
            h = fetch(f"{base_url}{sep}page={p}")
            ids.extend(c["id"] for c in parse_cards(h))
    return ids


def scrape_single_station_page(url: str) -> dict | None:
    """Fallback scraper for an individual station page if missing from /stations."""
    h = fetch(url)
    # Primary player button on station page
    m = re.search(
        r'data-act="play"[^>]*data-id="(\d+)"[^>]*data-stream-url="([^"]+)"',
        h,
        re.S,
    )
    if not m:
        # Try any tag with data-stream-url near top
        cards = parse_cards(h)
        if cards:
            return cards[0]
        return None
    # Grab all data-* from that tag
    tag_m = re.search(r'<[^>]*data-id="' + m.group(1) + r'"[^>]*>', h, re.S)
    if not tag_m:
        return None
    attrs = dict(ATTR_RE.findall(tag_m.group(0)))
    if not attrs.get("stream-url"):
        return None
    return {
        "id": int(attrs["id"]),
        "stream_id": int(attrs["stream-id"]) if attrs.get("stream-id", "").isdigit() else 0,
        "title": html_mod.unescape(attrs.get("title", "")).strip(),
        "stream_url": html_mod.unescape(attrs.get("stream-url", "")).strip(),
        "logo": html_mod.unescape(attrs.get("logo", "")).strip(),
        "meta": html_mod.unescape(attrs.get("meta", "")).strip(),
        "href": url,
    }


def main():
    t0 = time.time()
    print("[1/5] Fetching /stations catalog pages...")
    first_html = fetch(f"{BASE_URL}/stations")
    total_pages = max_page_num(first_html)
    print(f"      Found {total_pages} catalog pages.")

    page_cards: dict[int, list[dict]] = {1: parse_cards(first_html)}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = {
            ex.submit(fetch, f"{BASE_URL}/stations?page={p}"): p
            for p in range(2, total_pages + 1)
        }
        for fut in concurrent.futures.as_completed(futs):
            p = futs[fut]
            page_cards[p] = parse_cards(fut.result())

    stations_by_id: dict[int, dict] = {}
    ordered_ids: list[int] = []
    seen_hrefs: set[str] = set()
    rank = 0
    for p in range(1, total_pages + 1):
        for card in page_cards.get(p, []):
            sid = card["id"]
            if sid in stations_by_id:
                continue
            rank += 1
            city, freq, band = parse_meta(card["meta"])
            card["city"] = city
            card["frequency"] = freq
            card["band"] = band
            card["rank"] = rank
            card["region"] = ""
            card["genres"] = []
            stations_by_id[sid] = card
            ordered_ids.append(sid)
            if card["href"]:
                seen_hrefs.add(card["href"].rstrip("/"))

    print(f"      Collected {len(stations_by_id)} stations from /stations?page=1..{total_pages}.")

    print("[2/5] Cross-checking sitemap-stations-1.xml for any unlisted stations...")
    sm_stations = fetch(f"{BASE_URL}/sitemap-stations-1.xml")
    sm_urls = [u.rstrip("/") for u in re.findall(r'<loc>([^<]+)</loc>', sm_stations)]
    missing_urls = [u for u in sm_urls if u not in seen_hrefs]
    print(f"      Sitemap has {len(sm_urls)} URLs; {len(missing_urls)} not in paginated catalog.")
    if missing_urls:
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            for res in ex.map(scrape_single_station_page, missing_urls):
                if res and res["id"] not in stations_by_id:
                    rank += 1
                    city, freq, band = parse_meta(res["meta"])
                    res["city"] = city
                    res["frequency"] = freq
                    res["band"] = band
                    res["rank"] = rank
                    res["region"] = ""
                    res["genres"] = []
                    stations_by_id[res["id"]] = res
                    ordered_ids.append(res["id"])
        print(f"      Total stations after sitemap fill: {len(stations_by_id)}")

    print("[3/5] Scraping region mappings from sitemap-locations.xml...")
    sm_locs = fetch(f"{BASE_URL}/sitemap-locations.xml")
    loc_urls = re.findall(r'<loc>([^<]+)</loc>', sm_locs)
    # Top-level region URLs have only 1 path segment after domain
    region_urls = [
        u for u in loc_urls
        if len(u.replace(BASE_URL, "").strip("/").split("/")) == 1
    ]
    print(f"      Found {len(region_urls)} regions.")

    def fetch_region(u: str) -> tuple[str, list[int]]:
        slug = u.replace(BASE_URL, "").strip("/")
        label = slug_to_label(slug)
        return label, scrape_paginated_ids(u)

    region_counts = defaultdict(int)
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for label, sids in ex.map(fetch_region, region_urls):
            for sid in sids:
                if sid in stations_by_id and not stations_by_id[sid]["region"]:
                    stations_by_id[sid]["region"] = label
                    region_counts[label] += 1

    print("[4/5] Scraping genre mappings from sitemap-genres.xml...")
    sm_genres = fetch(f"{BASE_URL}/sitemap-genres.xml")
    genre_urls = re.findall(r'<loc>([^<]+)</loc>', sm_genres)
    print(f"      Found {len(genre_urls)} genres.")

    def fetch_genre(u: str) -> tuple[str, list[int]]:
        slug = u.rstrip("/").split("/")[-1]
        label = slug_to_label(slug)
        return label, scrape_paginated_ids(u)

    genre_counts = defaultdict(int)
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for label, sids in ex.map(fetch_genre, genre_urls):
            for sid in set(sids):
                if sid in stations_by_id:
                    if label not in stations_by_id[sid]["genres"]:
                        stations_by_id[sid]["genres"].append(label)
                        genre_counts[label] += 1

    # Fallback region label for any untagged station
    for sid in ordered_ids:
        st = stations_by_id[sid]
        if not st["region"]:
            st["region"] = "Other / Online"
            region_counts["Other / Online"] += 1

    print("[5/5] Writing stations.json...")
    stations_list = [stations_by_id[sid] for sid in ordered_ids]

    regions_summary = sorted(
        [{"name": k, "count": v} for k, v in region_counts.items() if v > 0],
        key=lambda x: (-x["count"], x["name"]),
    )
    genres_summary = sorted(
        [{"name": k, "count": v} for k, v in genre_counts.items() if v > 0],
        key=lambda x: (-x["count"], x["name"]),
    )

    output = {
        "source": BASE_URL,
        "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(stations_list),
        "regions": regions_summary,
        "genres": genres_summary,
        "stations": stations_list,
    }

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stations.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, separators=(",", ":"))

    elapsed = time.time() - t0
    print(f"DONE in {elapsed:.1f}s!")
    print(f"  Stations: {len(stations_list)}")
    print(f"  Regions:  {len(regions_summary)} (top 5: {regions_summary[:5]})")
    print(f"  Genres:   {len(genres_summary)} (top 5: {genres_summary[:5]})")
    print(f"  Output:   {out_path} ({os.path.getsize(out_path) / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
