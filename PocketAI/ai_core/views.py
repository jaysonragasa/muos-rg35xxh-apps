#!/usr/bin/env python3
"""Pocket AI Views: Chat Stream, Quick Prompt + OSK Composer, Offline/Online Model Manager & Config Modal."""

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
    CFG_OSK_LOWER,
    CFG_OSK_UPPER,
    OSK_ROWS,
    PERSONAS,
    QUICK_PROMPTS,
    SCREEN_H,
    SCREEN_W,
)

BADGE_COLORS = {
    "PC FREE": C_GREEN,
    "FREE LAN": C_GREEN,
    "GEMINI": C_BLUE,
    "GROQ": C_GOLD,
    "ROUTER": C_VIOLET,
    "DEEP": (96, 165, 250),
    "OPENAI": C_ACCENT,
    "LAN": C_BLUE,
    "CUSTOM": C_VIOLET,
}


class PocketViews:
    """Renders all Pocket AI views cleanly within 640x480."""

    def render(self, app):
        r = app.gfx
        now = time.time()
        snap = app.engine.snapshot()
        dl = app.models.download_snapshot()
        probe = app.online.probe_snapshot()

        r.clear(C_BG)
        self._draw_header(app, snap)

        if app.view == "chat":
            self._draw_chat_view(app, snap, now)
        elif app.view == "compose":
            self._draw_chat_view(app, snap, now)
            self._draw_compose_modal(app, now)
        elif app.view == "models":
            self._draw_models_view(app, snap, dl, probe)
        elif app.view == "online_cfg":
            self._draw_models_view(app, snap, dl, probe)
            self._draw_online_cfg_modal(app, now)

        self._draw_footer(app, snap, dl, probe)
        self._draw_toast(app, now)
        r.present()

    def _draw_header(self, app, snap: dict):
        r = app.gfx
        r.fill_rect(0, 0, SCREEN_W, 48, C_HEADER)
        r.fill_rect(0, 47, SCREEN_W, 1, C_BORDER)

        st = snap["state"]
        is_online = snap.get("mode") == "online"
        dot_col = (
            (C_BLUE if is_online else C_GREEN) if st == "ready"
            else (C_ACCENT if st == "generating"
                  else (C_GOLD if st == "loading"
                        else (C_RED if st == "error" else C_TEXT_DIM)))
        )
        r.fill_rect(14, 15, 8, 8, dot_col)
        r.draw_text("POCKET AI", 28, 8, r.f_h1, C_TEXT)

        sub = snap["status_msg"] if snap["status_msg"] else "Offline + Online LLM"
        sub_col = (C_BLUE if is_online else C_ACCENT) if st in ("ready", "generating") else C_TEXT_SUB
        r.draw_text(sub, 28, 29, r.f_micro, sub_col, max_w=310)

        # Active Persona Pill
        _, p_name, _ = PERSONAS[app.persona_idx]
        pw, _ = r.measure_text(r.f_micro, p_name)
        px = 348
        r.fill_rect(px, 11, pw + 18, 24, (32, 26, 62))
        r.draw_rect(px, 11, pw + 18, 24, C_VIOLET, 1)
        r.draw_text(p_name, px + 9, 16, r.f_micro, C_VIOLET)

        # Right telemetry: Mode / tok/s + Free RAM + H700 Temp
        mode_tag = "ONLINE" if is_online else "OFFLINE"
        if snap["tok_per_sec"] > 0.05:
            top_txt = f"{mode_tag} • {snap['tok_per_sec']:.1f} t/s"
            top_col = C_BLUE if is_online else C_GREEN
        else:
            top_txt = mode_tag
            top_col = C_BLUE if is_online else C_TEXT_DIM
        r.draw_text(top_txt, SCREEN_W - 14, 9, r.f_micro, top_col, align="right")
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

        msgs = list(app.messages)
        if snap["state"] == "generating":
            cursor = " _" if int(now * 3.0) % 2 == 0 else ""
            wait_txt = f"Asking {snap['provider']}..." if snap["mode"] == "online" else "Thinking..."
            body = (snap["stream_text"] + cursor) if snap["stream_text"] else wait_txt
            msgs.append({
                "role": "assistant",
                "content": body,
                "streaming": True,
                "model": snap["model_name"],
                "mode": snap["mode"],
            })

        if not msgs:
            is_online = snap.get("mode") == "online"
            cx, cy, cw, ch = 42, 92, SCREEN_W - 84, 272
            r.fill_rect(cx, cy, cw, ch, C_SURFACE)
            r.draw_rect(
                cx, cy, cw, ch,
                (C_BLUE if is_online else C_ACCENT) if snap["state"] == "ready" else C_BORDER,
                2,
            )
            r.draw_text("OFFLINE + ONLINE POCKET AI", SCREEN_W // 2, cy + 20, r.f_h1, C_BLUE if is_online else C_ACCENT, align="center")
            r.draw_text("Local ARM64 llama.cpp  •  Cloud APIs (Gemini/Groq/OpenRouter)  •  PC LAN", SCREEN_W // 2, cy + 46, r.f_small, C_TEXT_SUB, align="center")

            if snap["state"] == "loading":
                dots = "." * (int(now * 2.5) % 4)
                r.draw_text(f"Loading GGUF into RAM{dots}", SCREEN_W // 2, cy + 104, r.f_h2, C_GOLD, align="center")
                r.draw_text(snap["model_name"], SCREEN_W // 2, cy + 132, r.f_body, C_TEXT_SUB, align="center")
            elif snap["state"] == "ready":
                mode_lbl = "ONLINE" if is_online else "OFFLINE"
                r.draw_text(f"Active ({mode_lbl}): {snap['model_name']}", SCREEN_W // 2, cy + 88, r.f_bold, C_BLUE if is_online else C_GREEN, align="center")
                r.draw_text("Press [A] for Quick Prompts, On-Screen Keyboard, or USB Keyboard", SCREEN_W // 2, cy + 124, r.f_body, C_TEXT, align="center")
                r.draw_text("Press [Y] to switch between Offline GGUF & Online Cloud / LAN models", SCREEN_W // 2, cy + 150, r.f_small, C_TEXT_SUB, align="center")
                r.draw_text("Use [L1 / R1] to cycle AI Personas (Assistant, Retro Guide, Coder...)", SCREEN_W // 2, cy + 174, r.f_small, C_TEXT_SUB, align="center")
                r.draw_text("Switching to an Online model automatically frees local RAM & battery!", SCREEN_W // 2, cy + 206, r.f_micro, C_ACCENT, align="center")
            else:
                r.draw_text("Choose an Offline GGUF or Online Cloud / LAN Model!", SCREEN_W // 2, cy + 96, r.f_h2, C_GOLD, align="center")
                r.draw_text("Press [Y] -> [R1] for Online models (Gemini, Groq, OpenRouter, Ollama LAN)", SCREEN_W // 2, cy + 130, r.f_body, C_TEXT, align="center")
                r.draw_text("Or press [Y] -> [L1] for 100% Offline tiny GGUF models", SCREEN_W // 2, cy + 158, r.f_small, C_TEXT_SUB, align="center")
            return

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
            lbl = "YOU" if is_user else f"{m.get('model') or snap['model_name'] or 'POCKET AI'}  •  {'ONLINE' if m.get('mode') == 'online' else 'OFFLINE'}"
            if (not is_user) and m.get("tps", 0.0) > 0.05:
                lbl += f"  •  {m['tps']:.1f} t/s"
            lbl_w, _ = r.measure_text(r.f_micro, lbl)
            bw = max(140, min(max_bub_w, max(max_lw, lbl_w) + 28))
            bh = 24 + len(wrapped) * line_h + 10
            laid_out.append((m, is_user, wrapped, bw, bh, total_h, lbl))
            total_h += bh + 10

        max_scroll = max(0, total_h - chat_h)
        if app.auto_scroll:
            app.chat_scroll = max_scroll
        else:
            app.chat_scroll = max(0, min(max_scroll, app.chat_scroll))
        app.chat_max_scroll = max_scroll

        r.set_clip(0, chat_top, SCREEN_W, chat_h)
        for m, is_user, wrapped, bw, bh, y_off, lbl in laid_out:
            by = chat_top + y_off - int(app.chat_scroll)
            if by + bh < chat_top or by > chat_top + chat_h:
                continue
            is_msg_online = (m.get("mode") == "online")
            ai_accent = C_RED if m.get("is_error") else (C_VIOLET if is_msg_online else C_ACCENT)
            bx = (SCREEN_W - pad_x - bw) if is_user else pad_x
            bg = C_USER_BUB if is_user else C_AI_BUB
            border = C_BLUE if is_user else (ai_accent if m.get("streaming") else C_BORDER)

            r.fill_rect(bx, by, bw, bh, bg)
            if not is_user:
                r.fill_rect(bx, by, 4, bh, ai_accent)
            r.draw_rect(bx, by, bw, bh, border, 1)

            r.draw_text(lbl, bx + 12, by + 5, r.f_micro, C_BLUE if is_user else ai_accent, max_w=bw - 24)

            ly = by + 22
            for ln in wrapped:
                if ln:
                    r.draw_text(ln, bx + 12, ly, r.f_body, C_TEXT)
                ly += line_h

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

        r.draw_text("ASK POCKET AI  (Quick Prompt, On-Screen Keyboard, or USB Keyboard)", mx + 14, my + 8, r.f_micro, C_ACCENT)
        r.fill_rect(mx + 14, my + 26, mw - 28, 34, C_BG)
        r.draw_rect(mx + 14, my + 26, mw - 28, 34, C_GOLD if not app.osk_in_quick else C_BORDER, 1)
        cur = "_" if int(now * 2.5) % 2 == 0 else " "
        tail = app.input_text[-62:] if len(app.input_text) > 62 else app.input_text
        disp = (tail + cur) if app.input_text else ("Type a message or pick a Quick Prompt below..." + cur)
        r.draw_text(disp, mx + 22, my + 34, r.f_body, C_TEXT if app.input_text else C_TEXT_DIM, max_w=mw - 44)

        qy = my + 68
        r.draw_text("QUICK PROMPTS  (D-Pad Left/Right, [A] to Send Immediately):", mx + 14, qy, r.f_micro, C_VIOLET)
        qp_txt = QUICK_PROMPTS[app.quick_idx]
        q_sel = app.osk_in_quick
        r.fill_rect(mx + 14, qy + 16, mw - 28, 32, C_SURFACE_HI if q_sel else C_BG)
        r.draw_rect(mx + 14, qy + 16, mw - 28, 32, C_VIOLET if q_sel else C_BORDER, 2 if q_sel else 1)
        r.draw_text(f"<  {app.quick_idx + 1}/{len(QUICK_PROMPTS)}  >   {qp_txt}", mx + 24, qy + 24, r.f_bold if q_sel else r.f_body, C_TEXT, max_w=mw - 48)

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

    def _draw_models_view(self, app, snap: dict, dl: dict, probe: dict):
        r = app.gfx

        # 2-Tab Segmented Switcher: OFFLINE GGUF | ONLINE CLOUD & LAN
        tab_y, tab_h = 54, 30
        tab_w = (SCREEN_W - 44) // 2
        t0_act = app.models_tab == 0
        t1_act = app.models_tab == 1

        r.fill_rect(18, tab_y, tab_w, tab_h, (18, 54, 58) if t0_act else C_SURFACE)
        r.draw_rect(18, tab_y, tab_w, tab_h, C_ACCENT if t0_act else C_BORDER, 2 if t0_act else 1)
        r.draw_text(
            f"[L1]  OFFLINE GGUF ({len(app.model_items)})",
            18 + tab_w // 2, tab_y + 8, r.f_bold if t0_act else r.f_small,
            C_ACCENT if t0_act else C_TEXT_SUB, align="center",
        )

        tx2 = 26 + tab_w
        r.fill_rect(tx2, tab_y, tab_w, tab_h, (24, 42, 78) if t1_act else C_SURFACE)
        r.draw_rect(tx2, tab_y, tab_w, tab_h, C_BLUE if t1_act else C_BORDER, 2 if t1_act else 1)
        r.draw_text(
            f"[R1]  ONLINE CLOUD & LAN ({len(app.online_items)})",
            tx2 + tab_w // 2, tab_y + 8, r.f_bold if t1_act else r.f_small,
            C_BLUE if t1_act else C_TEXT_SUB, align="center",
        )

        if t0_act:
            self._draw_offline_tab(app, snap, dl)
        else:
            self._draw_online_tab(app, snap, probe)

    def _draw_offline_tab(self, app, snap: dict, dl: dict):
        r = app.gfx
        has_eng = app.models.has_engine()
        r.fill_rect(18, 90, SCREEN_W - 36, 28, (16, 44, 38) if has_eng else (58, 28, 24))
        r.draw_rect(18, 90, SCREEN_W - 36, 28, C_GREEN if has_eng else C_GOLD, 1)
        eng_txt = (
            "llama.cpp ARM64 Engine: INSTALLED (3-Thread Cortex-A53 NEON • 100% Offline)"
            if has_eng
            else "llama.cpp ARM64 Engine: NOT INSTALLED — Press [SELECT] to Auto-Download"
        )
        r.draw_text(eng_txt, 28, 98, r.f_micro, C_GREEN if has_eng else C_GOLD, max_w=SCREEN_W - 56)

        list_y0 = 124
        if dl["active"] or dl["error"]:
            r.fill_rect(18, 122, SCREEN_W - 36, 36, C_SURFACE)
            r.draw_rect(18, 122, SCREEN_W - 36, 36, C_RED if dl["error"] else C_ACCENT, 1)
            if dl["active"]:
                msg = f"Downloading {dl['label']}: {dl['done_mb']:.1f} / {dl['total_mb']:.1f} MB ({dl['pct']:.0f}%) • {dl['speed']:.1f} MB/s"
                r.draw_text(msg, 28, 127, r.f_micro, C_TEXT, max_w=SCREEN_W - 56)
                r.fill_rect(28, 144, SCREEN_W - 56, 8, C_BG)
                fill_w = int((SCREEN_W - 56) * (dl["pct"] / 100.0))
                r.fill_rect(28, 144, fill_w, 8, C_ACCENT)
            else:
                r.draw_text(f"Download notice: {dl['error']}", 28, 133, r.f_micro, C_RED, max_w=SCREEN_W - 56)
            list_y0 = 164

        items = app.model_items
        row_h = 54
        vis = 4 if list_y0 > 140 else 5
        scroll = max(0, app.model_sel - vis + 1)

        for idx, m in enumerate(items):
            if idx < scroll or idx >= scroll + vis:
                continue
            y = list_y0 + (idx - scroll) * (row_h + 6)
            is_sel = idx == app.model_sel
            is_loaded = (m["id"] == snap["model_id"]) and snap["state"] in ("ready", "loading", "generating")

            r.fill_rect(18, y, SCREEN_W - 36, row_h, C_SURFACE_HI if is_sel else C_SURFACE)
            r.draw_rect(18, y, SCREEN_W - 36, row_h, C_GOLD if is_sel else (C_GREEN if is_loaded else C_BORDER), 2 if is_sel else 1)

            r.draw_text(f"{m['name']}  ({m['quant']})", 30, y + 8, r.f_bold, C_TEXT, max_w=420)
            r.draw_text(f"{m['ram_note']}  •  {m['desc']}", 30, y + 29, r.f_small, C_TEXT_SUB, max_w=460)

            if is_loaded:
                badge, bcol = "ACTIVE", C_GREEN
            elif m["installed"]:
                badge, bcol = f"READY ({m.get('actual_mb', m['size_mb']):.0f}M)", C_ACCENT
            else:
                badge, bcol = f"GET ({m['size_mb']}M)", C_GOLD
            r.draw_text(badge, SCREEN_W - 30, y + 19, r.f_micro, bcol, align="right")

    def _draw_online_tab(self, app, snap: dict, probe: dict):
        r = app.gfx
        if probe["active"] or probe["msg"]:
            b_bg = (16, 44, 38) if probe["ok"] else ((22, 34, 62) if probe["active"] else (58, 28, 24))
            b_col = C_GREEN if probe["ok"] else (C_BLUE if probe["active"] else C_GOLD)
            b_txt = probe["msg"]
        else:
            b_bg = (16, 42, 46)
            b_col = C_GREEN
            b_txt = "Home PC Ollama/LM Studio: Zero Key!  •  [SEL] Auto-Scan Wi-Fi  •  [X] Edit IP/Key"

        r.fill_rect(18, 90, SCREEN_W - 36, 28, b_bg)
        r.draw_rect(18, 90, SCREEN_W - 36, 28, b_col, 1)
        r.draw_text(b_txt, 28, 98, r.f_micro, b_col, max_w=SCREEN_W - 56)

        items = app.online_items
        list_y0 = 124
        row_h = 54
        vis = 5
        scroll = max(0, app.online_sel - vis + 1)

        for idx, m in enumerate(items):
            if idx < scroll or idx >= scroll + vis:
                continue
            y = list_y0 + (idx - scroll) * (row_h + 6)
            is_sel = idx == app.online_sel
            is_loaded = (m["id"] == snap["model_id"]) and snap["state"] in ("ready", "generating")

            r.fill_rect(18, y, SCREEN_W - 36, row_h, C_SURFACE_HI if is_sel else C_SURFACE)
            r.draw_rect(18, y, SCREEN_W - 36, row_h, C_GOLD if is_sel else (C_BLUE if is_loaded else C_BORDER), 2 if is_sel else 1)

            # Provider pill on left
            pb = m.get("badge", "API")
            pcol = BADGE_COLORS.get(pb, C_BLUE)
            pw, _ = r.measure_text(r.f_micro, pb)
            pill_w = pw + 12
            r.fill_rect(28, y + 8, pill_w, 18, (18, 26, 44))
            r.draw_rect(28, y + 8, pill_w, 18, pcol, 1)
            r.draw_text(pb, 28 + pill_w // 2, y + 11, r.f_micro, pcol, align="center")

            r.draw_text(m["name"], 36 + pill_w, y + 8, r.f_bold, C_TEXT, max_w=370)
            r.draw_text(f"{m['ram_note']}  •  {m['desc']}", 28, y + 30, r.f_small, C_TEXT_SUB, max_w=475)

            # Right status pill
            if is_loaded:
                st_txt, st_col = "ACTIVE", C_GREEN
            elif m.get("badge") == "PC FREE":
                st_txt, st_col = "PC READY", C_GREEN
            elif m.get("is_lan"):
                st_txt, st_col = "LAN", C_BLUE
            elif not m.get("requires_key"):
                st_txt, st_col = "FREE READY", C_GREEN
            elif m.get("configured"):
                st_txt, st_col = "KEY READY", C_ACCENT
            else:
                st_txt, st_col = "SET KEY [X]", C_GOLD
            r.draw_text(st_txt, SCREEN_W - 30, y + 19, r.f_micro, st_col, align="right")

    def _draw_online_cfg_modal(self, app, now: float):
        r = app.gfx
        item = app.cfg_item
        if not item:
            return
        r.fill_rect(0, 48, SCREEN_W, SCREEN_H - 84, (6, 10, 18, 232))
        mx, my, mw, mh = 18, 54, SCREEN_W - 36, 386
        r.fill_rect(mx, my, mw, mh, C_SURFACE)
        r.draw_rect(mx, my, mw, mh, C_BLUE, 2)

        r.draw_text(
            f"CONFIGURE: {item['name']}   ([L1/R1] Switch Field • USB Keyboard Supported)",
            mx + 14, my + 8, r.f_micro, C_BLUE, max_w=mw - 28,
        )

        cur = "_" if int(now * 2.5) % 2 == 0 else " "
        f0_lbl = "LAN SERVER URL (e.g. http://192.168.1.50:11434)" if item.get("is_lan") else f"{item['provider'].upper()} API KEY (saved locally only)"
        f1_lbl = "MODEL ID (e.g. gemini-2.5-flash, llama3.2, openrouter/free)"

        # Field 0
        f0_act = app.cfg_field == 0
        r.draw_text(f0_lbl, mx + 14, my + 24, r.f_micro, C_GOLD if f0_act else C_TEXT_SUB)
        r.fill_rect(mx + 14, my + 38, mw - 28, 28, C_BG)
        r.draw_rect(mx + 14, my + 38, mw - 28, 28, C_GOLD if f0_act else C_BORDER, 2 if f0_act else 1)
        val0 = app.cfg_val0
        disp0 = (val0[-56:] + (cur if f0_act else "")) if val0 else (("(empty — type or paste via online_providers.json)" + cur) if f0_act else "(empty)")
        r.draw_text(disp0, mx + 22, my + 44, r.f_small, C_TEXT if val0 else C_TEXT_DIM, max_w=mw - 44)

        # Field 1
        f1_act = app.cfg_field == 1
        r.draw_text(f1_lbl, mx + 14, my + 70, r.f_micro, C_GOLD if f1_act else C_TEXT_SUB)
        r.fill_rect(mx + 14, my + 84, mw - 28, 28, C_BG)
        r.draw_rect(mx + 14, my + 84, mw - 28, 28, C_GOLD if f1_act else C_BORDER, 2 if f1_act else 1)
        val1 = app.cfg_val1
        disp1 = (val1[-56:] + (cur if f1_act else "")) if val1 else ("(model id)" + (cur if f1_act else ""))
        r.draw_text(disp1, mx + 22, my + 90, r.f_small, C_TEXT if val1 else C_TEXT_DIM, max_w=mw - 44)

        # 5-row Config OSK (with SHIFT uppercase/symbols)
        rows = CFG_OSK_UPPER if app.cfg_shift else CFG_OSK_LOWER
        ky0 = my + 120
        row_h = 40
        for r_idx, row in enumerate(rows):
            cols = len(row)
            gap = 4
            kw = (mw - 28 - (cols - 1) * gap) // cols
            for c_idx, ch in enumerate(row):
                kx = mx + 14 + c_idx * (kw + gap)
                ky = ky0 + r_idx * (row_h + 5)
                is_sel = (r_idx == app.cfg_osk_row and c_idx == app.cfg_osk_col)
                bg = (22, 92, 82) if ch == "SAVE" else (C_SURFACE_HI if is_sel else C_BG)
                if is_sel and ch == "SAVE":
                    bg = (24, 136, 114)
                r.fill_rect(kx, ky, kw, row_h, bg)
                r.draw_rect(kx, ky, kw, row_h, C_GOLD if is_sel else C_BORDER, 2 if is_sel else 1)
                r.draw_text(ch, kx + kw // 2, ky + 12, r.f_bold, C_TEXT if (is_sel or ch == "SAVE") else C_TEXT_SUB, align="center")

        r.draw_text(
            "Tip: Long API keys can also be pasted directly into Pocket AI/online_providers.json on SD card!",
            mx + mw // 2, my + 354, r.f_micro, C_TEXT_SUB, align="center",
        )

    def _draw_footer(self, app, snap: dict, dl: dict, probe: dict):
        r = app.gfx
        r.fill_rect(0, SCREEN_H - 36, SCREEN_W, 36, C_FOOTER)
        r.fill_rect(0, SCREEN_H - 36, SCREEN_W, 1, C_BORDER)

        if app.view == "chat":
            if snap["state"] == "generating":
                src = snap["provider"] if snap["mode"] == "online" else "Cortex-A53"
                leg = f"[B] Stop Generating   •   [Up/Dn] Scroll   •   Streaming live from {src}..."
            else:
                leg = "[A] Ask / Type   [Up/Dn] Scroll   [L1/R1] Persona   [Y] Models (Offline/Online)   [X] Clear   [B] Exit"
        elif app.view == "compose":
            leg = "[D-Pad] Move   [A] Type / Send Quick Prompt   [Y] Bksp   [X] Clear   [START] Send   [B] Back"
        elif app.view == "online_cfg":
            leg = "[L1/R1] Field   [A] Type/Save   [Y] Bksp   [X] Shift   [START] Save & Use   [B] Cancel"
        else:
            if app.models_tab == 0:
                if dl["active"]:
                    leg = "[B] Pause / Cancel Download   •   Model downloads are resumable!"
                else:
                    leg = "[L1/R1] Tab   [A] Load / Download   [X] Delete   [SEL] Get Engine   [B] Back"
            else:
                if probe["active"]:
                    leg = "Testing endpoint / discovering LAN models..."
                else:
                    leg = "[L1/R1] Tab   [A] Switch Model   [X] Configure Key/IP   [SEL] Test / Scan LAN   [B] Back"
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
