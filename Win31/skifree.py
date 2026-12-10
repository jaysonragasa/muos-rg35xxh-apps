#!/usr/bin/env python3
"""
Microsoft SkiFree (SKI.EXE) — Authentic 1991 Windows 3.1 Game Clone.
Runs as a real multi-launchable Win31App inside Win31Kernel!
Features:
  - Pixel-art Skier (7 steering angles, Jump, Mid-Air Tricks, Crash)
  - Pine trees, tall evergreens, dead trees (flammable if jumped!), rocks, stumps, moguls
  - Rainbow Jump Ramps (+Style & mid-air tricks), Walking Dog (yellow snow!), NPC Snowboarders
  - 3 Modes: FreeStyle, Slalom, Tree Slalom
  - The Abominable Snow Monster (Yeti!) at 2000m + classic F / R2 Fast Mode to outrun it!
"""

import math
import random

from gdi import (
    WIN_BLACK, WIN_WHITE, WIN_GRAY, WIN_DKGRAY, WIN_RED, WIN_GREEN,
    WIN_BLUE, WIN_NAVY, WIN_YELLOW, WIN_CYAN, WIN_MAROON,
)
from kernel import (
    Win31App, WS_DEFAULT, WM_COMMAND, WM_KEYDOWN, WM_LBUTTONDOWN,
    WM_MOUSEMOVE, WM_CLOSE,
)

# Pixel-art palette for SkiFree sprites
SKI_PAL = {
    "K": (0, 0, 0),
    "W": (255, 255, 255),
    "R": (220, 24, 24),
    "B": (32, 82, 220),
    "S": (255, 212, 174),  # Skin
    "G": (24, 136, 40),    # Pine green
    "D": (14, 92, 26),     # Dark pine
    "T": (132, 76, 36),    # Trunk brown
    "A": (128, 128, 128),  # Gray rock / Yeti fur
    "L": (188, 192, 198),  # Light gray fur
    "Y": (248, 220, 32),   # Yellow
    "O": (248, 132, 24),   # Orange
    "C": (48, 196, 232),   # Cyan
}

SPR_SKI_DOWN = [
    "....KKKK....",
    "...KSSSSK...",
    "...KSSSSK...",
    "..KRRRRRRK..",
    ".KRRRRRRRRK.",
    ".K.KBBBBK.K.",
    "K..KBBBBK..K",
    "...KBBBBK...",
    "...KK..KK...",
    "..KK....KK..",
    "..K......K..",
    "..K......K..",
]

SPR_SKI_LEFT = [
    "....KKKK....",
    "...KSSSSK...",
    "..KRRRRRRK..",
    ".KRRRRRRK...",
    "K.KBBBBK....",
    "..KBBBBK....",
    "..KK..KK....",
    ".KK...KK....",
    "KK...KK.....",
    "K....K......",
    "............",
    "............",
]

SPR_SKI_RIGHT = [r[::-1] for r in SPR_SKI_LEFT]

SPR_SKI_HARD_L = [
    "....KKKK....",
    "...KSSSSK...",
    "..KRRRRRK...",
    "..KRRRRRK...",
    "...KBBBBK...",
    "...KBBBBK...",
    "..KKKKKKK...",
    "KKKKKKKKKK..",
    "............",
    "............",
    "............",
    "............",
]

SPR_SKI_HARD_R = [r[::-1] for r in SPR_SKI_HARD_L]

SPR_SKI_JUMP = [
    "....KKKK....",
    "K..KSSSSK..K",
    ".KKRRRRRRKK.",
    "..KRRRRRRK..",
    "...KBBBBK...",
    "..KKBBBBKK..",
    ".KK......KK.",
    "KK........KK",
    "K..........K",
    "............",
    "............",
    "............",
]

SPR_SKI_TRICK = [
    "K..........K",
    ".KK.KKKK.KK.",
    "..KKSSSSKK..",
    "...KRRRRK...",
    "..KRRRRRRK..",
    "..KBBBBBBK..",
    "...KK..KK...",
    "..KK....KK..",
    "............",
    "............",
    "............",
    "............",
]

SPR_SKI_CRASH = [
    "............",
    "..K......K..",
    "...K.KK.K...",
    "....KSSK....",
    "..KKRRRRKK..",
    ".KRRBBBBK...",
    "K..KBBBBKK..",
    "...KK..KK.K.",
    ".KK......KK.",
    "............",
    "............",
    "............",
]

SPR_YETI_1 = [
    "K....KKKK....K",
    "KK..KAAAAK..KK",
    ".K.KARRRRAK.K.",
    ".KKKAAWWAAKKK.",
    "..KAAKKKKAAK..",
    "..KAAAAAAAAK..",
    "..KAALLLLAAK..",
    "..KAAAAAAAAK..",
    "...KAAKKAAK...",
    "...KAA..AAK...",
    "..KAA....AAK..",
    "..KK......KK..",
]

SPR_YETI_2 = [
    ".....KKKK.....",
    "....KAAAAK....",
    "..KKARRRRAKK..",
    ".KKKAAWWAAKKK.",
    "K.KAAKKKKAAK.K",
    "K.KAAAAAAAAK.K",
    "..KAALLLLAAK..",
    "..KAAAAAAAAK..",
    "...KAAKKAAK...",
    "..KAA....AAK..",
    "..KK......KK..",
    "..............",
]

SPR_YETI_EAT = [
    ".....KKKK.....",
    "....KAAAAK....",
    "...KARRRRAK...",
    "..KKARRRRAKK..",
    ".K.KARRRRAK.K.",
    ".K.KAAAAAAK.K.",
    "..KAAAAAAAAK..",
    "..KAALLLLAAK..",
    "...KAAKKAAK...",
    "...KAA..AAK...",
    "...KK....KK...",
    "..............",
]

SPR_TREE = [
    "......K......",
    ".....KGK.....",
    "....KGGDK....",
    "...KGGGDDK...",
    "....KGGDK....",
    "...KGGGDDK...",
    "..KGGGGGDDK..",
    ".KGGGGGGGDDK.",
    "..KGGGGGDDK..",
    ".KGGGGGGGDDK.",
    "KGGGGGGGGGDDK",
    "KKKKKKTKKKKKK",
    ".....KTTK....",
    ".....KTTK....",
]

SPR_DEAD_TREE = [
    ".....K..K....",
    "..K..KTK.....",
    "...K.KTK..K..",
    "....KKTKKK...",
    ".....KTTK....",
    "...KKKTTK....",
    ".....KTTKK...",
    ".....KTTK....",
    ".....KTTK....",
    "....KKTTKK...",
]

SPR_ROCK = [
    "...KKKKKK...",
    "..KLLLLAAK..",
    ".KLLAAAAAAK.",
    "KLLAAAAAAAAK",
    "KAAAAAAAAAAK",
    ".KKKKKKKKKK.",
]

SPR_STUMP = [
    "..KKKKKK..",
    ".KYYYYYYK.",
    ".KTTTTTTK.",
    "KTTTTTTTTK",
    "KKKKKKKKKK",
]

SPR_DOG = [
    "........KK..",
    ".K.....KTTK.",
    "..KKKKKTTTTK",
    "..KTTTTTTK..",
    "..KTTTTTTK..",
    "..KTK..KTK..",
]


class SkiFreeApp(Win31App):
    APP_NAME = "SkiFree"
    EXE_NAME = "SKI.EXE"
    ICON = "ski"

    def on_create(self, args=None):
        win = self.kernel.create_window(
            self.task, "SkiFree",
            x=96, y=28, w=456, h=356,
            style=WS_DEFAULT, icon="ski", min_w=260, min_h=200,
        )
        self.hwnd = win.hwnd
        win.menus = [
            ("Game", [
                ("new", "New Game   F2"),
                ("---", "---"),
                ("mode_free", "FreeStyle"),
                ("mode_slalom", "Slalom"),
                ("mode_tree", "Tree Slalom"),
                ("---", "---"),
                ("fast", "Toggle Fast Mode (F)"),
                ("yeti", "Summon Yeti!"),
                ("---", "---"),
                ("exit", "Exit"),
            ]),
            ("Help", [
                ("about", "SkiFree Controls"),
            ]),
        ]
        self.mode = "free"  # free | slalom | tree
        self.fast_toggle = False
        self.show_help_banner = 3.5
        self.mouse_steer_x = None
        self.mouse_steer_y = None
        self.dpad_steer = 0  # -2..+2
        self.reset_game()

    def reset_game(self):
        self.px = 0.0
        self.py = 0.0
        self.angle = 0        # -3=hard left, -2=left, -1=down-left, 0=down, 1=down-right, 2=right, 3=hard right
        self.speed = 0.0
        self.started = False
        self.elapsed = 0.0
        self.style = 0
        self.air_z = 0.0
        self.air_vz = 0.0
        self.trick_timer = 0.0
        self.crash_timer = 0.0
        self.eaten = False
        self.eat_timer = 0.0
        self.yeti_active = False
        self.yeti_x = 0.0
        self.yeti_y = 0.0
        self.yeti_anim = 0.0
        self.next_gen_y = 90.0
        self.next_gate_y = 180.0
        self.gate_side = 1
        self.gates_passed = 0
        self.gates_missed = 0
        self.tracks = []      # (wx, wy) ski trail points
        self.objs = []        # list of dicts: {type, x, y, vx, fire, hit}
        self._populate_to(700.0)

    def _populate_to(self, target_y: float):
        while self.next_gen_y < target_y:
            y = self.next_gen_y
            # Place a 2000m warning sign right around 1940m (1m = 6 world px -> 2000m = 12000px)
            if 11620 <= y <= 11660:
                self.objs.append({"type": "sign", "x": self.px + 60, "y": y, "vx": 0.0, "hit": False})

            density = 4 if self.mode == "tree" else (2 if self.mode == "slalom" else 3)
            for _ in range(density):
                ox = self.px + random.uniform(-440, 440)
                oy = y + random.uniform(-18, 18)
                # Keep starting chute clear
                if oy < 140 and abs(ox) < 75:
                    continue
                r = random.random()
                if self.mode == "tree":
                    kind = "tree" if r < 0.72 else ("dead" if r < 0.85 else ("ramp" if r < 0.93 else "rock"))
                else:
                    if r < 0.34:
                        kind = "tree"
                    elif r < 0.48:
                        kind = "dead"
                    elif r < 0.60:
                        kind = "rock"
                    elif r < 0.71:
                        kind = "stump"
                    elif r < 0.81:
                        kind = "mogul"
                    elif r < 0.90:
                        kind = "ramp"
                    elif r < 0.95:
                        kind = "dog"
                    else:
                        kind = "npc"
                vx = random.choice((-46.0, 46.0)) if kind == "dog" else (random.choice((-65.0, 65.0)) if kind == "npc" else 0.0)
                self.objs.append({"type": kind, "x": ox, "y": oy, "vx": vx, "fire": False, "hit": False, "pee": 0.0})

            if self.mode in ("slalom", "tree") and y >= self.next_gate_y:
                gx = self.px + self.gate_side * random.uniform(55, 115)
                self.objs.append({"type": "gate", "x": gx, "y": self.next_gate_y, "vx": 0.0, "side": self.gate_side, "passed": False, "hit": False})
                self.gate_side *= -1
                self.next_gate_y += 145.0

            self.next_gen_y += 38.0

    def _jump(self, power: float = 155.0):
        if self.eaten:
            self.reset_game()
            return
        if self.crash_timer > 0.0:
            self.crash_timer = 0.0
            self.angle = 0
            return
        if self.air_z <= 0.5:
            self.air_vz = power
            self.air_z = 1.0
            self.started = True
        else:
            # Mid-air style trick!
            if self.trick_timer <= 0.0:
                self.trick_timer = 0.32
                self.style += 50

    def on_message(self, hwnd: int, msg: int, wparam=0, lparam=None):
        if msg == WM_CLOSE:
            self.kernel.destroy_window(hwnd)
            return
        if msg == WM_COMMAND:
            if wparam == "new":
                self.reset_game()
            elif wparam == "mode_free":
                self.mode = "free"
                self.reset_game()
            elif wparam == "mode_slalom":
                self.mode = "slalom"
                self.reset_game()
            elif wparam == "mode_tree":
                self.mode = "tree"
                self.reset_game()
            elif wparam == "fast":
                self.fast_toggle = not self.fast_toggle
            elif wparam == "yeti":
                self.yeti_active = True
                self.yeti_x = self.px + 130
                self.yeti_y = self.py - 120
                self.started = True
            elif wparam == "about":
                self.show_help_banner = 5.0
            elif wparam == "exit":
                self.kernel.destroy_window(hwnd)
            return

        if msg == WM_MOUSEMOVE and lparam is not None:
            mx, my = lparam
            win = self.kernel.windows.get(self.hwnd)
            if win:
                cx, cy, cw, ch = win.client_rect()
                self.mouse_steer_x = mx - (cx + cw // 2)
                self.mouse_steer_y = my - (cy + int(ch * 0.34))
            return

        if msg == WM_LBUTTONDOWN:
            self._jump(150.0)
            return

        if msg == WM_KEYDOWN:
            if wparam == "LEFT":
                self.mouse_steer_x = None
                self.angle = max(-3, self.angle - 1)
                self.started = True
            elif wparam == "RIGHT":
                self.mouse_steer_x = None
                self.angle = min(3, self.angle + 1)
                self.started = True
            elif wparam == "DOWN":
                self.mouse_steer_x = None
                self.angle = 0
                self.started = True
            elif wparam == "UP":
                self.mouse_steer_x = None
                if not self.eaten and self.crash_timer <= 0.0:
                    self.py = max(0.0, self.py - 12.0)
            elif wparam in ("JUMP", "SPACE", "A", "Y"):
                self._jump(155.0)
            elif wparam in ("FAST", "F"):
                self.fast_toggle = not self.fast_toggle
            elif wparam == "F2":
                self.reset_game()

    def on_tick(self, dt: float):
        if self.show_help_banner > 0.0:
            self.show_help_banner = max(0.0, self.show_help_banner - dt)

        win = self.kernel.windows.get(self.hwnd)
        if not win or win.minimized:
            return
        # Only advance SkiFree actively when SkiFree is focused (classic Win 3.1 feel!)
        if self.kernel.active_hwnd != self.hwnd:
            return

        # Mouse steering if cursor moved inside window
        if self.mouse_steer_x is not None and self.mouse_steer_y is not None and not self.eaten and self.crash_timer <= 0.0:
            dx, dy = self.mouse_steer_x, self.mouse_steer_y
            if dy > 16:
                self.started = True
                if dx < -110:
                    self.angle = -3
                elif dx < -55:
                    self.angle = -2
                elif dx < -18:
                    self.angle = -1
                elif dx > 110:
                    self.angle = 3
                elif dx > 55:
                    self.angle = 2
                elif dx > 18:
                    self.angle = 1
                else:
                    self.angle = 0

        # Check live held R2 turbo boost from shell
        fast_held = self.fast_toggle or bool(self.kernel.shell_hooks.get("is_r2_held", lambda: False)())

        if self.eaten:
            self.eat_timer += dt
            self.yeti_anim += dt * 6.0
            return

        if not self.started:
            return

        self.elapsed += dt

        if self.crash_timer > 0.0:
            self.crash_timer = max(0.0, self.crash_timer - dt)
            self.speed *= 0.85
        else:
            # Target speed based on angle & Fast Mode
            max_spd = 260.0 if fast_held else 168.0
            ang_factor = {0: 1.0, 1: 0.92, -1: 0.92, 2: 0.72, -2: 0.72, 3: 0.22, -3: 0.22}[self.angle]
            target_spd = max_spd * ang_factor
            self.speed += (target_spd - self.speed) * min(1.0, dt * 4.5)

            vx_ang = {0: 0.0, -1: -0.36, 1: 0.36, -2: -0.72, 2: 0.72, -3: -0.95, 3: 0.95}[self.angle]
            vy_ang = {0: 1.0, -1: 0.93, 1: 0.93, -2: 0.69, 2: 0.69, -3: 0.25, 3: 0.25}[self.angle]
            self.px += vx_ang * self.speed * dt
            self.py += vy_ang * self.speed * dt

            if self.air_z <= 0.5 and self.speed > 20.0:
                if not self.tracks or abs(self.py - self.tracks[-1][1]) > 7.0:
                    self.tracks.append((self.px, self.py))
                    if len(self.tracks) > 65:
                        self.tracks.pop(0)

        # Jump / air physics
        if self.air_z > 0.0 or self.air_vz > 0.0:
            self.air_z += self.air_vz * dt
            self.air_vz -= 420.0 * dt
            if self.air_z <= 0.0:
                self.air_z = 0.0
                self.air_vz = 0.0
                if self.trick_timer > 0.0:
                    # Landed cleanly during trick!
                    self.style += 25
        if self.trick_timer > 0.0:
            self.trick_timer = max(0.0, self.trick_timer - dt)

        # Generate terrain ahead and cull behind
        self._populate_to(self.py + 560.0)
        min_keep_y = self.py - 280.0
        self.objs = [o for o in self.objs if o["y"] > min_keep_y]

        # Move NPCs & Dogs + check collisions
        for o in self.objs:
            if o["vx"] != 0.0:
                o["x"] += o["vx"] * dt
                if o["type"] == "npc":
                    o["y"] += 72.0 * dt
                elif o["type"] == "dog":
                    o["pee"] += dt
                    if o["pee"] > 2.2:
                        o["pee"] = -999.0
                        self.objs.append({"type": "yellow_snow", "x": o["x"], "y": o["y"] + 4, "vx": 0.0, "hit": False})

            dx = self.px - o["x"]
            dy = self.py - o["y"]
            if abs(dx) > 48 or abs(dy) > 36:
                continue

            kind = o["type"]
            if kind == "gate" and not o["passed"] and self.py >= o["y"]:
                o["passed"] = True
                ok = (o["side"] < 0 and self.px >= o["x"] - 8) or (o["side"] > 0 and self.px <= o["x"] + 8)
                if ok:
                    self.gates_passed += 1
                    self.style += 100
                else:
                    self.gates_missed += 1
            elif kind == "ramp" and not o["hit"] and abs(dx) < 22 and abs(dy) < 12 and self.air_z < 8:
                o["hit"] = True
                self.air_vz = 235.0
                self.air_z = 2.0
                self.style += 50
            elif kind == "mogul" and not o["hit"] and abs(dx) < 18 and abs(dy) < 10 and self.air_z < 4:
                o["hit"] = True
                self.air_vz = 115.0
                self.air_z = 1.0
                self.style += 10
            elif kind == "dead" and abs(dx) < 16 and abs(dy) < 14:
                if self.air_z > 12.0:
                    # Classic SkiFree Easter Egg: jump over dead tree -> catches fire!
                    if not o["fire"]:
                        o["fire"] = True
                        self.style += 75
                elif not o["hit"] and self.crash_timer <= 0.0:
                    o["hit"] = True
                    self._trigger_crash()
            elif kind in ("tree", "rock", "stump", "dog", "npc") and not o["hit"] and abs(dx) < 15 and abs(dy) < 12:
                can_clear = (kind in ("rock", "stump", "dog") and self.air_z > 10.0) or (kind == "tree" and self.air_z > 28.0)
                if not can_clear and self.crash_timer <= 0.0:
                    o["hit"] = True
                    self._trigger_crash()

        # ---- THE 2000m ABOMINABLE SNOW MONSTER (YETI!) ----
        dist_m = int(self.py / 6.0)
        if dist_m >= 2000 and not self.yeti_active:
            self.yeti_active = True
            self.yeti_x = self.px + random.choice((-150.0, 150.0))
            self.yeti_y = self.py - 110.0

        if self.yeti_active:
            self.yeti_anim += dt * 7.0
            ydx = self.px - self.yeti_x
            ydy = self.py - self.yeti_y
            dist = math.hypot(ydx, ydy)
            # Yeti sprints at 212 px/s (faster than normal 168, slower than Fast Mode 260!)
            yeti_spd = 212.0
            if dist > 1.0:
                self.yeti_x += (ydx / dist) * yeti_spd * dt
                self.yeti_y += (ydy / dist) * yeti_spd * dt
            if dist < 18.0 and self.air_z < 18.0:
                self.eaten = True
                self.eat_timer = 0.0
                self.speed = 0.0

    def _trigger_crash(self):
        self.crash_timer = 0.95
        self.speed = 0.0
        self.style = max(0, self.style - 25)

    def _get_sprites(self, gdi):
        return {
            "down":   gdi.make_pixel_sprite("sf_down", SPR_SKI_DOWN, SKI_PAL),
            "l1":     gdi.make_pixel_sprite("sf_l1", SPR_SKI_LEFT, SKI_PAL),
            "r1":     gdi.make_pixel_sprite("sf_r1", SPR_SKI_RIGHT, SKI_PAL),
            "l2":     gdi.make_pixel_sprite("sf_l2", SPR_SKI_HARD_L, SKI_PAL),
            "r2":     gdi.make_pixel_sprite("sf_r2", SPR_SKI_HARD_R, SKI_PAL),
            "jump":   gdi.make_pixel_sprite("sf_jump", SPR_SKI_JUMP, SKI_PAL),
            "trick":  gdi.make_pixel_sprite("sf_trick", SPR_SKI_TRICK, SKI_PAL),
            "crash":  gdi.make_pixel_sprite("sf_crash", SPR_SKI_CRASH, SKI_PAL),
            "yeti1":  gdi.make_pixel_sprite("sf_yeti1", SPR_YETI_1, SKI_PAL),
            "yeti2":  gdi.make_pixel_sprite("sf_yeti2", SPR_YETI_2, SKI_PAL),
            "yeat":   gdi.make_pixel_sprite("sf_yeat", SPR_YETI_EAT, SKI_PAL),
            "tree":   gdi.make_pixel_sprite("sf_tree", SPR_TREE, SKI_PAL),
            "dead":   gdi.make_pixel_sprite("sf_dead", SPR_DEAD_TREE, SKI_PAL),
            "rock":   gdi.make_pixel_sprite("sf_rock", SPR_ROCK, SKI_PAL),
            "stump":  gdi.make_pixel_sprite("sf_stump", SPR_STUMP, SKI_PAL),
            "dog":    gdi.make_pixel_sprite("sf_dog", SPR_DOG, SKI_PAL),
        }

    def on_paint(self, gdi, rect: tuple[int, int, int, int]):
        cx, cy, cw, ch = rect
        gdi.set_clip(rect)
        # Pure SkiFree snow-white slope
        gdi.fill_rect(cx, cy, cw, ch, WIN_WHITE)

        spr = self._get_sprites(gdi)
        cam_x = self.px - cw * 0.5
        cam_y = self.py - ch * 0.34

        # Subtle snow tracks
        for i in range(1, len(self.tracks)):
            x0, y0 = self.tracks[i - 1]
            x1, y1 = self.tracks[i]
            sx0, sy0 = int(cx + x0 - cam_x), int(cy + y0 - cam_y)
            sx1, sy1 = int(cx + x1 - cam_x), int(cy + y1 - cam_y)
            gdi.draw_line(sx0 - 4, sy0, sx1 - 4, sy1, (206, 212, 224))
            gdi.draw_line(sx0 + 4, sy0, sx1 + 4, sy1, (206, 212, 224))

        # Start line banner at y=0
        start_sy = int(cy + 0 - cam_y)
        if cy - 30 <= start_sy <= cy + ch + 30:
            gdi.draw_line(cx, start_sy + 18, cx + cw, start_sy + 18, (180, 196, 224))
            gdi.draw_text("START — Press Down / Move Mouse to Ski!", cx + cw // 2, start_sy - 26,
                          gdi.font_sbold, WIN_NAVY, align="center")

        # Draw terrain objects sorted by Y
        for o in sorted(self.objs, key=lambda d: d["y"]):
            sx = int(cx + o["x"] - cam_x)
            sy = int(cy + o["y"] - cam_y)
            if sx < cx - 40 or sx > cx + cw + 40 or sy < cy - 40 or sy > cy + ch + 40:
                continue
            k = o["type"]
            if k == "tree":
                t, w, h = spr["tree"]
                gdi.blit_sprite(t, sx - w, sy - h * 2 + 4, w * 2, h * 2)
            elif k == "dead":
                t, w, h = spr["dead"]
                gdi.blit_sprite(t, sx - w, sy - h * 2 + 4, w * 2, h * 2)
                if o.get("fire"):
                    gdi.fill_tri(sx, sy - 22, sx - 7, sy - 6, sx + 7, sy - 6, (255, 110, 0))
                    gdi.fill_tri(sx, sy - 16, sx - 4, sy - 6, sx + 4, sy - 6, WIN_YELLOW)
            elif k == "rock":
                t, w, h = spr["rock"]
                gdi.blit_sprite(t, sx - w, sy - h * 2 + 4, w * 2, h * 2)
            elif k == "stump":
                t, w, h = spr["stump"]
                gdi.blit_sprite(t, sx - w, sy - h * 2 + 4, w * 2, h * 2)
            elif k == "dog":
                t, w, h = spr["dog"]
                gdi.blit_sprite(t, sx - w, sy - h * 2 + 4, w * 2, h * 2)
            elif k == "yellow_snow":
                gdi.fill_rect(sx - 4, sy - 2, 8, 4, (240, 220, 40))
            elif k == "mogul":
                gdi.draw_line(sx - 12, sy, sx, sy - 5, WIN_DKGRAY)
                gdi.draw_line(sx, sy - 5, sx + 12, sy, WIN_DKGRAY)
            elif k == "ramp":
                # Iconic SkiFree Rainbow Jump Ramp!
                for ri, rcol in enumerate((WIN_RED, (255, 140, 0), WIN_YELLOW, WIN_GREEN, WIN_BLUE)):
                    gdi.fill_rect(sx - 18, sy - 6 + ri * 2, 36, 2, rcol)
                gdi.draw_rect(sx - 18, sy - 6, 36, 10, WIN_BLACK)
            elif k == "npc":
                t, w, h = spr["l1"] if o["vx"] < 0 else spr["r1"]
                gdi.blit_sprite(t, sx - w, sy - h * 2 + 4, w * 2, h * 2)
            elif k == "gate":
                col = WIN_RED if o["side"] < 0 else WIN_BLUE
                gdi.draw_line(sx, sy - 22, sx, sy + 2, WIN_BLACK)
                gdi.fill_rect(sx, sy - 22, 12, 8, col)
                gdi.draw_rect(sx, sy - 22, 12, 8, WIN_BLACK)
            elif k == "sign":
                gdi.fill_rect(sx - 2, sy - 10, 4, 14, WIN_MAROON)
                gdi.fill_rect(sx - 34, sy - 28, 68, 18, WIN_YELLOW)
                gdi.draw_rect(sx - 34, sy - 28, 68, 18, WIN_BLACK)
                gdi.draw_text("YETI 2000m!", sx, sy - 19, gdi.font_sbold, WIN_RED, align="center_both")

        # Draw Skier (unless eaten by Yeti!)
        psx = int(cx + self.px - cam_x)
        psy = int(cy + self.py - cam_y)
        if not self.eaten:
            if self.air_z > 0.5:
                # Ground shadow under jumping skier
                gdi.fill_rect(psx - 9, psy, 18, 4, (176, 184, 196))
            if self.crash_timer > 0.0:
                sk_key = "crash"
            elif self.trick_timer > 0.0:
                sk_key = "trick"
            elif self.air_z > 2.0:
                sk_key = "jump"
            elif self.angle <= -3:
                sk_key = "l2"
            elif self.angle < 0:
                sk_key = "l1"
            elif self.angle >= 3:
                sk_key = "r2"
            elif self.angle > 0:
                sk_key = "r1"
            else:
                sk_key = "down"
            t, w, h = spr[sk_key]
            gdi.blit_sprite(t, psx - w, psy - h * 2 + 4 - int(self.air_z * 0.6), w * 2, h * 2)

        # Draw THE ABOMINABLE SNOW MONSTER (YETI!)
        if self.yeti_active:
            ysx = int(cx + self.yeti_x - cam_x)
            ysy = int(cy + self.yeti_y - cam_y)
            if self.eaten:
                yk = "yeat" if int(self.yeti_anim) % 2 == 0 else "yeti1"
            else:
                yk = "yeti1" if int(self.yeti_anim) % 2 == 0 else "yeti2"
            t, w, h = spr[yk]
            gdi.blit_sprite(t, ysx - int(w * 1.3), ysy - int(h * 2.5), int(w * 2.6), int(h * 2.6))

        # ---- Classic Top-Right SkiFree Scoreboard Box ----
        sb_w, sb_h = 114, 68
        sb_x, sb_y = cx + cw - sb_w - 6, cy + 6
        gdi.fill_rect(sb_x, sb_y, sb_w, sb_h, WIN_WHITE)
        gdi.draw_rect(sb_x, sb_y, sb_w, sb_h, WIN_BLACK)
        dist_m = int(self.py / 6.0)
        spd_ms = int(self.speed / 10.0)
        mins = int(self.elapsed // 60)
        secs = self.elapsed % 60.0
        fast_on = self.fast_toggle or bool(self.kernel.shell_hooks.get("is_r2_held", lambda: False)())
        gdi.draw_text(f"Time:  {mins:02d}:{secs:04.1f}", sb_x + 5, sb_y + 4, gdi.font_mono, WIN_BLACK)
        gdi.draw_text(f"Dist:  {dist_m:4d}m", sb_x + 5, sb_y + 19, gdi.font_mono, WIN_RED if dist_m >= 1950 else WIN_BLACK)
        gdi.draw_text(f"Speed: {spd_ms:2d}m/s{' F' if fast_on else ''}", sb_x + 5, sb_y + 34, gdi.font_mono,
                      WIN_RED if fast_on else WIN_BLACK)
        gdi.draw_text(f"Style: {self.style:4d}", sb_x + 5, sb_y + 49, gdi.font_mono, WIN_NAVY)

        # Eaten Game-Over banner or controls banner
        if self.eaten:
            bw, bh = 250, 56
            bx, by = cx + (cw - bw) // 2, cy + ch - bh - 14
            gdi.fill_rect(bx, by, bw, bh, WIN_GRAY)
            gdi.draw_rect(bx, by, bw, bh, WIN_BLACK)
            gdi.draw_text("CHOMP! Eaten by the Yeti!", bx + bw // 2, by + 16, gdi.font_sys, WIN_RED, align="center_both")
            gdi.draw_text("Press A / Click to Ski Again (Hold R2 = Fast!)", bx + bw // 2, by + 38,
                          gdi.font_small, WIN_BLACK, align="center_both")
        elif self.show_help_banner > 0.0:
            bw = min(cw - 16, 360)
            bx, by = cx + (cw - bw) // 2, cy + ch - 26
            gdi.fill_rect(bx, by, bw, 20, WIN_YELLOW)
            gdi.draw_rect(bx, by, bw, 20, WIN_BLACK)
            gdi.draw_text("D-Pad/Mouse: Steer | A: Jump/Trick | R2/F: Fast Mode", bx + bw // 2, by + 10,
                          gdi.font_sbold, WIN_BLACK, align="center_both", max_w=bw - 8)

        gdi.set_clip(None)
