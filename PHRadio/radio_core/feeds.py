#!/usr/bin/env python3
"""OnlineRadio.ph Live Feeds: Podcast Episode Scraper & Top Songs Chart."""

import html as html_mod
import json
import re
import urllib.request

from radio_core.constants import *  # noqa: F401,F403

def fmt_time(sec: float) -> str:
    if not sec or sec < 0:
        return "0:00"
    s = int(sec)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _clean_html(s: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def fetch_podcast_episodes_page(podcast: dict, offset: int = 0) -> tuple[list[dict], int, bool]:
    """Fetch live episodes for a podcast via onlineradio.ph JSON API."""
    pid = podcast["id"]
    url = f"{ONLINERADIO_BASE}/api/podcast/{pid}/episodes?offset={offset}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8", "ignore"))
    ep_html = data.get("html", "")
    next_off = int(data.get("next", offset + 24))
    has_more = bool(data.get("more", False))

    episodes = []
    # Split on <div class="ep"
    blocks = re.split(r'(?=<div class="ep"\b)', ep_html)
    for blk in blocks:
        if 'data-stream-url="' not in blk:
            continue
        attrs = dict(re.findall(r'data-([a-z0-9-]+)="([^"]*)"', blk))
        surl = html_mod.unescape(attrs.get("stream-url", "")).strip()
        if not surl:
            continue
        tm = re.search(r'<span class="ep-title"[^>]*>(.*?)</span>', blk, re.S)
        dm = re.search(r'<span class="ep-desc"[^>]*>(.*?)</span>', blk, re.S)
        mm = re.search(r'<span class="ep-meta"[^>]*>(.*?)</span>\s*(?:<span class="ep-desc"|</div>)', blk, re.S)
        date_str, dur_str = "", ""
        if mm:
            spans = [_clean_html(x) for x in re.findall(r'<span>(.*?)</span>', mm.group(1), re.S) if _clean_html(x)]
            if spans:
                date_str = spans[0]
            if len(spans) > 1:
                dur_str = spans[-1]
        ep_title = _clean_html(tm.group(1)) if tm else html_mod.unescape(attrs.get("title", "Episode"))
        ep_logo = html_mod.unescape(attrs.get("logo", "")).strip() or podcast.get("logo", "")
        ep_id = attrs.get("id") or f"pod{pid}-{len(episodes) + offset}"
        episodes.append({
            "id": ep_id,
            "kind": "podcast",
            "title": ep_title,
            "stream_url": surl,
            "logo": ep_logo,
            "podcast_id": pid,
            "podcast_title": podcast.get("title", ""),
            "author": podcast.get("author", ""),
            "date": date_str,
            "duration_str": dur_str,
            "desc": _clean_html(dm.group(1)) if dm else "",
            "city": podcast.get("title", ""),
            "region": podcast.get("author", ""),
            "frequency": dur_str or "PODCAST",
            "band": "Podcast",
            "genres": podcast.get("genres", [])[:3],
            "meta": f"{podcast.get('title', '')} · {date_str}" if date_str else podcast.get("title", ""),
        })
    return episodes, next_off, has_more


def fetch_top_songs_live() -> list[dict]:
    """Fetch live Top 40 Philippine radio songs from onlineradio.ph/top-songs."""
    req = urllib.request.Request(f"{ONLINERADIO_BASE}/top-songs", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        page_html = resp.read().decode("utf-8", "ignore")
    songs = []
    rows = re.findall(r'<details class="ts-row">(.*?)</details>', page_html, re.S)
    for idx, row in enumerate(rows, start=1):
        rm = re.search(r'<div class="rank[^"]*">(\d+)</div>', row)
        pm = re.search(r'data-preview="([^"]+)"', row)
        im = re.search(r'<img[^>]*src="([^"]+)"', row)
        tm = re.search(r'<span class="ttitle[^"]*">(.*?)</span>', row, re.S)
        am = re.search(r'<span class="tsub[^"]*">(.*?)</span>', row, re.S)
        cm = re.search(r'<span class="ts-plays"[^>]*>.*?(\d+)\s*</span>', row, re.S)
        title = _clean_html(tm.group(1)) if tm else ""
        artist = _clean_html(am.group(1)) if am else ""
        if not title:
            continue
        played_on = []
        for sm in re.finditer(
            r'<a class="ts-st" href="([^"]+)">.*?<span class="ts-st-name[^"]*">(.*?)</span>\s*<span class="ts-st-count">(\d+)',
            row, re.S,
        ):
            played_on.append({
                "href": html_mod.unescape(sm.group(1)).strip(),
                "name": _clean_html(sm.group(2)),
                "count": int(sm.group(3)),
            })
        logo = html_mod.unescape(im.group(1)).strip() if im else ""
        if logo.startswith("/"):
            logo = ONLINERADIO_BASE + logo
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


# ---------------------------------------------------------------------------
# Persistent mpv Radio Engine (JSON IPC over Unix Socket)
# ---------------------------------------------------------------------------
