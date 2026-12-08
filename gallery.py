"""Tk interface for browsing and previewing phone settings."""

import json
import re
import time
import tkinter as tk
from base64 import b64encode
from pathlib import Path
from tkinter import ttk

from settings_catalog import HEIGHT_PRESETS, HEIGHT_REFERENCE, HEIGHT_REFERENCE_EDGE


ROOT = Path(__file__).resolve().parent
MEDIA = ROOT / "gallery_media"


def load_palette():
    defaults = {"background": "#101116", "panel": "#1c1e26", "text": "#f6f7ed", "muted": "#b3b8c2",
                "line": "#383c4b", "accent": "#d6ff36", "hover": "#292f21", "pink": "#ff4bb8", "cyan": "#58f1ea"}
    try:
        candidate = json.loads((ROOT / "designer" / "theme.json").read_text(encoding="utf-8-sig"))
        if isinstance(candidate, dict):
            for name in defaults.keys() & candidate.keys():
                value = candidate[name]
                if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                    defaults[name] = value
    except (OSError, ValueError):
        pass
    return tuple(defaults.values())


BG, PAPER, INK, MUTED, LINE, GREEN, SELECT, PINK, CYAN = load_palette()


class Workspace(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.rail = tk.Frame(self, bg="#15171f", width=208, highlightbackground=LINE, highlightthickness=1)
        self.rail.pack(side="left", fill="y")
        self.rail.pack_propagate(False)
        self.content = tk.Frame(self, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)
        self.pages = {}
        self.buttons = {}
        self.selected = None

    def add(self, page, *, text):
        self.pages[text] = page

    def title(self, text):
        tk.Label(self.rail, text=text, anchor="w", bg=self.rail["bg"], fg=MUTED,
                 font=("Segoe UI", 9, "bold"), padx=23).pack(fill="x", pady=(19, 6))

    def link(self, label, page, action=None):
        def show():
            if self.selected in self.buttons:
                self.buttons[self.selected].configure(bg=self.rail["bg"], fg=INK)
            self.selected = label
            button.configure(bg=GREEN, fg="#14160f")
            for existing in self.pages.values():
                existing.pack_forget()
            self.pages[page].pack(fill="both", expand=True)
            if action:
                self.after_idle(action)

        button = tk.Button(self.rail, text=label, command=show, anchor="w", relief="flat",
                           bg=self.rail["bg"], fg=INK, activebackground=SELECT,
                           activeforeground=GREEN, font=("Segoe UI", 10, "bold"), padx=13, pady=7,
                           cursor="hand2", bd=0, highlightthickness=0)
        button.pack(fill="x", padx=10, pady=1)
        self.buttons[label] = button


class Gallery(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, bd=0, highlightthickness=0, yscrollincrement=24)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", padx=(0, 7), pady=8)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.feed = tk.Frame(self.canvas, bg=BG, padx=26, pady=20)
        self.feed_id = self.canvas.create_window(0, 0, window=self.feed, anchor="nw")
        self.feed.bind("<Configure>", self.resize_feed)
        self.canvas.bind("<Configure>", self.resize_canvas)
        self.bind_all("<MouseWheel>", self.wheel, add="+")
        self.anchors = {}

    def resize_feed(self, _event):
        self.canvas.configure(scrollregion=self.canvas.bbox(self.feed_id))

    def resize_canvas(self, event):
        self.canvas.itemconfigure(self.feed_id, width=event.width)

    def wheel(self, event):
        if self.winfo_ismapped() and str(event.widget).startswith(str(self) + "."):
            self.canvas.yview_scroll(-int(event.delta / 120) * 3, "units")

    def jump(self, section):
        self.update_idletasks()
        height = self.feed.winfo_height()
        y = self.anchors[section].winfo_y() if section in self.anchors else 0
        self.canvas.yview_moveto(y / max(1, height))

    def heading(self, text):
        widget = tk.Label(self.feed, text=text, bg=BG, fg=INK, font=("Segoe UI", 19, "bold"), anchor="w")
        widget.pack(fill="x", pady=(24, 10))
        self.anchors[text] = widget

    def panel(self, title, detail):
        border = tk.Frame(self.feed, bg=LINE, highlightbackground=LINE, highlightthickness=1)
        border.pack(fill="x", pady=(0, 12))
        card = tk.Frame(border, bg=PAPER, padx=17, pady=13)
        card.pack(fill="both", expand=True, padx=(4, 0))
        tk.Label(card, text=title, bg=PAPER, fg=INK, font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
        tk.Label(card, text=detail, bg=PAPER, fg=MUTED, font=("Segoe UI", 10), anchor="w").pack(fill="x", pady=(3, 10))
        return card

    def status_height(self, value, comparison, refresh, trial, apply, undo, limits):
        card = self.panel("Высота строки состояния", "Пунктир отмечает нижний край строки. Ниже видна часть системных настроек.")
        return StatusHeight(card, value, comparison, refresh, trial, apply, undo, limits)

    def compact_setting(self, setting, value, comparison, apply, undo):
        card = self.panel(setting.title, setting.detail)
        row = tk.Frame(card, bg=PAPER)
        row.pack(fill="x")
        if setting.options:
            for raw, label in setting.options:
                Segment(row, label, raw, value, decimal=setting.decimal).pack(side="left", padx=(0, 4))
        else:
            NumericControl(row, value, setting.low, setting.high, setting.decimal)
        feedback(card, value, comparison, apply, undo)

    def setting(self, title, detail, kind, options, value, comparison, apply, undo, capture):
        captures = [MEDIA / f"{kind}-{number}.png" for number, _ in options]
        real_pair = all(path.is_file() for path in captures)
        card = self.panel(title, f"{detail}  ·  {'Снимки Xiaomi 15' if real_pair else 'Иллюстрация'}")
        row = tk.Frame(card, bg=PAPER)
        row.pack(fill="x")
        row.columnconfigure((0, 1), weight=1, uniform="options")
        pictures = {}
        for i, (number, name) in enumerate(options):
            variant = tk.Frame(row, bg=PAPER)
            variant.grid(row=0, column=i, padx=(0, 7) if i == 0 else (7, 0), sticky="ew")
            picture = Demo(variant, kind, number, captures[i] if real_pair else None)
            pictures[number] = picture
            picture.pack(fill="x")
            def preview(_event=None, selected=number, scene=picture):
                value.set(selected)
                scene.play()

            picture.bind("<Button-1>", preview)
            Segment(variant, name, number, value, action=preview).pack(fill="x", pady=(3, 0))

            def border(*_args, selected=number, scene=picture):
                scene.configure(highlightbackground=CYAN if value.get() == selected else LINE)

            value.trace_add("write", border)
            border()

        tools = tk.Frame(card, bg=PAPER)
        tools.pack(fill="x", pady=(9, 0))
        feedback(card, value, comparison, apply, undo)
        if kind not in ("brightness", "goose"):
            ttk.Entry(tools, textvariable=value, width=7).pack(side="right", padx=(3, 8))
            tk.Label(tools, text="мс" if kind == "timeout" else "×" if kind in ("window", "transition", "duration") else "Значение",
                     bg=PAPER, fg=MUTED, font=("Segoe UI", 9)).pack(side="right")

        def capture_variant():
            number = value.get()
            capture(number if number in pictures else None,
                    lambda data: pictures[number].show_capture(data))

        ttk.Button(card, text="Снять выбранный вариант", command=capture_variant).pack(anchor="w", pady=(6, 0))


class Segment(ttk.Button):
    def __init__(self, parent, label, option, value, *, action=None, decimal=False):
        super().__init__(parent, text=label, command=action or (lambda: value.set(option)))

        def update(*_):
            current = value.get()
            if decimal and re.fullmatch(r"-?\d+(?:\.\d+)?", current):
                current = str(float(current))
            self.configure(style="SegmentActive.TButton" if current == option else "TButton")

        value.trace_add("write", update)
        update()


class NumericControl:
    def __init__(self, row, value, low, high, decimal):
        self.changing = False
        self.scale = ttk.Scale(row, from_=low, to=high, length=190, takefocus=True)
        self.scale.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ttk.Entry(row, textvariable=value, width=9).pack(side="left")

        def drag(raw):
            if not self.changing:
                number = float(raw)
                value.set(f"{min(high, max(low, round(number * 20) / 20)):g}" if decimal else str(round(number)))

        def update(*_):
            try:
                number = float(value.get().replace(",", "."))
            except ValueError:
                number = low
            if not low <= number <= high:
                return
            self.changing = True
            self.scale.set(number)
            self.changing = False

        self.scale.configure(command=drag)
        value.trace_add("write", update)
        update()


def feedback(card, value, comparison, apply, undo):
    current, changed, describe = comparison
    row = tk.Frame(card, bg=PAPER)
    row.pack(fill="x", pady=(9, 0))
    wording = tk.Label(row, bg=PAPER, fg=MUTED, font=("Segoe UI", 9), anchor="w")
    wording.pack(side="left", fill="x", expand=True)
    undo_button = ttk.Button(row, text="Вернуть", command=undo)
    undo_button.pack(side="right", padx=(5, 0))
    apply_button = ttk.Button(row, text="Применить", style="Accent.TButton", command=apply)
    apply_button.pack(side="right")

    def update(*_):
        before = current.get()
        selected = value.get()
        old_label = describe(before) if before else "—"
        new_label = describe(selected) if selected else old_label
        draft = bool(selected and new_label != old_label)
        applied = changed.get()
        state = "Пробное" if draft else "Применено" if applied else ""
        color = PINK if draft else GREEN if applied else MUTED
        card.master.configure(bg=color if state else LINE)
        wording.configure(text=f"На телефоне · {old_label}  →  Выбрано · {new_label}" + (f"  ·  {state}" if state else ""), fg=color)
        apply_button.state(("!disabled",) if draft and before else ("disabled",))
        undo_button.state(("!disabled",) if draft or applied else ("disabled",))

    for field in (value, current, changed):
        field.trace_add("write", update)
    update()


class StatusHeight:
    def __init__(self, card, value, comparison, refresh, trial, apply, undo, limits):
        self.value = value
        self.low, self.high = limits
        self.source = tk.PhotoImage(file=MEDIA / "status-context.png")
        self.edge = HEIGHT_REFERENCE_EDGE
        self.baseline = HEIGHT_REFERENCE
        self.trial = None
        self.pending = None
        self.sliding = False
        row = tk.Frame(card, bg=PAPER)
        row.pack(fill="x")
        row.columnconfigure((0, 1), weight=1, uniform="height")
        self.views = []
        for column, title in enumerate(("Как сейчас", "Как станет")):
            section = tk.Frame(row, bg=PAPER)
            section.grid(row=0, column=column, sticky="nsew", padx=(0, 7) if column == 0 else (7, 0))
            tk.Label(section, text=title, bg=PAPER, fg=INK, font=("Segoe UI", 11, "bold")).pack(anchor="w")
            canvas = tk.Canvas(section, width=220, height=179, bg=BG, bd=0,
                               highlightbackground=LINE, highlightthickness=1)
            canvas.pack(fill="x", pady=(5, 6))
            canvas.bind("<Configure>", self.schedule)
            self.views.append(canvas)
            if column == 0:
                self.caption = tk.StringVar(value=f"Эталонный снимок · граница {self.edge} px")
                tk.Label(section, textvariable=self.caption, bg=PAPER, fg=MUTED).pack(anchor="w")
                ttk.Button(section, text="Открыть настройки и снять", command=refresh).pack(anchor="w", pady=(6, 0))
            else:
                self.estimate = tk.StringVar()
                tk.Label(section, textvariable=self.estimate, bg=PAPER, fg=MUTED).pack(anchor="w")
                controls = tk.Frame(section, bg=PAPER)
                controls.pack(fill="x", pady=(6, 0))
                ttk.Entry(controls, textvariable=value, width=5).pack(side="right", padx=(8, 0))
                self.scale = ttk.Scale(controls, from_=self.low, to=self.high, command=self.drag)
                self.scale.pack(side="left", fill="x", expand=True)
                presets = tk.Frame(section, bg=PAPER)
                presets.pack(anchor="w", pady=(6, 0))
                for number, label in HEIGHT_PRESETS:
                    Segment(presets, label, number, value).pack(side="left", padx=(0, 4))
                ttk.Button(section, text="Снять с этим значением", command=trial).pack(anchor="w", pady=(6, 0))
        feedback(card, value, comparison, apply, undo)
        self.value.trace_add("write", self.schedule)
        self.schedule()

    def drag(self, number):
        if self.sliding:
            return
        self.value.set(str(round(float(number))))

    def set_current(self, data, edge, setting):
        self.source = tk.PhotoImage(data=b64encode(data), format="png")
        self.edge, self.baseline = edge, setting
        self.trial = None
        self.caption.set(f"Снимок телефона · граница {edge} px")
        if not self.value.get():
            self.value.set(str(setting))
        self.schedule()

    def set_trial(self, data, edge, setting):
        self.trial = (setting, edge, tk.PhotoImage(data=b64encode(data), format="png"))
        self.schedule()

    def schedule(self, *_):
        if self.pending is None:
            self.pending = self.views[0].after_idle(self.draw)

    def draw(self):
        self.pending = None
        raw = self.value.get()
        selected = int(raw) if raw.isdecimal() and self.low <= int(raw) <= self.high else self.baseline
        self.sliding = True
        self.scale.set(min(self.high, max(self.low, selected)))
        self.sliding = False
        self.render(self.views[0], self.source, self.edge)
        if self.trial and self.trial[0] == selected:
            _, edge, source = self.trial
            self.estimate.set(f"Снимок телефона · граница {edge} px")
            self.render(self.views[1], source, edge)
        else:
            self.estimate.set(f"Макет значков · граница по снимку {self.edge} px")
            self.render(self.views[1], self.source, self.edge, (selected - self.baseline) / 4)

    def render(self, view, source, edge, offset=0):
        view.delete("all")
        sw, sh = source.width(), source.height()
        width, height = view.winfo_width(), view.winfo_height()
        factor = max(1, (sw + max(40, width - 18) - 1) // max(40, width - 18))
        shown_w = (sw + factor - 1) // factor
        bar = max(1, round(edge / factor))
        image = tk.PhotoImage(width=shown_w, height=min(height - 18, (sh + factor - 1) // factor)) if height > 36 else None
        if image is None:
            return
        sample = source.get(sw // 2, min(sh - 1, edge // 2))
        image.put("#%02x%02x%02x" % sample, to=(0, 0, shown_w, image.height()))
        reduced = source.subsample(factor)
        shift = round(offset / factor)
        start = max(0, -shift)
        end = min(bar, bar - shift, reduced.height())
        if end > start:
            image.tk.call(image, "copy", reduced, "-from", 0, start, shown_w, end, "-to", 0, start + shift)
        body = min(image.height() - bar, reduced.height() - bar)
        if body > 0:
            image.tk.call(image, "copy", reduced, "-from", 0, bar, shown_w, bar + body, "-to", 0, bar)
        x, y = (width - shown_w) // 2, 9
        view.image = image
        view.create_image(x, y, image=image, anchor="nw")
        view.create_rectangle(x, y, x + shown_w, y + image.height(), outline=LINE)
        view.create_line(x, y + bar, x + shown_w, y + bar, fill=CYAN, dash=(4, 3), width=2)


class Demo(tk.Canvas):
    def __init__(self, parent, kind, number, source=None):
        super().__init__(parent, height=119, width=165, bd=0, highlightthickness=2,
                         highlightbackground=LINE, bg="#12161f", cursor="hand2")
        self.kind = kind
        self.value = number
        self.capture = tk.PhotoImage(file=source) if source else None
        self.animation = None
        self.phase = 1.0
        self.bind("<Configure>", lambda _: self.draw(self.phase))

    def show_capture(self, data):
        self.capture = tk.PhotoImage(data=b64encode(data), format="png")
        self.draw(self.phase)

    def play(self):
        if self.kind not in ("window", "transition", "duration"):
            return
        if self.animation:
            self.after_cancel(self.animation)
        started = time.monotonic()
        duration = float(self.value) * .32

        def frame():
            progress = min(1.0, (time.monotonic() - started) / duration) if duration else 1.0
            self.draw(1 - (1 - progress)**2)
            self.animation = self.after(16, frame) if progress < 1 else None

        frame()

    def draw(self, phase):
        self.phase = phase
        self.delete("all")
        center = self.winfo_width() / 2
        if self.capture:
            height = self.winfo_height()
            step = max(1, (self.capture.height() - 1) // max(1, height - 6) + 1,
                       (self.capture.width() - 1) // max(1, self.winfo_width() - 6) + 1)
            self.display = self.capture if step == 1 else self.capture.subsample(step)
            self.create_image(center, height / 2, image=self.display)
            self.create_text(self.winfo_width() - 8, height - 8, text="Снимок", fill=GREEN,
                             anchor="se", font=("Segoe UI", 8, "bold"))
            return
        kind = self.kind
        if kind == "inset":
            height = 40
            top = 7 if self.value == "12" else 14
            x, y = center - 79, 24
            self.create_rectangle(x, y, x + 158, 109, fill="#272c3e", outline="")
            self.create_rectangle(x, y, x + 158, y + height, fill="#171923", outline="")
            self.create_text(x + 16, y + top + 5, text="09:41", fill=INK, anchor="w", font=("Segoe UI", 8, "bold"))
            self.create_rectangle(x + 124, y + top + 2, x + 141, y + top + 9, fill=GREEN, outline="")
            for offset, size in enumerate((3, 5, 8)):
                bar = x + 107 + 4 * offset
                self.create_rectangle(bar, y + top + 9 - size, bar + 2, y + top + 9, fill=INK, outline="")
            self.create_rectangle(x + 14, y + height + 12, x + 100, y + height + 17, fill=CYAN, outline="")
        elif kind in ("window", "transition", "duration"):
            self.draw_motion(center, phase)
        elif kind == "battery":
            self.draw_battery(center)
        else:
            self.draw_screen(center)

    def draw_battery(self, center):
        x = center - 60
        self.create_rectangle(x, 38, x + 120, 80, fill="#202b3e", outline="")
        self.create_text(x + 13, 58, text="09:41", fill=INK, anchor="w", font=("Segoe UI", 10, "bold"))
        if self.value == "fill":
            self.create_rectangle(x + 69, 51, x + 106, 65, fill="#bdedcb", outline="")
            self.create_text(x + 87, 58, text="68", fill="#193e38", font=("Segoe UI", 7, "bold"))
        else:
            self.create_rectangle(x + 69, 51, x + 106, 65, outline="#bdedcb", width=1)
            self.create_rectangle(x + 72, 54, x + 94, 62, outline="", fill="#bdedcb")
        self.create_rectangle(x + 107, 55, x + 110, 61, fill="#bdedcb", outline="")

    def draw_motion(self, center, phase):
        x, y = center - 77, 20
        self.create_rectangle(x, y, x + 154, 101, fill="#31304a", outline="")
        if self.kind == "transition":
            x += 94 * (1 - phase)
        elif self.kind == "window":
            y += 42 * (1 - phase)
        width = 126 if self.kind != "duration" else 70 + 56 * phase
        self.create_rectangle(x + 13, y + 9, x + 13 + width, min(y + 72, 108), fill=PAPER, outline="")
        self.create_rectangle(x + 23, y + 20, x + 23 + min(width - 20, 52), y + 25, fill=GREEN, outline="")
        self.create_rectangle(x + 23, y + 35, x + 13 + width - 10, y + 40, fill=CYAN, outline="")

    def draw_screen(self, center):
        x = center - 36
        brightness = "#6253a1" if self.value == "1" else "#302746"
        screen = "#080a10" if self.kind == "timeout" and self.value == "30000" else brightness
        self.create_rectangle(x, 9, x + 72, 110, fill="#4c4567", outline="")
        self.create_rectangle(x + 4, 13, x + 68, 105, fill=screen, outline="")
        if self.kind == "timeout":
            if self.value != "30000":
                self.create_text(x + 36, 57, text="00:45", fill=INK, font=("Segoe UI", 13, "bold"))
        elif self.kind == "brightness":
            self.create_oval(x + 26, 34, x + 46, 54, fill="#f2d284", outline="")
            for dx, dy in ((0, -17), (0, 17), (-17, 0), (17, 0)):
                self.create_line(x + 36 + dx * .8, 44 + dy * .8, x + 36 + dx, 44 + dy, fill="#f2d284", width=2)
            self.create_rectangle(x + 14, 77, x + 58, 83, fill="#dcefe1", outline="")
            self.create_rectangle(x + 14, 77, x + (48 if self.value == "1" else 34), 83, fill=GREEN, outline="")
        else:
            for i, color in enumerate((PINK, CYAN, GREEN)):
                left = x + 10 + i * 18
                self.create_rectangle(left, 85, left + 14, 99, fill=color, outline="")
            if self.value == "1":
                self.create_oval(x + 17, 52, x + 51, 72, fill=INK, outline="")
                self.create_line(x + 42, 59, x + 47, 42, fill=INK, width=8)
                self.create_oval(x + 44, 35, x + 55, 47, fill=INK, outline="")
                self.create_polygon(x + 53, 38, x + 62, 42, x + 53, 45, fill="#efb653")
