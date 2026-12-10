#!/usr/bin/env python3
"""
Scrape Philippine Podcasts (https://onlineradio.ph/podcasts) and
Top Songs (https://onlineradio.ph/top-songs) into podcasts.json and top_songs.json
for the Anbernic muOS PH Radio player.
"""

import concurrent.futures
import html as html_mod
import json
import os
import re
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
            time.sleep(0.4 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


POD_CARD_RE = re.compile(
    r'<a\s+class="scard"\s+href="([^"]+/podcast/(\d+)-[^"]+\.html)"[^>]*>(.*?)</a>',
    re.S,
)
IMG_RE = re.compile(r'<img[^>]*src="([^"]+)"', re.S)
NAME_RE = re.compile(r'<span\s+class="scard-name[^"]*"[^>]*>(.*?)</span>', re.S)
META_RE = re.compile(r'<span\s+class="scard-meta[^"]*"[^>]*>(.*?)</span>', re.S)
PAGE_RE = re.compile(r'href="[^"]*[?&]page=(\d+)"')
TAG_RE = re.compile(r'<[^>]+>')


def clean_text(s: str) -> str:
    return re.sub(r'\s+', ' ', html_mod.unescape(TAG_RE.sub('', s))).strip()


def max_page_num(page_html: str) -> int:
    pages = [int(p) for p in PAGE_RE.findall(page_html)]
    return max(pages) if pages else 1


def parse_podcast_cards(page_html: str) -> list[dict]:
    items = []
    for m in POD_CARD_RE.finditer(page_html):
        href, pid_s, body = m.group(1), m.group(2), m.group(3)
        im = IMG_RE.search(body)
        nm = NAME_RE.search(body)
        mm = META_RE.search(body)
        title = clean_text(nm.group(1)) if nm else ""
        if not title:
            continue
        items.append({
            "id": int(pid_s),
            "title": title,
            "author": clean_text(mm.group(1)) if mm else "",
            "logo": html_mod.unescape(im.group(1)).strip() if im else "",
            "href": html_mod.unescape(href).strip(),
            "genres": [],
        })
    return items


def scrape_podcasts() -> dict:
    print("[Podcasts] Fetching /podcasts catalog...")
    html1 = fetch(f"{BASE_URL}/podcasts")
    total_pages = max_page_num(html1)
    print(f"           Found {total_pages} pages.")

    page_items = {1: parse_podcast_cards(html1)}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {
            ex.submit(fetch, f"{BASE_URL}/podcasts?page={p}"): p
            for p in range(2, total_pages + 1)
        }
        for fut in concurrent.futures.as_completed(futs):
            page_items[futs[fut]] = parse_podcast_cards(fut.result())

    by_id: dict[int, dict] = {}
    ordered: list[int] = []
    rank = 0
    for p in range(1, total_pages + 1):
        for card in page_items.get(p, []):
            pid = card["id"]
            if pid in by_id:
                continue
            rank += 1
            card["rank"] = rank
            by_id[pid] = card
            ordered.append(pid)

    # Extract genre links on /podcasts
    genre_links = sorted(set(re.findall(
        r'href="(https://onlineradio\.ph/podcasts/genre/[^"]+)"', html1
    )))
    print(f"           Collected {len(by_id)} podcasts; tagging {len(genre_links)} podcast genres...")

    def _fetch_genre(u: str) -> tuple[str, list[int]]:
        slug = u.rstrip("/").split("/")[-1]
        label = " ".join(w.capitalize() for w in slug.split("-") if w)
        label = label.replace("And", "&").replace("Tv", "TV")
        h = fetch(u)
        pids = [c["id"] for c in parse_podcast_cards(h)]
        lp = max_page_num(h)
        for p in range(2, lp + 1):
            hp = fetch(f"{u}?page={p}")
            pids.extend(c["id"] for c in parse_podcast_cards(hp))
        return label, pids

    genre_counts = defaultdict(int)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for label, pids in ex.map(_fetch_genre, genre_links):
            for pid in set(pids):
                if pid in by_id and label not in by_id[pid]["genres"]:
                    by_id[pid]["genres"].append(label)
                    genre_counts[label] += 1

    podcasts = [by_id[pid] for pid in ordered]
    genres_summary = sorted(
        [{"name": k, "count": v} for k, v in genre_counts.items() if v > 0],
        key=lambda x: (-x["count"], x["name"]),
    )
    return {
        "source": f"{BASE_URL}/podcasts",
        "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(podcasts),
        "genres": genres_summary,
        "podcasts": podcasts,
    }


def parse_top_songs_html(page_html: str) -> list[dict]:
    songs = []
    rows = re.findall(r'<details class="ts-row">(.*?)</details>', page_html, re.S)
    for idx, row in enumerate(rows, start=1):
        rm = re.search(r'<div class="rank[^"]*">(\d+)</div>', row)
        pm = re.search(r'data-preview="([^"]+)"', row)
        im = re.search(r'<img[^>]*src="([^"]+)"', row)
        tm = re.search(r'<span class="ttitle[^"]*">(.*?)</span>', row, re.S)
        am = re.search(r'<span class="tsub[^"]*">(.*?)</span>', row, re.S)
        cm = re.search(r'<span class="ts-plays"[^>]*>.*?(\d+)\s*</span>', row, re.S)

        title = clean_text(tm.group(1)) if tm else ""
        artist = clean_text(am.group(1)) if am else ""
        if not title:
            continue

        played_on = []
        for sm in re.finditer(
            r'<a class="ts-st" href="([^"]+)">.*?<span class="ts-st-name[^"]*">(.*?)</span>\s*<span class="ts-st-count">(\d+)',
            row, re.S,
        ):
            played_on.append({
                "href": html_mod.unescape(sm.group(1)).strip(),
                "name": clean_text(sm.group(2)),
                "count": int(sm.group(3)),
            })

        logo = html_mod.unescape(im.group(1)).strip() if im else ""
        if logo.startswith("/"):
            logo = BASE_URL + logo

        songs.append({
            "id": f"song_{idx}",
            "rank": int(rm.group(1)) if rm else idx,
            "title": title,
            "artist": artist,
            "plays": int(cm.group(1)) if cm else 0,
            "preview_url": html_mod.unescape(pm.group(1)).strip() if pm else "",
            "logo": logo,
            "stations": played_on,
        })
    return songs


def scrape_top_songs() -> dict:
    print("[Top Songs] Fetching /top-songs...")
    h = fetch(f"{BASE_URL}/top-songs")
    songs = parse_top_songs_html(h)
    print(f"            Collected {len(songs)} top songs ({sum(1 for s in songs if s['preview_url'])} with previews).")
    return {
        "source": f"{BASE_URL}/top-songs",
        "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(songs),
        "songs": songs,
    }


def main():
    t0 = time.time()
    out_dir = os.path.dirname(os.path.abspath(__file__))

    pod_data = scrape_podcasts()
    pod_path = os.path.join(out_dir, "podcasts.json")
    with open(pod_path, "w", encoding="utf-8") as f:
        json.dump(pod_data, f, ensure_ascii=False, separators=(",", ":"))

    song_data = scrape_top_songs()
    song_path = os.path.join(out_dir, "top_songs.json")
    with open(song_path, "w", encoding="utf-8") as f:
        json.dump(song_data, f, ensure_ascii=False, separators=(",", ":"))

    print(f"DONE in {time.time() - t0:.1f}s!")
    print(f"  podcasts.json:  {pod_data['total']} podcasts, {len(pod_data['genres'])} genres ({os.path.getsize(pod_path)/1024:.1f} KB)")
    print(f"  top_songs.json: {song_data['total']} songs ({os.path.getsize(song_path)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
