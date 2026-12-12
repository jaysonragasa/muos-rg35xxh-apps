#!/usr/bin/env python3
"""Station/Podcast/Top-Songs Catalog, Sorting/Grouping, Playback & Cover-Flow State."""

import collections
import json
import os
import random
import re
import threading
import time

from radio_core.constants import *  # noqa: F401,F403
from radio_core.feeds import fetch_podcast_episodes_page, fetch_top_songs_live
from radio_core.sdl_gfx import get_saved_brightness, set_screen_backlight


class CatalogControllerMixin:
    """Catalog loading, sorting/grouping, playback controls & Cover-Flow navigation."""

    def _normalize_song(self, s: dict) -> dict:
        s = dict(s)
        s["kind"] = "song"
        s["stream_url"] = s.get("preview_url", "")
        s["band"] = "Top 40"
        s["frequency"] = f"#{s.get('rank', 0)} · {s.get('plays', 0)}x"
        s["city"] = s.get("artist", "")
        s["region"] = "PH Radio Top 40"
        s["genres"] = [f"{len(s.get('stations', []))} stations"] if s.get("stations") else []
        s["meta"] = f"{s.get('artist', '')} · {s.get('plays', 0)} plays"
        s["_search"] = f"{s.get('title', '')} {s.get('artist', '')}".lower()
        return s

    def _normalize_podcast(self, p: dict) -> dict:
        p = dict(p)
        p["kind"] = "podcast_show"
        p["band"] = "Podcast"
        p["frequency"] = "PODCAST"
        p["city"] = p.get("author", "")
        p["region"] = "PH Podcasts"
        p["meta"] = p.get("author", "")
        p["_search"] = " ".join([
            p.get("title", ""),
            p.get("author", ""),
            " ".join(p.get("genres", [])),
        ]).lower()
        return p

    def _load_catalog(self):
        if os.path.exists(STATIONS_PATH):
            with open(STATIONS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.stations = data.get("stations", [])
            self.regions = data.get("regions", [])
            self.genres = data.get("genres", [])
            for st in self.stations:
                st["kind"] = "radio"
                self.stations_by_id[st["id"]] = st
                if st.get("href"):
                    self.stations_by_href[st["href"].rstrip("/")] = st
                st["_search"] = " ".join([
                    st.get("title", ""),
                    st.get("city", ""),
                    st.get("frequency", ""),
                    st.get("region", ""),
                    " ".join(st.get("genres", [])),
                ]).lower()

        if os.path.exists(PODCASTS_PATH):
            try:
                with open(PODCASTS_PATH, "r", encoding="utf-8") as f:
                    pdata = json.load(f)
                self.podcast_genres = pdata.get("genres", [])
                self.podcasts = [self._normalize_podcast(p) for p in pdata.get("podcasts", [])]
                for p in self.podcasts:
                    self.podcasts_by_id[p["id"]] = p
            except Exception:
                pass

        if os.path.exists(TOP_SONGS_PATH):
            try:
                with open(TOP_SONGS_PATH, "r", encoding="utf-8") as f:
                    sdata = json.load(f)
                self.top_songs = [self._normalize_song(s) for s in sdata.get("songs", [])]
            except Exception:
                pass

    def _fetch_episodes_async(self, podcast: dict, offset: int = 0, auto_play_first: bool = False):
        pid = podcast["id"]
        with self.pod_episodes_lock:
            entry = self.pod_episodes_cache.setdefault(
                pid, {"episodes": [], "next": 0, "more": False, "loading": False, "error": ""}
            )
            if entry["loading"]:
                return
            entry["loading"] = True
            entry["error"] = ""

        def _worker():
            try:
                eps, nxt, more = fetch_podcast_episodes_page(podcast, offset=offset)
                with self.pod_episodes_lock:
                    ent = self.pod_episodes_cache[pid]
                    if offset == 0:
                        ent["episodes"] = eps
                    else:
                        existing = {e["id"] for e in ent["episodes"]}
                        ent["episodes"].extend([e for e in eps if e["id"] not in existing])
                    ent["next"] = nxt
                    ent["more"] = more
                    ent["loading"] = False
                    ent["error"] = ""
                if auto_play_first and eps:
                    self._pending_play = eps[0]
            except Exception as exc:
                with self.pod_episodes_lock:
                    ent = self.pod_episodes_cache[pid]
                    ent["loading"] = False
                    ent["error"] = f"Failed to load episodes: {exc}"
            self._pending_rebuild = True

        threading.Thread(target=_worker, daemon=True).start()

    def refresh_top_songs_async(self, notify: bool = False):
        if self.top_songs_loading:
            return
        self.top_songs_loading = True
        self.top_songs_refreshed = True

        def _worker():
            try:
                raw = fetch_top_songs_live()
                if raw:
                    norm = [self._normalize_song(s) for s in raw]
                    self.top_songs = norm
                    try:
                        tmp = TOP_SONGS_PATH + ".tmp"
                        with open(tmp, "w", encoding="utf-8") as f:
                            json.dump({
                                "source": f"{ONLINERADIO_BASE}/top-songs",
                                "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                                "total": len(raw),
                                "songs": raw,
                            }, f, ensure_ascii=False, separators=(",", ":"))
                        os.replace(tmp, TOP_SONGS_PATH)
                    except Exception:
                        pass
                    self._pending_rebuild = True
                    if notify:
                        self.show_toast(f"Top 40 updated ({len(norm)} songs)", 1.8)
            except Exception:
                if notify:
                    self.show_toast("Could not refresh Top 40", 1.8)
            finally:
                self.top_songs_loading = False

        threading.Thread(target=_worker, daemon=True).start()

    def _on_track_ended(self, finished: dict):
        if not finished:
            return
        kind = finished.get("kind")
        if kind == "song" and self.top_songs:
            # Auto-advance to next Top 40 song preview
            for i, s in enumerate(self.top_songs):
                if s["id"] == finished["id"]:
                    nxt = self.top_songs[(i + 1) % len(self.top_songs)]
                    if nxt.get("stream_url"):
                        self._pending_play = nxt
                    return
        elif kind == "podcast":
            self.show_toast("Episode finished", 2.0)


    def _is_all_tab_active(self) -> bool:
        return (
            TABS[self.tab_idx] == "ALL"
            and not self.sub_filter
            and not self.search_query
        )

    def _freq_sort_key(self, st: dict):
        band = st.get("band", "Online")
        b_ord = 0 if band == "FM" else (1 if band == "AM" else 2)
        m = re.search(r"(\d+(?:\.\d+)?)", st.get("frequency", ""))
        fval = float(m.group(1)) if m else 99999.0
        return (b_ord, fval, st.get("title", "").strip().lower())

    def _sort_stations(self, items: list[dict]) -> list[dict]:
        mode = SORT_MODES[self.sort_idx][0]
        if mode == "name_asc":
            return sorted(items, key=lambda s: s.get("title", "").strip().lower())
        if mode == "name_desc":
            return sorted(items, key=lambda s: s.get("title", "").strip().lower(), reverse=True)
        if mode == "freq":
            return sorted(items, key=self._freq_sort_key)
        if mode == "city":
            return sorted(
                items,
                key=lambda s: ((s.get("city") or "zzz").strip().lower(), s.get("title", "").strip().lower()),
            )
        return sorted(items, key=lambda s: s.get("rank", 99999))

    def _group_key_for(self, st: dict, gmode: str) -> str:
        if gmode == "region":
            return st.get("region") or "Other / Online"
        if gmode == "genre":
            gs = st.get("genres") or []
            return gs[0] if gs else "Other"
        if gmode == "band":
            b = st.get("band", "Online")
            return {"FM": "FM Radio", "AM": "AM Radio", "Online": "Online Streams"}.get(b, "Online Streams")
        if gmode == "city":
            return st.get("city") or "Online / Nationwide"
        if gmode == "letter":
            t = st.get("title", "").strip().upper()
            if not t:
                return "#"
            ch = t[0]
            if ch.isdigit():
                return "0-9"
            if "A" <= ch <= "Z":
                return ch
            return "#"
        return ""

    def _build_all_list(self) -> list[dict]:
        gmode = GROUP_MODES[self.group_idx][0]
        smode = SORT_MODES[self.sort_idx][0]
        if gmode == "none":
            return self._sort_stations(list(self.stations))

        buckets = collections.defaultdict(list)
        for st in self.stations:
            buckets[self._group_key_for(st, gmode)].append(st)

        if gmode == "band":
            order = ["FM Radio", "AM Radio", "Online Streams"]
            group_keys = [k for k in order if k in buckets] + [k for k in buckets if k not in order]
        elif gmode == "letter":
            def _lkey(k):
                if k == "0-9":
                    return (0, k)
                if k == "#":
                    return (2, k)
                return (1, k)
            group_keys = sorted(buckets.keys(), key=_lkey, reverse=(smode == "name_desc"))
        else:
            if smode in ("name_asc", "city"):
                group_keys = sorted(buckets.keys(), key=lambda k: k.lower())
            elif smode == "name_desc":
                group_keys = sorted(buckets.keys(), key=lambda k: k.lower(), reverse=True)
            else:
                group_keys = sorted(buckets.keys(), key=lambda k: (-len(buckets[k]), k.lower()))

        out = []
        for gkey in group_keys:
            grp_items = self._sort_stations(buckets[gkey])
            collapsed = gkey in self.collapsed_groups
            out.append({
                "_is_header": True,
                "group_key": gkey,
                "name": gkey,
                "count": len(grp_items),
                "collapsed": collapsed,
            })
            if not collapsed:
                out.extend(grp_items)
        return out

    def cycle_sort(self, delta: int = 1):
        self.sort_idx = (self.sort_idx + delta) % len(SORT_MODES)
        self._save_state()
        self._rebuild_list(keep_selection=True)
        self.show_toast(f"Sort: {SORT_MODES[self.sort_idx][1]}", 1.6)

    def cycle_group(self, delta: int = 1):
        self.group_idx = (self.group_idx + delta) % len(GROUP_MODES)
        self.collapsed_groups.clear()
        self._save_state()
        self._rebuild_list(keep_selection=False)
        self.show_toast(f"Group By: {GROUP_MODES[self.group_idx][1]}", 1.6)

    def toggle_collapse_all_groups(self):
        if GROUP_MODES[self.group_idx][0] == "none":
            return
        all_keys = {
            item["group_key"] for item in self.list_items if item.get("_is_header")
        }
        if len(self.collapsed_groups) < len(all_keys):
            self.collapsed_groups = set(all_keys)
            self.show_toast("Collapsed All Groups", 1.5)
        else:
            self.collapsed_groups.clear()
            self.show_toast("Expanded All Groups", 1.5)
        self._rebuild_list(keep_selection=True)

    def jump_group(self, delta: int):
        headers = [i for i, item in enumerate(self.list_items) if item.get("_is_header")]
        if not headers:
            return
        if delta > 0:
            nxt = [i for i in headers if i > self.sel_idx]
            self.sel_idx = nxt[0] if nxt else headers[0]
        else:
            prv = [i for i in headers if i < self.sel_idx]
            self.sel_idx = prv[-1] if prv else headers[-1]
        self._ensure_visible()

    def _rebuild_list(self, keep_selection: bool = False):
        prev_id = None
        prev_header = None
        if keep_selection and self.list_mode == "stations" and 0 <= self.sel_idx < len(self.list_items):
            cur_item = self.list_items[self.sel_idx]
            if cur_item.get("_is_header"):
                prev_header = cur_item.get("group_key")
            else:
                prev_id = cur_item.get("id")

        tab = TABS[self.tab_idx]

        # Active search overrides tabs (searches stations + podcasts + top songs when in those tabs)
        if self.search_query:
            q_parts = self.search_query.lower().split()
            self.list_mode = "stations"
            if tab == "PODCAST":
                self.list_items = sorted(
                    [p for p in self.podcasts if all(part in p["_search"] for part in q_parts)],
                    key=lambda p: p.get("title", "").strip().lower(),
                )
            elif tab == "TOP 40":
                self.list_items = [
                    s for s in self.top_songs
                    if all(part in s["_search"] for part in q_parts)
                ]
            else:
                self.list_items = self._sort_stations([
                    s for s in self.stations
                    if all(part in s["_search"] for part in q_parts)
                ])
        elif self.sub_filter:
            ftype, fval = self.sub_filter
            self.list_mode = "stations"
            if ftype == "region":
                self.list_items = self._sort_stations([s for s in self.stations if s.get("region") == fval])
            elif ftype == "genre":
                self.list_items = self._sort_stations([s for s in self.stations if fval in s.get("genres", [])])
            elif ftype == "band":
                self.list_items = self._sort_stations([s for s in self.stations if s.get("band") == fval])
            elif ftype == "podcast":
                pid = fval["id"]
                with self.pod_episodes_lock:
                    ent = self.pod_episodes_cache.get(pid)
                    eps = list(ent["episodes"]) if ent else []
                    has_more = bool(ent and ent["more"])
                    loading = bool(ent and ent["loading"])
                items = list(eps)
                if has_more:
                    items.append({
                        "_is_load_more": True,
                        "podcast": fval,
                        "id": f"more_{pid}",
                        "title": "Loading more episodes..." if loading else "Load More Episodes...",
                    })
                self.list_items = items
            elif ftype == "song_stations":
                matched = []
                for st_ref in fval.get("stations", []):
                    st_obj = self.stations_by_href.get(st_ref["href"].rstrip("/"))
                    if st_obj:
                        c = dict(st_obj)
                        c["_spin_count"] = st_ref.get("count", 0)
                        matched.append(c)
                self.list_items = matched
        else:
            if tab == "ALL":
                self.list_mode = "stations"
                self.list_items = self._build_all_list()
            elif tab == "PODCAST":
                self.list_mode = "stations"
                self.list_items = sorted(self.podcasts, key=lambda p: p.get("title", "").strip().lower())
            elif tab == "TOP 40":
                self.list_mode = "stations"
                self.list_items = list(self.top_songs)
                if not self.top_songs_refreshed:
                    self.refresh_top_songs_async(notify=False)
            elif tab == "FAV":
                self.list_mode = "stations"
                self.list_items = self._sort_stations([
                    self.stations_by_id[sid] for sid in self.favorites
                    if sid in self.stations_by_id
                ])
            elif tab == "RECENT":
                self.list_mode = "stations"
                self.list_items = [
                    self.stations_by_id[sid] for sid in self.recents
                    if sid in self.stations_by_id
                ]
            elif tab == "REGION":
                self.list_mode = "categories"
                self.list_items = sorted(
                    [{"type": "region", "name": r["name"], "count": r["count"]} for r in self.regions],
                    key=lambda x: x["name"].lower(),
                )
            elif tab == "GENRE":
                self.list_mode = "categories"
                self.list_items = sorted(
                    [{"type": "genre", "name": g["name"], "count": g["count"]} for g in self.genres],
                    key=lambda x: x["name"].lower(),
                )
            elif tab == "BAND":
                self.list_mode = "categories"
                self.list_items = [
                    {
                        "type": "band",
                        "name": label,
                        "code": code,
                        "count": sum(1 for s in self.stations if s.get("band") == code),
                    }
                    for label, code in BANDS
                ]

        if (prev_id or prev_header) and self.list_mode == "stations":
            found = False
            for i, item in enumerate(self.list_items):
                if prev_header and item.get("_is_header") and item.get("group_key") == prev_header:
                    self.sel_idx = i
                    found = True
                    break
                if prev_id and not item.get("_is_header") and item.get("id") == prev_id:
                    self.sel_idx = i
                    found = True
                    break
            if not found:
                self.sel_idx = min(self.sel_idx, max(0, len(self.list_items) - 1))
        else:
            self.sel_idx = min(self.sel_idx, max(0, len(self.list_items) - 1))
            if not keep_selection:
                self.sel_idx = 0
                self.scroll_idx = 0
        self._ensure_visible()

    def _list_geometry(self) -> tuple[int, int]:
        if self._is_all_tab_active():
            return 102, 276
        return 76, 300

    def _item_height(self, item: dict) -> int:
        if self.list_mode == "categories":
            return 42
        if item.get("_is_header"):
            return 30
        return 55 if self._is_all_tab_active() else 60

    def _ensure_visible(self):
        n = len(self.list_items)
        if n == 0:
            self.sel_idx = 0
            self.scroll_idx = 0
            return
        self.sel_idx = max(0, min(self.sel_idx, n - 1))
        self.scroll_idx = max(0, min(self.scroll_idx, n - 1))
        _, list_h = self._list_geometry()

        if self.sel_idx < self.scroll_idx:
            self.scroll_idx = self.sel_idx
            return

        # Advance scroll_idx until sel_idx fits completely inside list_h
        while self.scroll_idx < self.sel_idx:
            h_sum = 0
            for i in range(self.scroll_idx, self.sel_idx + 1):
                h_sum += self._item_height(self.list_items[i])
            if h_sum <= list_h:
                break
            self.scroll_idx += 1

    def play_station(self, station: dict):
        if station.get("kind", "radio") == "radio":
            sid = station["id"]
            self.last_station_id = sid
            if sid in self.recents:
                self.recents.remove(sid)
            self.recents.insert(0, sid)
            self.recents = self.recents[:60]
            self._save_state()
        self.engine.play(station)

    def toggle_favorite(self, station: dict):
        if not station:
            return
        sid = station["id"]
        if sid in self.favorites:
            self.favorites.remove(sid)
            self.show_toast(f"Removed from Favorites")
        else:
            self.favorites.insert(0, sid)
            self.show_toast(f"Saved to Favorites")
        self._save_state()
        if TABS[self.tab_idx] == "FAV" and not self.sub_filter and not self.search_query:
            self._rebuild_list(keep_selection=True)

    def tune_relative(self, delta: int):
        """Next / Prev playable item in current list (radio, podcast episodes, or top 40)."""
        if self.list_mode == "stations" and self.list_items:
            pool = [
                x for x in self.list_items
                if not x.get("_is_header") and not x.get("_is_load_more") and x.get("stream_url")
            ]
        else:
            pool = self.stations
        if not pool:
            pool = self.stations
        if not pool:
            return
        snap = self.engine.snapshot()
        cur = snap["station"]
        idx = 0
        if cur:
            for i, s in enumerate(pool):
                if s["id"] == cur["id"]:
                    idx = (i + delta) % len(pool)
                    break
        st = pool[idx]
        if self.list_mode == "stations":
            for i, item in enumerate(self.list_items):
                if not item.get("_is_header") and item.get("id") == st["id"]:
                    self.sel_idx = i
                    self._ensure_visible()
                    break
        self.play_station(st)

    def tune_random(self):
        if self.list_mode == "stations" and self.list_items:
            pool = [
                x for x in self.list_items
                if not x.get("_is_header") and not x.get("_is_load_more") and x.get("stream_url")
            ]
        else:
            pool = self.stations
        if not pool:
            pool = self.stations
        if not pool:
            return
        st = random.choice(pool)
        self.play_station(st)
        self.view = "player"
        self.show_toast(f"Random: {st['title']}", 2.2)

    def set_screen_off(self, off: bool):
        if off and not self.screen_off:
            self.saved_brightness = get_saved_brightness()
            self.screen_off = True
            set_screen_backlight(False, self.saved_brightness)
        elif not off and self.screen_off:
            self.screen_off = False
            set_screen_backlight(True, self.saved_brightness)

    def cycle_sleep_timer(self):
        self.sleep_preset_idx = (self.sleep_preset_idx + 1) % len(SLEEP_PRESETS)
        mins = SLEEP_PRESETS[self.sleep_preset_idx]
        if mins == 0:
            self.sleep_deadline = 0.0
            self.show_toast("Sleep Timer: OFF")
        else:
            self.sleep_deadline = time.time() + mins * 60
            self.show_toast(f"Sleep Timer: {mins} min")

    def cycle_visualizer(self, delta: int = 1):
        self.vis_idx = (self.vis_idx + delta) % len(VIS_MODES)
        self._save_state()
        self.show_toast(f"Visualizer: {VIS_MODES[self.vis_idx][1]}", 1.5)

    # -----------------------------------------------------------------------
    # Fullscreen Apple-Style Cover Flow Data & Navigation
    # -----------------------------------------------------------------------
    def enter_coverflow(self):
        """Build Cover Flow groups matching the current Browser list & grouping."""
        groups = []
        is_grouped = False
        target_station_id = None
        target_group_name = None

        # When returning from Player view, keep focus on the currently playing (or last Cover Flow) station!
        if self.view == "player":
            snap = self.engine.snapshot()
            if snap["station"]:
                target_station_id = snap["station"]["id"]
            if target_station_id is None:
                cf_st = self._cf_current_station()
                if cf_st:
                    target_station_id = cf_st.get("id")
        elif self.list_mode == "stations" and self.list_items and 0 <= self.sel_idx < len(self.list_items):
            cur_item = self.list_items[self.sel_idx]
            if cur_item.get("_is_header"):
                target_group_name = cur_item.get("group_key")
            else:
                target_station_id = cur_item.get("id")

        if target_station_id is None and target_group_name is None:
            snap = self.engine.snapshot()
            if snap["station"]:
                target_station_id = snap["station"]["id"]

        # If on ALL tab with active Grouping, build full multi-group Cover Flow
        if self._is_all_tab_active() and GROUP_MODES[self.group_idx][0] != "none":
            gmode = GROUP_MODES[self.group_idx][0]
            smode = SORT_MODES[self.sort_idx][0]
            buckets = collections.defaultdict(list)
            for st in self.stations:
                buckets[self._group_key_for(st, gmode)].append(st)
            if gmode == "band":
                order = ["FM Radio", "AM Radio", "Online Streams"]
                gkeys = [k for k in order if k in buckets] + [k for k in buckets if k not in order]
            elif gmode == "letter":
                def _lkey(k):
                    return (0, k) if k == "0-9" else ((2, k) if k == "#" else (1, k))
                gkeys = sorted(buckets.keys(), key=_lkey, reverse=(smode == "name_desc"))
            else:
                if smode in ("name_asc", "city"):
                    gkeys = sorted(buckets.keys(), key=lambda k: k.lower())
                elif smode == "name_desc":
                    gkeys = sorted(buckets.keys(), key=lambda k: k.lower(), reverse=True)
                else:
                    gkeys = sorted(buckets.keys(), key=lambda k: (-len(buckets[k]), k.lower()))
            for gk in gkeys:
                groups.append((gk, self._sort_stations(buckets[gk])))
            is_grouped = len(groups) > 1
        elif self.list_mode == "stations" and self.list_items:
            real_st = [
                x for x in self.list_items
                if not x.get("_is_header") and not x.get("_is_load_more")
            ]
            if self.search_query:
                lbl = f"SEARCH: \"{self.search_query}\""
            elif self.sub_filter:
                ft, fv = self.sub_filter
                if ft == "podcast":
                    lbl = f"PODCAST: {fv.get('title', '')}"
                elif ft == "song_stations":
                    lbl = f"PLAYED ON: {fv.get('title', '')}"
                else:
                    lbl = f"{ft.upper()}: {fv}"
            else:
                tab = TABS[self.tab_idx]
                if tab == "ALL":
                    lbl = f"ALL STATIONS  ({SORT_MODES[self.sort_idx][1]})"
                elif tab == "PODCAST":
                    lbl = "PHILIPPINE PODCASTS"
                elif tab == "TOP 40":
                    lbl = "TOP 40 PH RADIO SONGS"
                else:
                    lbl = tab
            if real_st:
                groups.append((lbl, real_st))
        elif TABS[self.tab_idx] == "REGION":
            buckets = collections.defaultdict(list)
            for st in self.stations:
                buckets[st.get("region") or "Other / Online"].append(st)
            for r in self.regions:
                if r["name"] in buckets:
                    groups.append((r["name"], buckets[r["name"]]))
            is_grouped = len(groups) > 1
        elif TABS[self.tab_idx] == "GENRE":
            buckets = collections.defaultdict(list)
            for st in self.stations:
                gs = st.get("genres") or ["Other"]
                buckets[gs[0]].append(st)
            for g in self.genres:
                if g["name"] in buckets:
                    groups.append((g["name"], buckets[g["name"]]))
            is_grouped = len(groups) > 1
        elif TABS[self.tab_idx] == "BAND":
            for label, code in BANDS:
                grp = [s for s in self.stations if s.get("band") == code]
                if grp:
                    groups.append((label, grp))
            is_grouped = len(groups) > 1

        if not groups:
            groups = [("ALL STATIONS", list(self.stations))]
            is_grouped = False

        self.cf_groups = groups
        self.cf_is_grouped = is_grouped
        self.cf_group_idx = 0
        self.cf_idx = 0

        # Locate starting group & station
        if target_group_name:
            for gi, (gn, _) in enumerate(groups):
                if gn == target_group_name:
                    self.cf_group_idx = gi
                    self.cf_idx = 0
                    break
        elif target_station_id is not None:
            found = False
            for gi, (_, st_list) in enumerate(groups):
                for si, st in enumerate(st_list):
                    if st["id"] == target_station_id:
                        self.cf_group_idx = gi
                        self.cf_idx = si
                        found = True
                        break
                if found:
                    break

        self.cf_pos = float(self.cf_idx)
        self.view = "coverflow"

    def _cf_current_group(self) -> tuple[str, list[dict]]:
        if not self.cf_groups:
            return ("ALL STATIONS", self.stations)
        self.cf_group_idx = max(0, min(self.cf_group_idx, len(self.cf_groups) - 1))
        return self.cf_groups[self.cf_group_idx]

    def _cf_current_station(self):
        _, st_list = self._cf_current_group()
        if not st_list:
            return None
        self.cf_idx = max(0, min(self.cf_idx, len(st_list) - 1))
        return st_list[self.cf_idx]

    def _cf_move_station(self, delta: int):
        _, st_list = self._cf_current_group()
        if not st_list:
            return
        n = len(st_list)
        new_idx = (self.cf_idx + delta) % n
        # Avoid spinning across the whole list when wrapping from ends
        if abs(new_idx - self.cf_idx) > n // 2 and n > 6:
            self.cf_pos = float(new_idx - (1 if delta > 0 else -1))
        self.cf_idx = new_idx

    def _cf_move_group(self, delta: int):
        if not self.cf_is_grouped or len(self.cf_groups) <= 1:
            return
        self.cf_group_idx = (self.cf_group_idx + delta) % len(self.cf_groups)
        self.cf_idx = 0
        self.cf_pos = 0.35 if delta > 0 else -0.35
        gname, st_list = self.cf_groups[self.cf_group_idx]
        self.show_toast(f"{gname} ({len(st_list)})", 1.3)

    def _cf_sync_to_browser(self):
        st = self._cf_current_station()
        if not st or self.list_mode != "stations":
            return
        for i, item in enumerate(self.list_items):
            if not item.get("_is_header") and item.get("id") == st["id"]:
                self.sel_idx = i
                self._ensure_visible()
                return

    # -----------------------------------------------------------------------
    # Input Handling
    # -----------------------------------------------------------------------
