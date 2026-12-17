#!/usr/bin/env python3
"""UI Views for Bluetooth Audio Receiver: Main Player/Pairing, Paired Devices Drawer, Pocket Mode."""

import math
import time

from bt_core.constants import (
    C_AMBER,
    C_BG,
    C_BG_BOTTOM,
    C_BORDER,
    C_BORDER_HI,
    C_BT_BLUE,
    C_BT_DEEP,
    C_CARD_SEL,
    C_FOOTER,
    C_HEADER,
    C_RED,
    C_SPOTIFY,
    C_SPOTIFY_HI,
    C_SURFACE,
    C_SURFACE_ALT,
    C_TEXT,
    C_TEXT_DIM,
    C_TEXT_SUB,
    SCREEN_H,
    SCREEN_W,
)


def _fmt_ms(ms: int) -> str:
    sec = max(0, int(ms // 1000))
    return f"{sec // 60}:{sec % 60:02d}"


def render_pocket_view(gfx, bt: dict, media: dict, vol: int, batt: int):
    """Ultra-low-CPU black Pocket Mode display while Spotify keeps playing over Bluetooth."""
    gfx.clear((0, 0, 0))
    now_str = time.strftime("%H:%M")
    gfx.draw_text(now_str, SCREEN_W // 2, 150, gfx.f_clock, (55, 65, 80), align="center")
    if bt["connected_name"]:
        line = media["title"] or f"Connected: {bt['connected_name']}"
        gfx.draw_text(line, SCREEN_W // 2, 224, gfx.f_h2, (36, 130, 72), align="center", max_w=540)
        if media["artist"]:
            gfx.draw_text(media["artist"], SCREEN_W // 2, 250, gfx.f_small, (65, 80, 98), align="center", max_w=500)
    else:
        gfx.draw_text(f"Bluetooth Speaker Ready ({bt['alias']})", SCREEN_W // 2, 226, gfx.f_body, (60, 80, 105), align="center")

    batt_txt = f"BAT {batt}%" if batt >= 0 else ""
    gfx.draw_text(f"POCKET MODE  •  VOL {vol}%  {batt_txt}", SCREEN_W // 2, 310, gfx.f_small, (55, 65, 80), align="center")
    gfx.draw_text("Press any button to wake screen", SCREEN_W // 2, 342, gfx.f_micro, (45, 55, 68), align="center")
    gfx.present()


def render_main_view(gfx, state: dict, bt: dict, media: dict, vis,
                     bands: list[float], peaks: list[float], wave: list[float],
                     rms: float, live_audio: bool, t: float):
    """Main Bluetooth Speaker & Spotify Now-Playing view."""
    gfx.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, C_BG, C_BG_BOTTOM, steps=14)

    # ── Top Header Bar ──────────────────────────────────────────────────────
    gfx.fill_rect(0, 0, SCREEN_W, 44, C_HEADER)
    gfx.fill_rect(0, 43, SCREEN_W, 1, C_BORDER)

    # Bluetooth Icon Badge + Title
    stream_on = bool(state.get("audio_stream", True))
    gfx.rounded_box(12, 8, 28, 28, 7, C_BT_DEEP, 255)
    gfx.draw_bt_symbol(26, 22, 14, (255, 255, 255))
    hdr_title = "Bluetooth Speaker" if stream_on else "Media Controller"
    gfx.draw_text(hdr_title, 48, 12, gfx.f_h1, C_TEXT)

    # Live Status Pill
    phase = bt["phase"]
    is_conn = bool(bt["connected_mac"])
    is_playing = (live_audio and stream_on) or media["status"] == "playing" or (stream_on and media["transport_state"] == "active")
    if phase == "error":
        pill_col, pill_txt = C_RED, "ERROR"
    elif phase == "starting":
        pill_col, pill_txt = C_AMBER, "STARTING"
    elif is_conn and not stream_on:
        pill_col, pill_txt = C_AMBER, "REMOTE ONLY"
    elif is_conn and is_playing:
        pill_col, pill_txt = C_SPOTIFY, "STREAMING"
    elif is_conn:
        pill_col, pill_txt = C_BT_BLUE, "CONNECTED"
    elif bt["discoverable"]:
        pill_col, pill_txt = C_BT_BLUE, "PAIRING ON"
    else:
        pill_col, pill_txt = C_TEXT_DIM, "HIDDEN"

    pw = gfx.measure_text(pill_txt, gfx.f_micro)[0] + 18
    gfx.rounded_box(226, 12, pw, 20, 9, pill_col, 55)
    gfx.rounded_rect(226, 12, pw, 20, 9, pill_col, 220)
    gfx.draw_text(pill_txt, 226 + pw // 2, 22, gfx.f_micro, pill_col, align="center_both")

    # Right telemetry: Codec + Amp + Volume + Battery
    rx = SCREEN_W - 14
    batt = state["battery"]
    if batt >= 0:
        bcol = C_RED if batt <= 15 else (C_AMBER if batt <= 35 else C_SPOTIFY)
        btxt = f"BAT {batt}%"
        gfx.draw_text(btxt, rx, 14, gfx.f_micro, bcol, align="right")
        rx -= gfx.measure_text(btxt, gfx.f_micro)[0] + 14

    if stream_on:
        vtxt = "MUTE" if state["muted"] else f"VOL {state['volume']}%"
        vcol = C_RED if state["muted"] else (C_AMBER if state["volume"] > 100 else C_TEXT)
        gfx.draw_text(vtxt, rx, 14, gfx.f_micro, vcol, align="right")
        rx -= gfx.measure_text(vtxt, gfx.f_micro)[0] + 12

        amp_lbl = state.get("amp_label", "1.6x")
        amp_col = C_AMBER if state.get("amp_gain", 1.0) >= 2.0 else (C_SPOTIFY if state.get("amp_gain", 1.0) > 1.0 else C_TEXT_SUB)
        atxt = f"AMP {amp_lbl}"
        aw = gfx.measure_text(atxt, gfx.f_micro)[0] + 12
        gfx.rounded_box(rx - aw, 12, aw, 20, 6, amp_col, 42)
        gfx.rounded_rect(rx - aw, 12, aw, 20, 6, amp_col, 190)
        gfx.draw_text(atxt, rx - aw // 2, 22, gfx.f_micro, amp_col, align="center_both")
        rx -= aw + 8

        if is_conn:
            ctxt = media["codec"] or "SBC"
            cw = gfx.measure_text(ctxt, gfx.f_micro)[0] + 12
            gfx.rounded_box(rx - cw, 12, cw, 20, 6, C_SURFACE_ALT, 255)
            gfx.draw_text(ctxt, rx - cw // 2, 22, gfx.f_micro, C_TEXT_SUB, align="center_both")
    else:
        stxt = "AUDIO OFF [Y]"
        sw = gfx.measure_text(stxt, gfx.f_micro)[0] + 14
        gfx.rounded_box(rx - sw, 12, sw, 20, 6, C_AMBER, 42)
        gfx.rounded_rect(rx - sw, 12, sw, 20, 6, C_AMBER, 195)
        gfx.draw_text(stxt, rx - sw // 2, 22, gfx.f_micro, C_AMBER, align="center_both")

    # ── Controller-Only Full-Screen Media Deck (when Connected & Audio Stream OFF) ─
    if is_conn and not stream_on and phase not in ("error", "starting"):
        _render_controller_deck(gfx, state, bt, media, is_playing, t)
        gfx.fill_rect(0, SCREEN_H - 32, SCREEN_W, 32, C_FOOTER)
        gfx.fill_rect(0, SCREEN_H - 32, SCREEN_W, 1, C_BORDER)
        legend = "[A] Play/Pause  [L1/R1] Track  [Up/Dn] Phone Vol  [Y] Enable Audio Stream  [SEL] Dev  [ST] Pocket  [B] Exit"
        gfx.draw_text(legend, SCREEN_W // 2, SCREEN_H - 16, gfx.f_micro, C_TEXT_SUB, align="center_both")
        _render_toast(gfx, state)
        gfx.present()
        return

    # ── Hero Center Card (Now Playing OR Pairing Guide) ────────────────────
    cx, cy, cw, ch = 14, 54, SCREEN_W - 28, 206
    gfx.rounded_box(cx, cy, cw, ch, 12, C_SURFACE, 245)
    gfx.rounded_rect(cx, cy, cw, ch, 12, C_SPOTIFY if is_playing else C_BORDER, 180)

    if phase == "error":
        gfx.draw_text("Bluetooth Initialization Failed", cx + 22, cy + 28, gfx.f_h1, C_RED)
        gfx.draw_text(bt["error_msg"] or "Unknown Bluetooth error", cx + 22, cy + 60, gfx.f_body, C_TEXT, max_w=cw - 44)
        gfx.draw_text("Press [B] to exit or check RTL8821CS Bluetooth hardware.", cx + 22, cy + 100, gfx.f_small, C_TEXT_SUB)
    elif phase == "starting":
        _render_sonar_badge(gfx, cx + 82, cy + ch // 2, 46, C_AMBER, t, 0.3)
        gfx.draw_text("Starting Bluetooth Speaker...", cx + 154, cy + 56, gfx.f_title, C_TEXT)
        gfx.draw_text(bt["step_msg"], cx + 154, cy + 92, gfx.f_body, C_AMBER, max_w=cw - 176)
        gfx.draw_text("Initializing RTL8821CS radio, BlueZ 5.72, and PipeWire A2DP Sink",
                      cx + 154, cy + 122, gfx.f_small, C_TEXT_SUB, max_w=cw - 176)
    elif not is_conn:
        # Animated Bluetooth sonar beacon + crisp 3-step phone pairing guide
        beacon_col = C_BT_BLUE if bt["discoverable"] else C_TEXT_DIM
        _render_sonar_badge(gfx, cx + 84, cy + ch // 2, 48, beacon_col, t, 0.45 if bt["discoverable"] else 0.0)
        tx = cx + 158
        gfx.draw_text("Ready for Your Phone", tx, cy + 20, gfx.f_title, C_TEXT)
        gfx.draw_text(f"Device Name:  {bt['alias']}", tx, cy + 52, gfx.f_h2, C_SPOTIFY_HI)
        if bt["adapter_mac"]:
            gfx.draw_text(f"Bluetooth MAC:  {bt['adapter_mac']}  •  A2DP Sink: {'READY' if bt['a2dp_sink_ready'] else 'WAITING'}",
                          tx, cy + 75, gfx.f_micro, C_TEXT_DIM)

        # 3-step quick pairing guide
        steps = [
            ("1.", "Open Bluetooth settings on your phone"),
            ("2.", f"Tap \"{bt['alias']}\" — auto-pairs with no PIN"),
            ("3.", "Open Spotify / YouTube and press Play!"),
        ]
        sy = cy + 102
        for num, desc in steps:
            gfx.draw_text(num, tx, sy, gfx.f_h2, C_BT_BLUE)
            gfx.draw_text(desc, tx + 24, sy + 1, gfx.f_body, C_TEXT_SUB, max_w=cw - 196)
            sy += 24

        # Paired count pill bottom-right of hero card
        n_paired = len(bt["paired_devices"])
        ptxt = f"{n_paired} Paired Device{'s' if n_paired != 1 else ''}  [SELECT]"
        gfx.draw_text(ptxt, cx + cw - 16, cy + ch - 22, gfx.f_micro, C_BT_BLUE, align="right")
    else:
        # Connected / Spotify Now Playing!
        pulse = min(1.0, rms * 4.5) if live_audio else 0.0
        cover_path = state.get("cover_path")
        if cover_path:
            _render_album_cover(gfx, cx + 16, cy + 46, 110, cover_path, is_playing, pulse, t)
        else:
            _render_disc_badge(gfx, cx + 82, cy + 96, 52, is_playing, pulse, t)

        tx = cx + 158
        max_tw = cw - 176
        # Phone name + phone battery badge
        dev_lbl = bt["connected_name"] or media["device_name"] or "Connected Phone"
        if media["phone_battery"] >= 0:
            dev_lbl += f"  •  Phone {media['phone_battery']}%"
        gfx.draw_text(dev_lbl, tx, cy + 16, gfx.f_micro, C_BT_BLUE, max_w=max_tw)

        # Track Title, Artist, Album
        title = media["title"] or ("Streaming Audio..." if is_playing else "Connected — Ready to Play")
        artist = media["artist"] or ("Play Spotify or any audio app on your phone" if not media["title"] else "")
        album = media["album"]

        gfx.draw_text(title, tx, cy + 38, gfx.f_title, C_TEXT, max_w=max_tw)
        if artist:
            gfx.draw_text(artist, tx, cy + 68, gfx.f_h2, C_SPOTIFY_HI if media["title"] else C_TEXT_SUB, max_w=max_tw)
        if album:
            gfx.draw_text(album, tx, cy + 90, gfx.f_small, C_TEXT_DIM, max_w=max_tw)

        # Live Progress Bar (when AVRCP duration is available)
        py = cy + 120
        pw_bar = max_tw - 6
        dur = media["duration_ms"]
        pos = media["position_ms"]
        gfx.rounded_box(tx, py, pw_bar, 6, 3, C_SURFACE_ALT, 255)
        if dur > 0:
            frac = max(0.0, min(1.0, pos / float(dur)))
            fill_w = max(6, int(pw_bar * frac))
            gfx.rounded_box(tx, py, fill_w, 6, 3, C_SPOTIFY, 255)
            gfx.draw_text(_fmt_ms(pos), tx, py + 11, gfx.f_micro, C_TEXT_SUB)
            gfx.draw_text(_fmt_ms(dur), tx + pw_bar, py + 11, gfx.f_micro, C_TEXT_SUB, align="right")
        else:
            # Indeterminate streaming glow bar
            if is_playing:
                seg_w = 90
                sx = tx + int(((t * 110) % max(1, pw_bar - seg_w)))
                gfx.rounded_box(sx, py, seg_w, 6, 3, C_SPOTIFY, 220)
            gfx.draw_text("LIVE BLUETOOTH STREAM" if is_playing else "IDLE — PRESS PLAY ON PHONE",
                          tx, py + 11, gfx.f_micro, C_TEXT_DIM)

        # AVRCP Remote Transport Controls Row
        ty = cy + 158
        flash_btn = state["flash_btn"] if time.time() < state["flash_until"] else ""
        btns = [
            ("prev", "L1  << Prev", tx, 118),
            ("play", "A  Pause" if media["status"] == "playing" else "A  Play", tx + 128, 134),
            ("next", "Next >>  R1", tx + 272, 118),
        ]
        for bid, blbl, bx, bw in btns:
            hi = (flash_btn == bid)
            bg_c = C_SPOTIFY if (bid == "play" and (hi or is_playing)) else (C_BT_BLUE if hi else C_SURFACE_ALT)
            bg_a = 240 if hi else (180 if (bid == "play" and is_playing) else 255)
            gfx.rounded_box(bx, ty, bw, 32, 8, bg_c, bg_a)
            gfx.rounded_rect(bx, ty, bw, 32, 8, C_SPOTIFY_HI if hi else C_BORDER, 220)
            gfx.draw_text(blbl, bx + bw // 2, ty + 16, gfx.f_micro, C_TEXT, align="center_both")

    # ── Live FFT Audio Visualizer Card ──────────────────────────────────────
    vx, vy, vw, vh = 14, 270, SCREEN_W - 28, 168
    gfx.rounded_box(vx, vy, vw, vh, 12, C_SURFACE, 245)
    gfx.rounded_rect(vx, vy, vw, vh, 12, C_BORDER, 180)

    # Visualizer Header Row
    gfx.draw_text("LIVE SPECTRUM", vx + 14, vy + 10, gfx.f_micro, C_TEXT_DIM)
    gfx.draw_text(f"[X] {vis.label}", vx + 114, vy + 10, gfx.f_micro, C_BT_BLUE)
    audio_lbl = "AUDIO LIVE" if live_audio else ("A2DP LINKED" if state["audio_linked"] else "STANDBY")
    audio_col = C_SPOTIFY if live_audio else (C_BT_BLUE if state["audio_linked"] else C_TEXT_DIM)
    gfx.filled_circle(vx + vw - 92, vy + 16, 4, audio_col, 255)
    gfx.draw_text(audio_lbl, vx + vw - 14, vy + 10, gfx.f_micro, audio_col, align="right")

    vis.render(
        gfx,
        (vx + 10, vy + 28, vw - 20, vh - 34),
        bands, peaks, wave, rms, live_audio,
        C_SPOTIFY if is_playing else C_BT_BLUE, t,
    )

    # ── Bottom Controls Legend Bar ──────────────────────────────────────────
    gfx.fill_rect(0, SCREEN_H - 32, SCREEN_W, 32, C_FOOTER)
    gfx.fill_rect(0, SCREEN_H - 32, SCREEN_W, 1, C_BORDER)
    y_lbl = "[Y] Remote" if is_conn else "[Y] Pair"
    legend = f"[A] Play  [L1/R1] Track  [Up/Dn] Vol  [L2/R2] Amp  [X] Vis  {y_lbl}  [SEL] Dev  [ST] Pocket  [B] Exit"
    gfx.draw_text(legend, SCREEN_W // 2, SCREEN_H - 16, gfx.f_micro, C_TEXT_SUB, align="center_both")

    _render_toast(gfx, state)
    gfx.present()


def _render_controller_deck(gfx, state: dict, bt: dict, media: dict, is_playing: bool, t: float):
    """Full-height Car-Thing / Media Controller Deck with large Album/CD Cover when Audio Stream is OFF."""
    cx, cy, cw, ch = 14, 54, SCREEN_W - 28, 384
    gfx.rounded_box(cx, cy, cw, ch, 14, C_SURFACE, 245)
    gfx.rounded_rect(cx, cy, cw, ch, 14, C_SPOTIFY if is_playing else C_AMBER, 170)

    # Subtle gentle pulse for album glow even without local FFT audio
    pulse = 0.25 + 0.20 * math.sin(t * 2.8) if is_playing else 0.0
    cover_path = state.get("cover_path")
    if cover_path:
        _render_album_cover(gfx, cx + 22, cy + 44, 184, cover_path, is_playing, pulse, t)
    else:
        _render_disc_badge(gfx, cx + 118, cy + 136, 82, is_playing, pulse, t)

    # Right info + progress column
    tx = cx + 266
    max_tw = cw - 286
    dev_lbl = bt["connected_name"] or media["device_name"] or "Connected Phone"
    if media["phone_battery"] >= 0:
        dev_lbl += f"  •  Phone {media['phone_battery']}%"
    gfx.draw_text(dev_lbl, tx, cy + 30, gfx.f_micro, C_BT_BLUE, max_w=max_tw)

    # Mode badge
    mb_txt = "MEDIA CONTROLLER  •  AUDIO ON PHONE"
    gfx.draw_text(mb_txt, tx, cy + 48, gfx.f_micro, C_AMBER, max_w=max_tw)

    title = media["title"] or ("Playing on Phone..." if is_playing else "Media Controller Ready")
    artist = media["artist"] or ("Control Spotify / YouTube playback from your Anbernic" if not media["title"] else "")
    album = media["album"]

    gfx.draw_text(title, tx, cy + 78, gfx.f_title, C_TEXT, max_w=max_tw)
    if artist:
        gfx.draw_text(artist, tx, cy + 112, gfx.f_h1, C_SPOTIFY_HI if media["title"] else C_TEXT_SUB, max_w=max_tw)
    if album:
        gfx.draw_text(album, tx, cy + 140, gfx.f_body, C_TEXT_DIM, max_w=max_tw)

    # Wide progress bar
    py = cy + 186
    pw_bar = max_tw - 4
    dur = media["duration_ms"]
    pos = media["position_ms"]
    gfx.rounded_box(tx, py, pw_bar, 8, 4, C_SURFACE_ALT, 255)
    if dur > 0:
        frac = max(0.0, min(1.0, pos / float(dur)))
        fill_w = max(8, int(pw_bar * frac))
        gfx.rounded_box(tx, py, fill_w, 8, 4, C_SPOTIFY, 255)
        gfx.draw_text(_fmt_ms(pos), tx, py + 14, gfx.f_small, C_TEXT_SUB)
        gfx.draw_text(_fmt_ms(dur), tx + pw_bar, py + 14, gfx.f_small, C_TEXT_SUB, align="right")
    else:
        if is_playing:
            seg_w = 88
            sx = tx + int(((t * 105) % max(1, pw_bar - seg_w)))
            gfx.rounded_box(sx, py, seg_w, 8, 4, C_SPOTIFY, 210)
        gfx.draw_text("AVRCP REMOTE CONNECTED" if media["has_player"] else "READY — OPEN MUSIC APP ON PHONE",
                      tx, py + 14, gfx.f_micro, C_TEXT_DIM)

    # Big tactile Transport Deck across full card width
    ty = cy + 256
    flash_btn = state["flash_btn"] if time.time() < state["flash_until"] else ""
    btns = [
        ("prev", "L1 / Left   << Prev", cx + 22, 174),
        ("play", "A   Pause" if media["status"] == "playing" else "A   Play", cx + 210, 192),
        ("next", "Next >>   R1 / Right", cx + 416, 174),
    ]
    for bid, blbl, bx, bw in btns:
        hi = (flash_btn == bid)
        bg_c = C_SPOTIFY if (bid == "play" and (hi or is_playing)) else (C_BT_BLUE if hi else C_SURFACE_ALT)
        bg_a = 245 if hi else (185 if (bid == "play" and is_playing) else 255)
        gfx.rounded_box(bx, ty, bw, 46, 10, bg_c, bg_a)
        gfx.rounded_rect(bx, ty, bw, 46, 10, C_SPOTIFY_HI if hi else C_BORDER_HI, 220)
        gfx.draw_text(blbl, bx + bw // 2, ty + 23, gfx.f_h2, C_TEXT, align="center_both")

    # Quick Audio Stream Toggle Banner at bottom of Controller Deck
    by = cy + 318
    gfx.rounded_box(cx + 22, by, cw - 44, 44, 10, C_SURFACE_ALT, 235)
    gfx.rounded_rect(cx + 22, by, cw - 44, 44, 10, C_AMBER, 175)
    gfx.draw_text("Audio Stream:  OFF  (Phone / Earbuds)", cx + 38, by + 13, gfx.f_body, C_TEXT)
    gfx.draw_text("[Y] Enable Speaker Audio", cx + cw - 38, by + 12, gfx.f_h2, C_AMBER, align="right")


def render_devices_drawer(gfx, state: dict, bt: dict):
    """Modal overlay for managing Paired Phones and Bluetooth Speaker Settings."""
    gfx.fill_vgrad(0, 0, SCREEN_W, SCREEN_H, C_BG, C_BG_BOTTOM, steps=12)
    gfx.fill_rect(0, 0, SCREEN_W, 46, C_HEADER)
    gfx.fill_rect(0, 45, SCREEN_W, 1, C_BORDER)
    gfx.draw_text("Paired Devices & Speaker Settings", 18, 13, gfx.f_h1, C_TEXT)
    gfx.draw_text("[B / SELECT] Back", SCREEN_W - 18, 16, gfx.f_micro, C_TEXT_SUB, align="right")

    rows = state["drawer_rows"]
    sel = state["drawer_sel"]
    y = 60
    row_h = 46

    for idx, row in enumerate(rows):
        if y + row_h > SCREEN_H - 42:
            break
        is_sel = (idx == sel)
        bg = C_CARD_SEL if is_sel else C_SURFACE
        bd = C_BORDER_HI if is_sel else C_BORDER
        gfx.rounded_box(18, y, SCREEN_W - 36, row_h - 6, 8, bg, 255)
        gfx.rounded_rect(18, y, SCREEN_W - 36, row_h - 6, 8, bd, 230 if is_sel else 140)

        kind = row["kind"]
        if kind == "device":
            d = row["device"]
            dot_c = C_SPOTIFY if d["connected"] else C_TEXT_DIM
            gfx.filled_circle(36, y + 20, 5, dot_c, 255)
            gfx.draw_text(d["name"], 52, y + 7, gfx.f_h2, C_TEXT, max_w=340)
            sub = f"{d['mac']}  •  {'CONNECTED' if d['connected'] else 'PAIRED'}"
            gfx.draw_text(sub, 52, y + 24, gfx.f_micro, C_SPOTIFY if d["connected"] else C_TEXT_DIM)
            act = "[A] Disconnect   [X] Forget" if d["connected"] else "[A] Connect   [X] Forget"
            gfx.draw_text(act, SCREEN_W - 30, y + 20, gfx.f_micro, C_BT_BLUE if is_sel else C_TEXT_SUB, align="right")
        elif kind == "setting":
            gfx.draw_text(row["label"], 32, y + 12, gfx.f_h2, C_TEXT)
            gfx.draw_text(row["value"], SCREEN_W - 30, y + 12, gfx.f_h2, row.get("color", C_BT_BLUE), align="right")
        elif kind == "empty":
            gfx.draw_text("No paired phones yet — pair from your phone's Bluetooth menu!",
                          SCREEN_W // 2, y + 20, gfx.f_body, C_TEXT_SUB, align="center_both")
        y += row_h

    gfx.fill_rect(0, SCREEN_H - 32, SCREEN_W, 32, C_FOOTER)
    gfx.fill_rect(0, SCREEN_H - 32, SCREEN_W, 1, C_BORDER)
    gfx.draw_text("[Up/Dn] Navigate   [A] Activate / Toggle   [X] Forget Device   [B] Close",
                  SCREEN_W // 2, SCREEN_H - 16, gfx.f_micro, C_TEXT_SUB, align="center_both")

    _render_toast(gfx, state)
    gfx.present()


def _render_sonar_badge(gfx, cx: int, cy: int, rad: int, col: tuple[int, int, int], t: float, intensity: float):
    if intensity > 0.01:
        for k in range(3):
            phase = (t * 0.65 + k / 3.0) % 1.0
            r_ring = int(rad + phase * 32)
            a_ring = int((1.0 - phase) * 140 * intensity)
            gfx.aa_circle(cx, cy, r_ring, col, a_ring)
    gfx.filled_circle(cx, cy, rad, C_SURFACE_ALT, 255)
    gfx.aa_circle(cx, cy, rad, col, 220)
    gfx.filled_circle(cx, cy, rad - 8, col, 38)
    gfx.draw_bt_symbol(cx, cy, 34, col)


def _render_album_cover(gfx, x: int, y: int, size: int, cover_path: str, playing: bool, pulse: float, t: float):
    """Crisp album/CD cover sleeve with a spinning CD peeking out the right edge."""
    # Spinning CD / vinyl disc peeking out behind the right edge of the sleeve
    dcx = x + size - 24
    dcy = y + size // 2
    drad = int(size * 0.40)
    if playing:
        gfx.aa_circle(dcx, dcy, int(drad + 5 + pulse * 8), C_SPOTIFY, int(75 + pulse * 110))
    gfx.filled_circle(dcx, dcy, drad, (20, 28, 42), 255)
    gfx.aa_circle(dcx, dcy, drad, (110, 140, 180), 175)
    gfx.aa_circle(dcx, dcy, drad - 8, (64, 86, 118), 115)
    gfx.aa_circle(dcx, dcy, drad - 16, (50, 68, 96), 95)
    gfx.filled_circle(dcx, dcy, 13, C_SPOTIFY if playing else C_BT_DEEP, 225)
    gfx.filled_circle(dcx, dcy, 4, C_BG, 255)
    # Rotating specular glint dot on the peeking CD
    ang = t * (2.8 if playing else 0.0)
    gx = int(dcx + math.cos(ang) * (drad - 11))
    gy = int(dcy + math.sin(ang) * (drad - 11))
    gfx.filled_circle(gx, gy, 3, (215, 240, 255), 185)

    # Soft drop shadow + audio-reactive outer glow behind square album cover
    gfx.fill_rect(x + 4, y + 5, size, size, (0, 0, 0), 135)
    if playing:
        pad = 2 + int(pulse * 3)
        gfx.rounded_rect(x - pad, y - pad, size + pad * 2, size + pad * 2, 6, C_SPOTIFY, int(80 + pulse * 125))

    # Render album cover JPEG/PNG via cached SDL_Texture
    if not gfx.draw_image(cover_path, x, y, size, size):
        _render_disc_badge(gfx, x + size // 2, y + size // 2, size // 2, playing, pulse, t)
        return
    gfx.draw_rect(x, y, size, size, C_SPOTIFY_HI if playing else C_BORDER_HI, 210)


def _render_disc_badge(gfx, cx: int, cy: int, rad: int, playing: bool, pulse: float, t: float):
    if playing:
        aura = int(rad + 8 + pulse * 14)
        gfx.aa_circle(cx, cy, aura, C_SPOTIFY, int(90 + pulse * 130))
        gfx.aa_circle(cx, cy, aura + 6, C_BT_BLUE, int(45 + pulse * 80))
    gfx.filled_circle(cx, cy, rad, (16, 22, 34), 255)
    gfx.aa_circle(cx, cy, rad, C_SPOTIFY if playing else C_BORDER_HI, 235)
    # Subtle vinyl grooves
    for gr in (rad - 10, rad - 20):
        gfx.aa_circle(cx, cy, gr, (48, 64, 90), 120)
    # Center label + rotating accent dot
    gfx.filled_circle(cx, cy, 18, C_SPOTIFY if playing else C_BT_DEEP, 235)
    gfx.filled_circle(cx, cy, 5, C_BG, 255)
    ang = t * (2.6 if playing else 0.0)
    dx = int(cx + math.cos(ang) * (rad - 15))
    dy = int(cy + math.sin(ang) * (rad - 15))
    gfx.filled_circle(dx, dy, 4, C_SPOTIFY_HI if playing else C_TEXT_DIM, 230)


def _render_toast(gfx, state: dict):
    now = time.time()
    if state["toast"] and now < state["toast_until"]:
        tw = gfx.measure_text(state["toast"], gfx.f_small)[0]
        pw = min(SCREEN_W - 40, tw + 30)
        px = (SCREEN_W - pw) // 2
        py = 56
        gfx.rounded_box(px, py, pw, 28, 8, (12, 18, 30), 235)
        gfx.rounded_rect(px, py, pw, 28, 8, C_SPOTIFY, 220)
        gfx.draw_text(state["toast"], SCREEN_W // 2, py + 14, gfx.f_small, C_TEXT, align="center_both")
