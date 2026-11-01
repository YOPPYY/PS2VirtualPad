# -*- coding: utf-8 -*-
"""
PS2 バーチャルコントローラー for PCSX2
- PS2(DualShock2)と同じ配置のボタンをマウスで操作
- 1P / 2P を上下 or 左右に並べて表示
- ViGEmBus + vgamepad で仮想 XInput コントローラー2台を作成し PCSX2 に入力

操作:
  左クリック        … 押している間だけ押下
  右クリック        … 押しっぱなし(ラッチ)の ON/OFF 切替
  十字キー          … 8方向。左ドラッグで方向を変えられる / 右クリックで方向を固定
  スティック        … 左ドラッグで操作(離すと中央へ)/ 右ドラッグ・右クリックで位置固定
                     固定中にその場で右クリックすると解除
"""
import json
import math
import os
import sys
import tkinter as tk

IS_WIN = sys.platform.startswith("win")

try:
    import vgamepad as vg
    VG_ERROR = None
except Exception as e:  # ドライバ未導入・非Windowsなど
    vg = None
    VG_ERROR = f"{type(e).__name__}: {e}"

CFG_PATH = os.path.join(os.path.expanduser("~"), ".ps2_virtual_pad.json")
UI_FONT = "Yu Gothic UI" if IS_WIN else "Helvetica"

# ---------------------------------------------------------------- 仮想パッド
class VirtualPad:
    """vgamepad の Xbox360 仮想パッド。PS2 ボタン名で状態を丸ごと反映する。"""

    def __init__(self):
        self.pad = None
        self.error = None
        if vg is None:
            self.error = VG_ERROR or "vgamepad が見つかりません"
            return
        try:
            self.pad = vg.VX360Gamepad()
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            return
        B = vg.XUSB_BUTTON
        # PCSX2 の XInput 自動マッピング: A=×  B=○  X=□  Y=△
        self.map = {
            "cross": B.XUSB_GAMEPAD_A,
            "circle": B.XUSB_GAMEPAD_B,
            "square": B.XUSB_GAMEPAD_X,
            "triangle": B.XUSB_GAMEPAD_Y,
            "l1": B.XUSB_GAMEPAD_LEFT_SHOULDER,
            "r1": B.XUSB_GAMEPAD_RIGHT_SHOULDER,
            "select": B.XUSB_GAMEPAD_BACK,
            "start": B.XUSB_GAMEPAD_START,
            "l3": B.XUSB_GAMEPAD_LEFT_THUMB,
            "r3": B.XUSB_GAMEPAD_RIGHT_THUMB,
            "up": B.XUSB_GAMEPAD_DPAD_UP,
            "down": B.XUSB_GAMEPAD_DPAD_DOWN,
            "left": B.XUSB_GAMEPAD_DPAD_LEFT,
            "right": B.XUSB_GAMEPAD_DPAD_RIGHT,
        }
        self.apply(set(), (0, 0), (0, 0))

    @property
    def ok(self):
        return self.pad is not None

    def apply(self, pressed, lstick, rstick):
        if not self.ok:
            return
        try:
            for name, b in self.map.items():
                if name in pressed:
                    self.pad.press_button(button=b)
                else:
                    self.pad.release_button(button=b)
            self.pad.left_trigger(value=255 if "l2" in pressed else 0)
            self.pad.right_trigger(value=255 if "r2" in pressed else 0)
            # 画面座標(下が+)→ スティック座標(上が+)
            self.pad.left_joystick_float(x_value_float=lstick[0], y_value_float=-lstick[1])
            self.pad.right_joystick_float(x_value_float=rstick[0], y_value_float=-rstick[1])
            self.pad.update()
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"

    def reset(self):
        self.apply(set(), (0, 0), (0, 0))


# ---------------------------------------------------------------- レイアウト定義(基準座標)
BASE_W, BASE_H = 520, 300

DPAD_C = (108, 118)
DPAD_ARM = [(-15, -52), (15, -52), (15, -17), (0, -4), (-15, -17)]  # 上方向の腕
STICK_C = {"l": (192, 200), "r": (328, 200)}
STICK_BASE, STICK_KNOB, STICK_TRAVEL = 40, 23, 28

BUTTONS = {
    "l2": ("rect", 58, 2, 162, 24),
    "l1": ("rect", 58, 27, 162, 50),
    "r2": ("rect", 358, 2, 462, 24),
    "r1": ("rect", 358, 27, 462, 50),
    "select": ("rect", 194, 110, 234, 124),
    "start": ("rect", 286, 110, 326, 124),
    "l3": ("rect", 170, 252, 214, 268),
    "r3": ("rect", 306, 252, 350, 268),
    "triangle": ("circle", 412, 78, 19),
    "circle": ("circle", 452, 118, 19),
    "cross": ("circle", 412, 158, 19),
    "square": ("circle", 372, 118, 19),
}
LABELS = {"l2": "L2", "l1": "L1", "r2": "R2", "r1": "R1", "l3": "L3", "r3": "R3"}
FACE_COL = {"triangle": "#3fcf9a", "circle": "#ff5a67", "cross": "#79a8ff", "square": "#f08fd8"}

COL_BG = "#101114"
COL_BODY = "#2c2f37"
COL_BODY_SH = "#1b1d22"
COL_BTN = "#1d1f24"
COL_BTN_ON = "#565b69"
COL_HOLD = "#ffb020"
COL_TEXT = "#c9ccd6"


def rr_points(x1, y1, x2, y2, r):
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def rotate_cw(p, times):
    x, y = p
    for _ in range(times):
        x, y = -y, x
    return x, y


def dpad_dirs(dx, dy):
    """中心からのずれ → 方向セット(8方向、斜めは狭め)"""
    if math.hypot(dx, dy) < 7:
        return set()
    ang = math.degrees(math.atan2(-dy, dx)) % 360
    a = ang % 90
    if 30 < a < 60:  # 斜め
        q = int(ang // 90)
        return [{"up", "right"}, {"up", "left"}, {"down", "left"}, {"down", "right"}][q]
    idx = int(((ang + 45) % 360) // 90)
    return [{"right"}, {"up"}, {"left"}, {"down"}][idx]


# ---------------------------------------------------------------- コントローラー表示
class ControllerView:
    def __init__(self, canvas, label, accent, pad):
        self.c = canvas
        self.label = label
        self.accent = accent
        self.pad = pad
        self.tag = "view_" + label
        self.ox = self.oy = 0
        self.s = 1.0
        self.latched = set()
        self.held_btn = None
        self.dpad_held = set()
        self.dpad_latched = set()
        self.stick = {"l": [0.0, 0.0], "r": [0.0, 0.0]}
        self.stick_locked = {"l": False, "r": False}
        self.drag = None

    # --- 座標
    def place(self, ox, oy, s):
        self.ox, self.oy, self.s = ox, oy, s
        self.redraw()

    def T(self, x, y):
        return self.ox + x * self.s, self.oy + y * self.s

    def Tl(self, pts):
        out = []
        for i in range(0, len(pts), 2):
            out.extend(self.T(pts[i], pts[i + 1]))
        return out

    def to_local(self, x, y):
        return (x - self.ox) / self.s, (y - self.oy) / self.s

    def contains(self, x, y):
        lx, ly = self.to_local(x, y)
        return 0 <= lx <= BASE_W and 0 <= ly <= BASE_H

    # --- 状態
    def pressed(self):
        p = set(self.latched) | self.dpad_held | self.dpad_latched
        if self.held_btn:
            p.add(self.held_btn)
        return p

    def sync(self):
        self.pad.apply(self.pressed(), self.stick["l"], self.stick["r"])
        self.redraw()

    def clear_all(self):
        self.latched.clear()
        self.dpad_latched.clear()
        for side in ("l", "r"):
            if not (self.drag and self.drag[0] == "stick" and self.drag[1] == side):
                self.stick[side] = [0.0, 0.0]
                self.stick_locked[side] = False
        self.sync()

    # --- 当たり判定
    def hit(self, lx, ly):
        for name, sh in BUTTONS.items():
            if sh[0] == "circle":
                _, cx, cy, r = sh
                if math.hypot(lx - cx, ly - cy) <= r + 3:
                    return ("btn", name)
            else:
                _, x1, y1, x2, y2 = sh
                if x1 - 2 <= lx <= x2 + 2 and y1 - 2 <= ly <= y2 + 2:
                    return ("btn", name)
        dx, dy = lx - DPAD_C[0], ly - DPAD_C[1]
        if abs(dx) <= 54 and abs(dy) <= 54:
            return ("dpad",)
        for side, (cx, cy) in STICK_C.items():
            if math.hypot(lx - cx, ly - cy) <= STICK_BASE + 6:
                return ("stick", side)
        return None

    def set_stick(self, side, lx, ly):
        cx, cy = STICK_C[side]
        x, y = (lx - cx) / STICK_TRAVEL, (ly - cy) / STICK_TRAVEL
        m = math.hypot(x, y)
        if m > 1:
            x, y = x / m, y / m
        elif m < 0.08:
            x = y = 0.0
        self.stick[side] = [x, y]

    # --- マウス
    def press(self, x, y, btn):
        lx, ly = self.to_local(x, y)
        h = self.hit(lx, ly)
        self.drag = None
        if h is None:
            return
        if h[0] == "btn":
            name = h[1]
            if btn == 1:
                self.held_btn = name
                self.drag = ("btn", name)
            else:
                self.latched.symmetric_difference_update({name})
        elif h[0] == "dpad":
            dirs = dpad_dirs(lx - DPAD_C[0], ly - DPAD_C[1])
            if btn == 1:
                self.dpad_held = dirs
                self.drag = ("dpad",)
            else:
                self.dpad_latched = set() if dirs == self.dpad_latched else dirs
        elif h[0] == "stick":
            side = h[1]
            was_locked = self.stick_locked[side]
            self.stick_locked[side] = False
            self.drag = ("stick", side, btn, (lx, ly), was_locked)
            self.set_stick(side, lx, ly)
        self.sync()

    def motion(self, x, y):
        if not self.drag:
            return
        lx, ly = self.to_local(x, y)
        if self.drag[0] == "dpad":
            dirs = dpad_dirs(lx - DPAD_C[0], ly - DPAD_C[1])
            if dirs == self.dpad_held:
                return
            self.dpad_held = dirs
        elif self.drag[0] == "stick":
            self.set_stick(self.drag[1], lx, ly)
        else:
            return
        self.sync()

    def release(self, x, y):
        d = self.drag
        self.drag = None
        if not d:
            return
        if d[0] == "btn":
            self.held_btn = None
        elif d[0] == "dpad":
            self.dpad_held = set()
        elif d[0] == "stick":
            _, side, btn, (sx, sy), was_locked = d
            lx, ly = self.to_local(x, y)
            moved = math.hypot(lx - sx, ly - sy)
            if btn == 1 or (was_locked and moved < 3) or self.stick[side] == [0.0, 0.0]:
                self.stick[side] = [0.0, 0.0]
                self.stick_locked[side] = False
            else:
                self.stick_locked[side] = True
        self.sync()

    # --- 描画
    def redraw(self):
        c, tag, s = self.c, self.tag, self.s
        c.delete(tag)
        pressed = self.pressed()
        fs = lambda n: max(6, int(n * s))

        # 本体(影 → 本体)
        for off, col in ((4, COL_BODY_SH), (0, COL_BODY)):
            c.create_oval(*self.Tl([18, 100 + off, 168, 296 + off]), fill=col, width=0, tags=tag)
            c.create_oval(*self.Tl([352, 100 + off, 502, 296 + off]), fill=col, width=0, tags=tag)
            c.create_polygon(*self.Tl(rr_points(146, 140 + off, 374, 282 + off, 34)),
                             smooth=True, fill=col, width=0, tags=tag)
            if off == 0:
                # 肩ボタンは本体の後ろ
                for name in ("l2", "r2", "l1", "r1"):
                    self._draw_rect_btn(name, pressed, fs)
            c.create_polygon(*self.Tl(rr_points(28, 46 + off, 492, 192 + off, 44)),
                             smooth=True, fill=col, width=0, tags=tag)

        # 中央ラベル・接続ランプ
        lx, ly = self.T(260, 70)
        c.create_text(lx, ly, text=self.label, fill=self.accent,
                      font=(UI_FONT, fs(22), "bold"), tags=tag)
        ok = self.pad.ok
        cx, cy = self.T(260, 94)
        c.create_text(cx, cy, text=("● 接続中" if ok else "● 未接続"),
                      fill=("#5ee08a" if ok else "#7a7f8c"), font=(UI_FONT, fs(9)), tags=tag)

        # 十字キー
        dcx, dcy = DPAD_C
        c.create_oval(*self.Tl([dcx - 60, dcy - 60, dcx + 60, dcy + 60]),
                      fill=COL_BODY_SH, width=0, tags=tag)
        for i, d in enumerate(("up", "right", "down", "left")):
            pts = []
            for p in DPAD_ARM:
                rx, ry = rotate_cw(p, i)
                pts += [dcx + rx, dcy + ry]
            on = d in pressed
            latched = d in self.dpad_latched
            c.create_polygon(*self.Tl(pts), fill=COL_BTN_ON if on else COL_BTN,
                             outline=COL_HOLD if latched else "#0c0d10",
                             width=max(1, int((3 if latched else 1) * s)), tags=tag)
            tri = []
            for p in ((0, -45), (-7, -35), (7, -35)):
                rx, ry = rotate_cw(p, i)
                tri += [dcx + rx, dcy + ry]
            c.create_polygon(*self.Tl(tri), fill="#ffffff" if on else "#6c7180", width=0, tags=tag)

        # SELECT / START / L3 / R3
        for name in ("select", "start", "l3", "r3"):
            self._draw_rect_btn(name, pressed, fs)
        for name, x in (("SELECT", 214), ("START", 306)):
            tx, ty = self.T(x, 135)
            c.create_text(tx, ty, text=name, fill="#8a8f9c", font=(UI_FONT, fs(8), "bold"), tags=tag)

        # ○△×□
        for name in ("triangle", "circle", "cross", "square"):
            _, bx, by, r = BUTTONS[name]
            on = name in pressed
            latched = name in self.latched
            c.create_oval(*self.Tl([bx - r, by - r, bx + r, by + r]),
                          fill=COL_BTN_ON if on else COL_BTN,
                          outline=COL_HOLD if latched else "#0c0d10",
                          width=max(1, int((3 if latched else 1) * s)), tags=tag)
            col = FACE_COL[name] if not on else "#ffffff"
            w = max(1, int(2.5 * s))
            k = 9
            if name == "triangle":
                c.create_polygon(*self.Tl([bx, by - k, bx - k, by + k * 0.7, bx + k, by + k * 0.7]),
                                 fill="", outline=col, width=w, tags=tag)
            elif name == "circle":
                c.create_oval(*self.Tl([bx - k, by - k, bx + k, by + k]), outline=col, width=w, tags=tag)
            elif name == "cross":
                c.create_line(*self.Tl([bx - k, by - k, bx + k, by + k]), fill=col, width=w, tags=tag)
                c.create_line(*self.Tl([bx - k, by + k, bx + k, by - k]), fill=col, width=w, tags=tag)
            else:
                c.create_rectangle(*self.Tl([bx - k + 1, by - k + 1, bx + k - 1, by + k - 1]),
                                   outline=col, width=w, tags=tag)

        # アナログスティック
        for side, (sx, sy) in STICK_C.items():
            c.create_oval(*self.Tl([sx - STICK_BASE, sy - STICK_BASE, sx + STICK_BASE, sy + STICK_BASE]),
                          fill="#15161a", outline="#0a0b0d", width=max(1, int(2 * s)), tags=tag)
            vx, vy = self.stick[side]
            kx, ky = sx + vx * STICK_TRAVEL, sy + vy * STICK_TRAVEL
            active = (vx or vy) or (self.drag and self.drag[0] == "stick" and self.drag[1] == side)
            locked = self.stick_locked[side]
            c.create_oval(*self.Tl([kx - STICK_KNOB, ky - STICK_KNOB, kx + STICK_KNOB, ky + STICK_KNOB]),
                          fill=COL_BTN_ON if active else "#33363e",
                          outline=COL_HOLD if locked else "#0c0d10",
                          width=max(1, int((3 if locked else 1.5) * s)), tags=tag)
            c.create_oval(*self.Tl([kx - 14, ky - 14, kx + 14, ky + 14]),
                          outline="#4a4e58", width=max(1, int(1 * s)), tags=tag)
            tx, ty = self.T(kx, ky)
            c.create_text(tx, ty, text="L" if side == "l" else "R",
                          fill="#8a8f9c", font=(UI_FONT, fs(9), "bold"), tags=tag)

    def _draw_rect_btn(self, name, pressed, fs):
        _, x1, y1, x2, y2 = BUTTONS[name]
        on = name in pressed
        latched = name in self.latched
        r = min(8, (y2 - y1) / 2)
        self.c.create_polygon(*self.Tl(rr_points(x1, y1, x2, y2, r)), smooth=True,
                              fill=COL_BTN_ON if on else COL_BTN,
                              outline=COL_HOLD if latched else "#0c0d10",
                              width=max(1, int((3 if latched else 1) * self.s)), tags=self.tag)
        if name in LABELS:
            tx, ty = self.T((x1 + x2) / 2, (y1 + y2) / 2)
            self.c.create_text(tx, ty, text=LABELS[name],
                               fill="#ffffff" if on else COL_TEXT,
                               font=(UI_FONT, fs(9 if name in ("l3", "r3") else 10), "bold"), tags=self.tag)


# ---------------------------------------------------------------- アプリ
SCALES = [("小", 0.75), ("中", 1.0), ("大", 1.3), ("特大", 1.6)]


def load_cfg():
    cfg = {"layout": "vertical", "scale": 1.0, "topmost": True, "noactivate": True}
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_cfg()
        root.title("PS2 バーチャルコントローラー")
        root.configure(bg=COL_BG)
        root.resizable(False, False)

        self.pads = [VirtualPad(), VirtualPad()]  # 作成順 = XInput番号(1P→0, 2P→1)

        bar = tk.Frame(root, bg="#1a1b20")
        bar.pack(fill="x")
        opt = dict(bg="#1a1b20", fg=COL_TEXT, activebackground="#2a2c33", activeforeground="#fff",
                   selectcolor="#3a3e4a", font=(UI_FONT, 9), bd=0, highlightthickness=0)

        self.var_layout = tk.StringVar(value=self.cfg["layout"])
        tk.Label(bar, text="配置", **{k: opt[k] for k in ("bg", "fg", "font")}).pack(side="left", padx=(8, 2))
        for txt, val in (("上下", "vertical"), ("左右", "horizontal")):
            tk.Radiobutton(bar, text=txt, value=val, variable=self.var_layout, indicatoron=0,
                           padx=8, pady=3, command=self.on_option, **opt).pack(side="left", padx=1, pady=4)

        self.var_scale = tk.DoubleVar(value=self.cfg["scale"])
        tk.Label(bar, text="サイズ", **{k: opt[k] for k in ("bg", "fg", "font")}).pack(side="left", padx=(12, 2))
        for txt, val in SCALES:
            tk.Radiobutton(bar, text=txt, value=val, variable=self.var_scale, indicatoron=0,
                           padx=8, pady=3, command=self.on_option, **opt).pack(side="left", padx=1, pady=4)

        self.var_top = tk.BooleanVar(value=self.cfg["topmost"])
        self.var_noact = tk.BooleanVar(value=self.cfg["noactivate"])
        tk.Checkbutton(bar, text="最前面", variable=self.var_top, command=self.on_option,
                       **opt).pack(side="left", padx=(12, 2))
        if IS_WIN:
            tk.Checkbutton(bar, text="フォーカスを奪わない", variable=self.var_noact,
                           command=self.on_option, **opt).pack(side="left", padx=2)
        tk.Button(bar, text="全解除", command=self.clear_all, padx=10, bg="#3a2a2c", fg="#ffd7d7",
                  activebackground="#5a3a3e", activeforeground="#fff", bd=0,
                  font=(UI_FONT, 9, "bold")).pack(side="right", padx=8, pady=4)

        self.canvas = tk.Canvas(root, bg=COL_BG, highlightthickness=0)
        self.canvas.pack()

        self.views = [
            ControllerView(self.canvas, "1P", "#4da3ff", self.pads[0]),
            ControllerView(self.canvas, "2P", "#ff5d6c", self.pads[1]),
        ]

        info = tk.Frame(root, bg=COL_BG)
        info.pack(fill="x")
        tk.Label(info, text="左クリック:押す　右クリック:押しっぱなし切替　スティック:ドラッグ(右ドラッグで位置固定)",
                 bg=COL_BG, fg="#7d8290", font=(UI_FONT, 8)).pack(side="left", padx=8, pady=(0, 4))
        if not self.pads[0].ok:
            self._build_error_bar()

        c = self.canvas
        self.active = None
        c.bind("<ButtonPress-1>", lambda e: self.on_press(e, 1))
        c.bind("<ButtonPress-3>", lambda e: self.on_press(e, 3))
        c.bind("<B1-Motion>", self.on_motion)
        c.bind("<B3-Motion>", self.on_motion)
        c.bind("<ButtonRelease-1>", lambda e: self.on_release(e, 1))
        c.bind("<ButtonRelease-3>", lambda e: self.on_release(e, 3))
        root.bind("<Escape>", lambda e: self.clear_all())
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.relayout()
        root.after(150, self.apply_window_flags)

    # --- vgamepad 未導入時のエラー表示と自動インストール
    def _build_error_bar(self):
        frame = tk.Frame(self.root, bg="#3a1f22")
        frame.pack(fill="x")
        if vg is None:
            msg = ("vgamepad が見つかりません(このPythonに未インストール)。\n"
                   "右のボタンで、今起動しているPythonにインストールして再起動します。")
        else:
            msg = ("仮想パッドを作成できません。ViGEmBus ドライバーが入っているか確認してください。\n"
                   + str(self.pads[0].error))
        self.err_label = tk.Label(frame, text=msg, bg="#3a1f22", fg="#ffb4b4", font=(UI_FONT, 9),
                                  wraplength=700, justify="left")
        self.err_label.pack(side="left", padx=8, pady=6)
        if vg is None and not getattr(sys, "frozen", False):
            self.install_btn = tk.Button(frame, text="vgamepad をインストール", command=self._install_vgamepad,
                                         bg="#ffb020", fg="#1a1a1a", activebackground="#ffc860",
                                         bd=0, padx=12, pady=4, font=(UI_FONT, 9, "bold"))
            self.install_btn.pack(side="right", padx=8, pady=6)

    def _install_vgamepad(self):
        import subprocess
        import threading
        self.install_btn.config(state="disabled", text="インストール中…")
        self.err_label.config(text="インストール中です。ViGEmBus のインストーラーが開いたら、そのまま進めてください。")
        exe = sys.executable
        # pythonw.exe で起動されている場合も同じ環境の python.exe を使う
        if exe.lower().endswith("pythonw.exe"):
            cand = exe[:-len("pythonw.exe")] + "python.exe"
            if os.path.exists(cand):
                exe = cand

        def work():
            try:
                flags = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW
                r = subprocess.run([exe, "-m", "pip", "install", "vgamepad"],
                                   capture_output=True, text=True, creationflags=flags)
                ok = r.returncode == 0
                detail = (r.stdout + r.stderr)[-600:]
            except Exception as e:
                ok, detail = False, f"{type(e).__name__}: {e}"
            self.root.after(0, lambda: self._install_done(ok, detail))

        threading.Thread(target=work, daemon=True).start()

    def _install_done(self, ok, detail):
        import subprocess
        if ok:
            self.err_label.config(text="インストール完了。アプリを再起動します…")
            script = os.path.abspath(sys.argv[0])
            self.root.after(800, lambda: (subprocess.Popen([sys.executable, script]), self.on_close()))
        else:
            self.install_btn.config(state="normal", text="もう一度試す")
            self.err_label.config(text="インストールに失敗しました:\n" + detail)

    # --- レイアウト
    def relayout(self):
        s = float(self.var_scale.get())
        m = int(14 * s)
        W, H = int(BASE_W * s), int(BASE_H * s)
        if self.var_layout.get() == "horizontal":
            cw, ch = 2 * W + 3 * m, H + 2 * m
            pos = [(m, m), (2 * m + W, m)]
        else:
            cw, ch = W + 2 * m, 2 * H + 3 * m
            pos = [(m, m), (m, 2 * m + H)]
        self.canvas.config(width=cw, height=ch)
        self.canvas.delete("all")
        if self.var_layout.get() == "vertical":
            y = m + H + m / 2
            self.canvas.create_line(m, y, cw - m, y, fill="#22242a", width=1)
        else:
            x = m + W + m / 2
            self.canvas.create_line(x, m, x, ch - m, fill="#22242a", width=1)
        for v, (x, y) in zip(self.views, pos):
            v.place(x, y, s)
        self.root.geometry("")

    def on_option(self):
        self.cfg.update(layout=self.var_layout.get(), scale=float(self.var_scale.get()),
                        topmost=bool(self.var_top.get()), noactivate=bool(self.var_noact.get()))
        try:
            with open(CFG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False)
        except Exception:
            pass
        self.relayout()
        self.apply_window_flags()

    def apply_window_flags(self):
        self.root.attributes("-topmost", bool(self.var_top.get()))
        if not IS_WIN:
            return
        try:
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = int(self.root.wm_frame(), 16)
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_APPWINDOW = 0x00040000
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if self.var_noact.get():
                style |= WS_EX_NOACTIVATE | WS_EX_APPWINDOW
            else:
                style &= ~WS_EX_NOACTIVATE
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            # SWP_NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
        except Exception:
            pass

    # --- マウス
    def on_press(self, e, btn):
        if self.active:
            return
        for v in self.views:
            if v.contains(e.x, e.y):
                self.active = (v, btn)
                v.press(e.x, e.y, btn)
                return

    def on_motion(self, e):
        if self.active:
            self.active[0].motion(e.x, e.y)

    def on_release(self, e, btn):
        if self.active and self.active[1] == btn:
            v = self.active[0]
            self.active = None
            v.release(e.x, e.y)

    def clear_all(self):
        for v in self.views:
            v.clear_all()

    def on_close(self):
        for p in self.pads:
            p.reset()
        self.root.destroy()


def main():
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
