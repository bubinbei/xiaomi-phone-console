"""Tk interface for browsing and previewing phone settings."""

import time
import tkinter as tk
from base64 import b64encode
from pathlib import Path
from tkinter import ttk


BG = "#f2f5f2"
PAPER = "#ffffff"
INK = "#152923"
MUTED = "#516961"
LINE = "#d9e3dd"
GREEN = "#13694f"
SELECT = "#d9eee2"
MEDIA = Path(__file__).resolve().parent / "gallery_media"


class Workspace(tk.Frame):
    def __init__(self, parent):
        super().__init__(parent, bg=BG)
        self.rail = tk.Frame(self, bg="#e8efeb", width=224)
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
            button.configure(bg="#bddfcf", fg="#103e31")
            for existing in self.pages.values():
                existing.pack_forget()
            self.pages[page].pack(fill="both", expand=True)
            if action:
                self.after_idle(action)

        button = tk.Button(self.rail, text=label, command=show, anchor="w", relief="flat",
                           bg=self.rail["bg"], fg=INK, activebackground=SELECT,
                           activeforeground=INK, font=("Segoe UI", 11), padx=13, pady=9,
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
        card = tk.Frame(self.feed, bg=PAPER, highlightbackground=LINE, highlightthickness=1,
                        padx=17, pady=13)
        card.pack(fill="x", pady=(0, 12))
        tk.Label(card, text=title, bg=PAPER, fg=INK, font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
        tk.Label(card, text=detail, bg=PAPER, fg=MUTED, font=("Segoe UI", 10), anchor="w").pack(fill="x", pady=(3, 10))
        return card

    def setting(self, title, detail, kind, options, value, actual, apply, undo, capture):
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
            choose = ttk.Radiobutton(variant, text=name, value=number, variable=value)
            choose.pack(fill="x", pady=(3, 0))

            def preview(_event=None, selected=number, scene=picture):
                value.set(selected)
                scene.play()

            picture.bind("<Button-1>", preview)
            choose.configure(command=preview)

            def border(*_args, selected=number, scene=picture):
                scene.configure(highlightbackground=GREEN if value.get() == selected else LINE)

            value.trace_add("write", border)
            border()

        tools = tk.Frame(card, bg=PAPER)
        tools.pack(fill="x", pady=(9, 0))
        tk.Label(tools, textvariable=actual, font=("Segoe UI", 9), bg=PAPER, fg=MUTED).pack(side="left")
        ttk.Button(tools, text="Вернуть", command=undo).pack(side="right", padx=(5, 0))
        ttk.Button(tools, text="Применить", style="Accent.TButton", command=apply).pack(side="right")
        if kind not in ("brightness", "goose"):
            ttk.Entry(tools, textvariable=value, width=7).pack(side="right", padx=(3, 8))
            tk.Label(tools, text="мс" if kind == "timeout" else "×" if kind in ("window", "transition", "duration") else "Значение",
                     bg=PAPER, fg=MUTED, font=("Segoe UI", 9)).pack(side="right")

        def capture_variant():
            number = value.get()
            capture(number if number in pictures else None,
                    lambda data: pictures[number].show_capture(data))

        ttk.Button(card, text="Снять выбранный вариант", command=capture_variant).pack(anchor="w", pady=(6, 0))


class Demo(tk.Canvas):
    def __init__(self, parent, kind, number, source=None):
        super().__init__(parent, height=119, width=165, bd=0, highlightthickness=2,
                         highlightbackground=LINE, bg="#edf4ee", cursor="hand2")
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
        if kind in ("height", "inset"):
            height = 28 if (kind == "height" and self.value == "99") else 40
            top = 7 if (kind == "inset" and self.value == "12") else 14
            x, y = center - 79, 24
            self.create_rectangle(x, y, x + 158, 109, fill="#bcd6ca", outline="")
            self.create_rectangle(x, y, x + 158, y + height, fill="#193e38", outline="")
            self.create_text(x + 16, y + top + 5, text="09:41", fill=PAPER, anchor="w", font=("Segoe UI", 8, "bold"))
            self.create_rectangle(x + 124, y + top + 2, x + 141, y + top + 9, fill="#bdedcb", outline="")
            for offset, size in enumerate((3, 5, 8)):
                bar = x + 107 + 4 * offset
                self.create_rectangle(bar, y + top + 9 - size, bar + 2, y + top + 9, fill=PAPER, outline="")
            self.create_rectangle(x + 14, y + height + 12, x + 100, y + height + 17, fill="#80aa99", outline="")
        elif kind in ("window", "transition", "duration"):
            self.draw_motion(center, phase)
        elif kind == "battery":
            self.draw_battery(center)
        else:
            self.draw_screen(center)

    def draw_battery(self, center):
        x = center - 60
        self.create_rectangle(x, 38, x + 120, 80, fill="#193e38", outline="")
        self.create_text(x + 13, 58, text="09:41", fill=PAPER, anchor="w", font=("Segoe UI", 10, "bold"))
        if self.value == "fill":
            self.create_rectangle(x + 69, 51, x + 106, 65, fill="#bdedcb", outline="")
            self.create_text(x + 87, 58, text="68", fill="#193e38", font=("Segoe UI", 7, "bold"))
        else:
            self.create_rectangle(x + 69, 51, x + 106, 65, outline="#bdedcb", width=1)
            self.create_rectangle(x + 72, 54, x + 94, 62, outline="", fill="#bdedcb")
        self.create_rectangle(x + 107, 55, x + 110, 61, fill="#bdedcb", outline="")

    def draw_motion(self, center, phase):
        x, y = center - 77, 20
        self.create_rectangle(x, y, x + 154, 101, fill="#b6cfc4", outline="")
        if self.kind == "transition":
            x += 94 * (1 - phase)
        elif self.kind == "window":
            y += 42 * (1 - phase)
        width = 126 if self.kind != "duration" else 70 + 56 * phase
        self.create_rectangle(x + 13, y + 9, x + 13 + width, min(y + 72, 108), fill=PAPER, outline="")
        self.create_rectangle(x + 23, y + 20, x + 23 + min(width - 20, 52), y + 25, fill=GREEN, outline="")
        self.create_rectangle(x + 23, y + 35, x + 13 + width - 10, y + 40, fill="#c4dcd0", outline="")

    def draw_screen(self, center):
        x = center - 36
        brightness = "#a8d7bb" if self.value == "1" else "#457b69"
        screen = "#102720" if self.kind == "timeout" and self.value == "30000" else brightness
        self.create_rectangle(x, 9, x + 72, 110, fill="#193e38", outline="")
        self.create_rectangle(x + 4, 13, x + 68, 105, fill=screen, outline="")
        if self.kind == "timeout":
            if self.value != "30000":
                self.create_text(x + 36, 57, text="00:45", fill=PAPER, font=("Segoe UI", 13, "bold"))
        elif self.kind == "brightness":
            self.create_oval(x + 26, 34, x + 46, 54, fill="#f2d284", outline="")
            for dx, dy in ((0, -17), (0, 17), (-17, 0), (17, 0)):
                self.create_line(x + 36 + dx * .8, 44 + dy * .8, x + 36 + dx, 44 + dy, fill="#f2d284", width=2)
            self.create_rectangle(x + 14, 77, x + 58, 83, fill="#dcefe1", outline="")
            self.create_rectangle(x + 14, 77, x + (48 if self.value == "1" else 34), 83, fill=GREEN, outline="")
        else:
            for i, color in enumerate(("#f0ca7a", "#e8eee8", "#a8d7bb")):
                left = x + 10 + i * 18
                self.create_rectangle(left, 85, left + 14, 99, fill=color, outline="")
            if self.value == "1":
                self.create_oval(x + 17, 52, x + 51, 72, fill=PAPER, outline="")
                self.create_line(x + 42, 59, x + 47, 42, fill=PAPER, width=8)
                self.create_oval(x + 44, 35, x + 55, 47, fill=PAPER, outline="")
                self.create_polygon(x + 53, 38, x + 62, 42, x + 53, 45, fill="#efb653")
