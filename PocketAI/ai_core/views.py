#!/usr/bin/env python3
"""Pocket AI Views: Chat Stream, Quick Prompt + OSK Composer, and GGUF Model Manager."""

import time

from ai_core.constants import (
    C_ACCENT,
    C_AI_BUB,
    C_BG,
    C_BLUE,
    C_BORDER,
    C_FOOTER,
    C_GOLD,
    C_GREEN,
    C_HEADER,
    C_RED,
    C_SURFACE,
    C_SURFACE_HI,
    C_TEXT,
    C_TEXT_DIM,
    C_TEXT_SUB,
    C_USER_BUB,
    C_VIOLET,
    OSK_ROWS,
    PERSONAS,
    QUICK_PROMPTS,
    SCREEN_H,
    SCREEN_W,
)


class PocketViews:
    """Renders all Pocket AI views cleanly within 640x480."""

    def render(self, app):
        r = app.gfx
        now = time.time()
        snap = app.engine.snapshot()
        dl = app.models.download_snapshot()

        r.clear(C_BG)
        self._draw_header(app, snap)

        if app.view == "chat":
            self._draw_chat_view(app, snap, now)
        elif app.view == "compose":
            self._draw_chat_view(app, snap, now)
            self._draw_compose_modal(app, now)
        elif app.view == "models":
            self._draw_models_view(app, snap, dl)

        self._draw_footer(app, snap, dl)
        self._draw_toast(app, now)
        r.present()

    def _draw_header(self, app, snap: dict):
        r = app.gfx
        r.fill_rect(0, 0, SCREEN_W, 48, C_HEADER)
        r.fill_rect(0, 47, SCREEN_W, 1, C_BORDER)

        # Brand + Active Status Dot
        st = snap["state"]
        dot_col = (
            C_GREEN if st == "ready"
            else (C_ACCENT if st == "generating"
                  else (C_GOLD if st == "loading"
                        else (C_RED if st == "error" else C_TEXT_DIM)))
        )
        r.fill_rect(14, 15, 8, 8, dot_col)
        r.draw_text("POCKET AI", 28, 8, r.f_h1, C_TEXT)

        # Active model / status subtitle
        sub = snap["status_msg"] if snap["status_msg"] else "Offline ARM64 LLM"
        r.draw_text(sub, 28, 29, r.f_micro, C_ACCENT if st in ("ready", "generating") else C_TEXT_SUB, max_w=310)

        # Active Persona Pill
        _, p_name, _ = PERSONAS[app.persona_idx]
        pw, _ = r.measure_text(r.f_micro, p_name)
        px = 348
        r.fill_rect(px, 11, pw + 18, 24, (32, 26, 62))
        r.draw_rect(px, 11, pw + 18, 24, C_VIOLET, 1)
        r.draw_text(p_name, px + 9, 16, r.f_micro, C_VIOLET)

        # Right HW Telemetry: Free RAM + H700 Temp + tok/s
        tps_txt = f"{snap['tok_per_sec']:.1f} tok/s" if snap["tok_per_sec"] > 0.05 else "OFFLINE"
        r.draw_text(tps_txt, SCREEN_W - 14, 9, r.f_micro, C_GREEN if snap["tok_per_sec"] > 0 else C_TEXT_DIM, align="right")
        hw_txt = f"RAM {app.ram_free_mb}M  •  {app.cpu_temp_c}°C"
        t_col = C_RED if app.cpu_temp_c >= 72 else (C_GOLD if app.cpu_temp_c >= 62 else C_TEXT_SUB)
        r.draw_text(hw_txt, SCREEN_W - 14, 27, r.f_micro, t_col, align="right")

    def _draw_chat_view(self, app, snap: dict, now: float):
        r = app.gfx
        chat_top = 52
        chat_h = SCREEN_H - 52 - 36
        pad_x = 14
        max_bub_w = 500
        line_h = 18

        # Build display list = committed history + live streaming reply if generating
        msgs = list(app.messages)
        if snap["state"] == "generating":
            cursor = " _" if int(now * 3.0) % 2 == 0 else ""
            body = (snap["stream_text"] + cursor) if snap["stream_text"] else "Thinking..."
            msgs.append({"role": "assistant", "content": body, "streaming": True})

        if not msgs:
            # Friendly onboarding card
            cx, cy, cw, ch = 46, 98, SCREEN_W - 92, 260
            r.fill_rect(cx, cy, cw, ch, C_SURFACE)
            r.draw_rect(cx, cy, cw, ch, C_ACCENT if snap["state"] == "ready" else C_BORDER, 2)
            r.draw_text("100% OFFLINE POCKET LLM", SCREEN_W // 2, cy + 22, r.f_h1, C_ACCENT, align="center")
            r.draw_text("Powered by ARM64 llama.cpp on Allwinner H700", SCREEN_W // 2, cy + 48, r.f_small, C_TEXT_SUB, align="center")

            if not app.models.has_engine():
                r.draw_text("Step 1: Press [Y] to install llama.cpp ARM64 Engine", SCREEN_W // 2, cy + 96, r.f_bold, C_GOLD, align="center")
                r.draw_text("Step 2: Download a tiny GGUF model (SmolLM2 360M or Qwen 0.5B)", SCREEN_W // 2, cy + 122, r.f_body, C_TEXT_SUB, align="center")
            elif snap["state"] == "loading":
                dots = "." * (int(now * 2.5) % 4)
                r.draw_text(f"Loading GGUF into RAM{dots}", SCREEN_W // 2, cy + 104, r.f_h2, C_GOLD, align="center")
                r.draw_text(snap["model_name"], SCREEN_W // 2, cy + 132, r.f_body, C_TEXT_SUB, align="center")
            elif snap["state"] == "ready":
                r.draw_text(f"Loaded: {snap['model_name']}", SCREEN_W // 2, cy + 88, r.f_bold, C_GREEN, align="center")
                r.draw_text("Press [A] to pick a Quick Prompt or type with OSK / USB Keyboard", SCREEN_W // 2, cy + 124, r.f_body, C_TEXT, align="center")
                r.draw_text("Use [L1 / R1] to switch AI Personas (Retro Guide, Storyteller, Coder...)", SCREEN_W // 2, cy + 150, r.f_small, C_TEXT_SUB, align="center")
                r.draw_text("Press [Y] anytime to switch or download tiny GGUF models", SCREEN_W // 2, cy + 174, r.f_small, C_TEXT_SUB, align="center")
            else:
                r.draw_text("No local GGUF model installed yet!", SCREEN_W // 2, cy + 96, r.f_h2, C_GOLD, align="center")
                r.draw_text("Press [Y] to open Model Manager & download SmolLM2-360M (~271 MB)", SCREEN_W // 2, cy + 128, r.f_body, C_TEXT, align="center")
                r.draw_text("Or drop any .gguf file into /mnt/mmc/MODELS/", SCREEN_W // 2, cy + 154, r.f_small, C_TEXT_SUB, align="center")
            return

        # Pre-measure all bubbles for accurate smooth bottom-anchored scrolling
        laid_out = []
        total_h = 10
        for m in msgs:
            is_user = m["role"] == "user"
            wrapped = r.wrap_text(r.f_body, m["content"], max_bub_w - 24)
            max_lw = 0
            for ln in wrapped:
                lw, _ = r.measure_text(r.f_body, ln)
                if lw > max_lw:
                    max_lw = lw
            bw = max(130, min(max_bub_w, max_lw + 26))
            bh = 24 + len(wrapped) * line_h + 10
            laid_out.append((m, is_user, wrapped, bw, bh, total_h))
            total_h += bh + 10

        max_scroll = max(0, total_h - chat_h)
        if app.auto_scroll:
            app.chat_scroll = max_scroll
        else:
            app.chat_scroll = max(0, min(max_scroll, app.chat_scroll))
        app.chat_max_scroll = max_scroll

        r.set_clip(0, chat_top, SCREEN_W, chat_h)
        for m, is_user, wrapped, bw, bh, y_off in laid_out:
            by = chat_top + y_off - int(app.chat_scroll)
            if by + bh < chat_top or by > chat_top + chat_h:
                continue
            bx = (SCREEN_W - pad_x - bw) if is_user else pad_x
            bg = C_USER_BUB if is_user else C_AI_BUB
            border = C_BLUE if is_user else (C_ACCENT if m.get("streaming") else C_BORDER)

            r.fill_rect(bx, by, bw, bh, bg)
            r.fill_rect(bx, by, 4 if not is_user else 0, bh, C_ACCENT)
            r.draw_rect(bx, by, bw, bh, border, 1)

            lbl = "YOU" if is_user else (snap["model_name"] or "POCKET AI")
            meta_tps = m.get("tps", 0.0)
            if not is_user and meta_tps > 0.05:
                lbl = f"{lbl}  •  {meta_tps:.1f} tok/s"
            r.draw_text(lbl, bx + 12, by + 5, r.f_micro, C_BLUE if is_user else C_ACCENT, max_w=bw - 24)

            ly = by + 22
            for ln in wrapped:
                if ln:
                    r.draw_text(ln, bx + 12, ly, r.f_body, C_TEXT)
                ly += line_h

        # Slim scroll indicator on right edge
        if max_scroll > 0:
            bar_h = max(24, int((chat_h / float(total_h)) * (chat_h - 12)))
            bar_y = chat_top + 6 + int((app.chat_scroll / float(max_scroll)) * (chat_h - 12 - bar_h))
            r.fill_rect(SCREEN_W - 5, bar_y, 3, bar_h, C_ACCENT)
        r.set_clip(None)

    def _draw_compose_modal(self, app, now: float):
        r = app.gfx
        r.fill_rect(0, 48, SCREEN_W, SCREEN_H - 84, (6, 10, 18, 225))
        mx, my, mw, mh = 18, 56, SCREEN_W - 36, 382
        r.fill_rect(mx, my, mw, mh, C_SURFACE)
        r.draw_rect(mx, my, mw, mh, C_ACCENT, 2)

        # Prompt input box
        r.draw_text("ASK POCKET AI  (Quick Prompt, On-Screen Keyboard, or USB Keyboard)", mx + 14, my + 8, r.f_micro, C_ACCENT)
        r.fill_rect(mx + 14, my + 26, mw - 28, 34, C_BG)
        r.draw_rect(mx + 14, my + 26, mw - 28, 34, C_GOLD if not app.osk_in_quick else C_BORDER, 1)
        cur = "_" if int(now * 2.5) % 2 == 0 else " "
        disp = (app.input_text + cur) if app.input_text else ("Type a message or pick a Quick Prompt below..." + cur)
        r.draw_text(disp, mx + 22, my + 34, r.f_body, C_TEXT if app.input_text else C_TEXT_DIM, max_w=mw - 44)

        # Quick Prompt Carousel Row (instant 1-tap prompts for gamepad!)
        qy = my + 68
        r.draw_text("QUICK PROMPTS  (D-Pad Left/Right, [A] to Send Immediately):", mx + 14, qy, r.f_micro, C_VIOLET)
        qp_txt = QUICK_PROMPTS[app.quick_idx]
        q_sel = app.osk_in_quick
        r.fill_rect(mx + 14, qy + 16, mw - 28, 32, C_SURFACE_HI if q_sel else C_BG)
        r.draw_rect(mx + 14, qy + 16, mw - 28, 32, C_VIOLET if q_sel else C_BORDER, 2 if q_sel else 1)
        r.draw_text(f"<  {app.quick_idx + 1}/{len(QUICK_PROMPTS)}  >   {qp_txt}", mx + 24, qy + 24, r.f_bold if q_sel else r.f_body, C_TEXT, max_w=mw - 48)

        # Compact 5-row QWERTY OSK
        ky0 = my + 128
        row_h = 42
        for r_idx, row in enumerate(OSK_ROWS):
            cols = len(row)
            gap = 5
            kw = (mw - 28 - (cols - 1) * gap) // cols
            for c_idx, ch in enumerate(row):
                kx = mx + 14 + c_idx * (kw + gap)
                ky = ky0 + r_idx * (row_h + 6)
                is_sel = (not app.osk_in_quick) and (r_idx == app.osk_row and c_idx == app.osk_col)
                bg = (22, 92, 82) if ch == "SEND" else (C_SURFACE_HI if is_sel else C_BG)
                if is_sel and ch == "SEND":
                    bg = (24, 136, 114)
                r.fill_rect(kx, ky, kw, row_h, bg)
                r.draw_rect(kx, ky, kw, row_h, C_GOLD if is_sel else C_BORDER, 2 if is_sel else 1)
                r.draw_text(ch, kx + kw // 2, ky + 13, r.f_bold, C_TEXT if (is_sel or ch == "SEND") else C_TEXT_SUB, align="center")

    def _draw_models_view(self, app, snap: dict, dl: dict):
        r = app.gfx
        r.draw_text("TINY OFFLINE MODELS  (1 GB RAM SAFE • GGUF)", 18, 56, r.f_bold, C_ACCENT)

        # Engine status banner
        has_eng = app.models.has_engine()
        r.fill_rect(18, 78, SCREEN_W - 36, 30, (16, 44, 38) if has_eng else (58, 28, 24))
        r.draw_rect(18, 78, SCREEN_W - 36, 30, C_GREEN if has_eng else C_GOLD, 1)
        eng_txt = (
            "llama.cpp ARM64 Engine: INSTALLED (4-Thread Cortex-A53 NEON)"
            if has_eng
            else "llama.cpp ARM64 Engine: NOT INSTALLED — Press [SELECT] to Auto-Download (~19 MB)"
        )
        r.draw_text(eng_txt, 28, 86, r.f_micro, C_GREEN if has_eng else C_GOLD, max_w=SCREEN_W - 56)

        # Download progress bar if active or error
        list_y0 = 116
        if dl["active"] or dl["error"]:
            r.fill_rect(18, 114, SCREEN_W - 36, 36, C_SURFACE)
            r.draw_rect(18, 114, SCREEN_W - 36, 36, C_RED if dl["error"] else C_ACCENT, 1)
            if dl["active"]:
                msg = f"Downloading {dl['label']}: {dl['done_mb']:.1f} / {dl['total_mb']:.1f} MB ({dl['pct']:.0f}%) • {dl['speed']:.1f} MB/s"
                r.draw_text(msg, 28, 119, r.f_micro, C_TEXT, max_w=SCREEN_W - 56)
                r.fill_rect(28, 136, SCREEN_W - 56, 8, C_BG)
                fill_w = int((SCREEN_W - 56) * (dl["pct"] / 100.0))
                r.fill_rect(28, 136, fill_w, 8, C_ACCENT)
            else:
                r.draw_text(f"Download notice: {dl['error']}", 28, 125, r.f_micro, C_RED, max_w=SCREEN_W - 56)
            list_y0 = 158

        # Model list
        items = app.model_items
        row_h = 52
        vis = 5 if list_y0 > 130 else 6
        scroll = max(0, app.model_sel - vis + 1)

        for idx, m in enumerate(items):
            if idx < scroll or idx >= scroll + vis:
                continue
            y = list_y0 + (idx - scroll) * (row_h + 6)
            is_sel = idx == app.model_sel
            is_loaded = (m["id"] == snap["model_id"]) and snap["state"] in ("ready", "loading", "generating")

            r.fill_rect(18, y, SCREEN_W - 36, row_h, C_SURFACE_HI if is_sel else C_SURFACE)
            r.draw_rect(18, y, SCREEN_W - 36, row_h, C_GOLD if is_sel else (C_GREEN if is_loaded else C_BORDER), 2 if is_sel else 1)

            r.draw_text(f"{m['name']}  ({m['quant']})", 30, y + 7, r.f_bold, C_TEXT, max_w=410)
            r.draw_text(f"{m['ram_note']}  •  {m['desc']}", 30, y + 27, r.f_small, C_TEXT_SUB, max_w=450)

            # Right status pill
            if is_loaded:
                badge, bcol = "LOADED", C_GREEN
            elif m["installed"]:
                badge, bcol = f"READY ({m.get('actual_mb', m['size_mb']):.0f}M)", C_ACCENT
            else:
                badge, bcol = f"GET ({m['size_mb']}M)", C_GOLD
            r.draw_text(badge, SCREEN_W - 30, y + 18, r.f_micro, bcol, align="right")

    def _draw_footer(self, app, snap: dict, dl: dict):
        r = app.gfx
        r.fill_rect(0, SCREEN_H - 36, SCREEN_W, 36, C_FOOTER)
        r.fill_rect(0, SCREEN_H - 36, SCREEN_W, 1, C_BORDER)

        if app.view == "chat":
            if snap["state"] == "generating":
                leg = "[B] Stop Generating   •   [Up/Dn] Scroll   •   Streaming live offline from Cortex-A53..."
            else:
                leg = "[A] Ask / Type   [Up/Dn] Scroll   [L1/R1] Persona   [Y] Models   [X] Clear Chat   [B] Exit"
        elif app.view == "compose":
            leg = "[D-Pad] Move   [A] Type / Send Quick Prompt   [Y] Bksp   [X] Clear   [START] Send   [B] Back"
        else:
            if dl["active"]:
                leg = "[B] Pause / Cancel Download   •   Model downloads are resumable!"
            else:
                leg = "[Up/Dn] Select   [A] Load / Download Model   [X] Delete Model   [SEL] Get Engine   [B] Back"
        r.draw_text(leg, SCREEN_W // 2, SCREEN_H - 24, r.f_micro, C_TEXT_SUB, align="center")

    def _draw_toast(self, app, now: float):
        if not app.toast_msg or now >= app.toast_until:
            return
        r = app.gfx
        tw, _ = r.measure_text(r.f_bold, app.toast_msg)
        pw = min(SCREEN_W - 36, max(170, tw + 32))
        px = (SCREEN_W - pw) // 2
        py = 56
        r.fill_rect(px, py, pw, 28, (12, 24, 42, 240))
        r.draw_rect(px, py, pw, 28, C_GOLD, 1)
        r.draw_text(app.toast_msg, SCREEN_W // 2, py + 6, r.f_bold, C_GOLD, align="center")
