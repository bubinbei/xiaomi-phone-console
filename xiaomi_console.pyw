"""Локальный USB-пульт для Xiaomi 15. Python 3.10+ и Android Platform-Tools."""

import base64
import json
import os
import re
import shutil
import subprocess
import time
import tkinter as tk
import uuid
import webbrowser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from gallery import BG, CYAN, GREEN, INK, LINE, MUTED, PAPER, PINK, Demo, Gallery, Workspace
from settings_catalog import EXTRA


ROOT = Path(__file__).resolve().parent
ADB_CANDIDATES = (
    ROOT / "platform-tools" / "adb.exe",
    ROOT.parent / "work" / "platform-tools" / "adb.exe",
)
CONTROLS = {
    ("system", "desktop_goose_enable"): ("Гусь на рабочем столе", 0, 1),
    ("global", "custom_status_bar_height"): ("Высота строки состояния", 90, 140),
    ("system", "custom_status_bar_top"): ("Верхний отступ значков", 0, 30),
}
STANDARD = {
    ("system", "screen_off_timeout"): ("Тайм-аут экрана, мс", 15000, 600000),
    ("system", "screen_brightness_mode"): ("Автояркость", 0, 1),
    ("global", "window_animation_scale"): ("Анимация окон", 0, 10),
    ("global", "transition_animation_scale"): ("Переходы между окнами", 0, 10),
    ("global", "animator_duration_scale"): ("Длительность анимаций", 0, 10),
}
EXAMPLES = {
    "screen_off_timeout": ("Тайм-аут экрана", "Что видно через 45 секунд без касаний.", "timeout",
                           (("30000", "30 секунд"), ("120000", "2 минуты"))),
    "screen_brightness_mode": ("Автояркость", "Ручной уровень или реакция на свет вокруг телефона.", "brightness",
                               (("0", "Вручную"), ("1", "Автоматически"))),
    "window_animation_scale": ("Открытие окон", "Щёлкни по изображению, чтобы увидеть открытие окна.", "window",
                               (("0.0", "Без анимации"), ("2.0", "Масштаб 2×"))),
    "transition_animation_scale": ("Переход между окнами", "Как новый экран появляется поверх предыдущего.", "transition",
                                   (("0.0", "Мгновенно"), ("2.0", "Масштаб 2×"))),
    "animator_duration_scale": ("Длительность движения", "Ускорение и замедление анимаций элементов.", "duration",
                                (("0.5", "Быстрее · 0,5×"), ("2.0", "Медленнее · 2×"))),
    "desktop_goose_enable": ("Гусь на рабочем столе", "Персонаж Turbo OS поверх рабочего стола.", "goose",
                             (("0", "Без гуся"), ("1", "С гусем"))),
    "custom_status_bar_height": ("Высота строки состояния", "Размер верхней полосы с часами и индикаторами.", "height",
                                 (("99", "Компактная · 99"), ("123", "Высокая · 123"))),
    "custom_status_bar_top": ("Отступ значков сверху", "Положение значков внутри строки состояния.", "inset",
                              (("12", "Ближе к краю · 12"), ("30", "Ниже · 30"))),
}
SECTIONS = {
    "Экран": "DISPLAY_SETTINGS", "Звук": "SOUND_SETTINGS", "Wi-Fi": "WIFI_SETTINGS",
    "Bluetooth": "BLUETOOTH_SETTINGS", "Батарея": "BATTERY_SAVER_SETTINGS",
    "Уведомления": "NOTIFICATION_SETTINGS", "Приложения": "APPLICATION_SETTINGS",
    "Специальные возможности": "ACCESSIBILITY_SETTINGS", "Дата и время": "DATE_SETTINGS",
    "Языки": "LOCALE_SETTINGS", "Клавиатура и способы ввода": "INPUT_METHOD_SETTINGS",
    "Хранилище": "INTERNAL_STORAGE_SETTINGS", "Передача данных": "DATA_USAGE_SETTINGS",
    "Точка доступа": "TETHER_SETTINGS", "NFC": "NFC_SETTINGS", "VPN": "VPN_SETTINGS",
    "Геолокация": "LOCATION_SOURCE_SETTINGS", "Режим «Не беспокоить»": "ZEN_MODE_SETTINGS",
    "О телефоне": "DEVICE_INFO_SETTINGS", "Для разработчиков": "APPLICATION_DEVELOPMENT_SETTINGS",
    "Все настройки": "SETTINGS",
}
AWAKE_KEY = ("global", "stay_on_while_plugged_in")
HEIGHT_KEY = ("global", "custom_status_bar_height")
STATE_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "XiaomiPhoneConsole"
AWAKE_FILE = STATE_DIR / "screen-sessions.json"
PACKAGE = re.compile(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+\Z")
FOLDERS = ("DCIM", "Pictures", "Movies", "Download", "Documents")
PROJECTS = (
    ("scrcpy", "Зеркалирование, управление и запись экрана · Apache-2.0", "https://github.com/Genymobile/scrcpy"),
    ("Perfetto", "Запись системной трассы и её просмотр · Apache-2.0", "https://perfetto.dev/"),
    ("ADB Vault", "Референс для работы с приложениями и файлами", "https://github.com/vaulthunt3r/ADB-Vault"),
    ("Zenless Zone Zero", "Референс палитры и типографики", "https://zenless.hoyoverse.com/"),
)
PERFETTO_UI = "https://ui.perfetto.dev/"


def find_scrcpy():
    portable = sorted((STATE_DIR / "tools").glob("scrcpy-win64-v*/scrcpy.exe"), reverse=True)
    candidates = (ROOT / "scrcpy" / "scrcpy.exe", *portable)
    return next((str(path) for path in candidates if path.is_file()), shutil.which("scrcpy"))


def cpu_seconds(value):
    """Parse the cumulative CPU TIME column, not elapsed process lifetime."""
    days, dash, clock = value.partition("-")
    if not dash:
        days, clock = "0", days
    fields = clock.split(":")
    if len(fields) not in (2, 3):
        raise ValueError(value)
    total = sum(float(field) * 60**i for i, field in enumerate(reversed(fields)))
    return int(days) * 86400 + total


def parse_processes(output):
    processes = {}
    for line in output.splitlines():
        fields = line.strip().split(maxsplit=3)
        if len(fields) != 4 or not fields[0].isdigit():
            continue
        pid, uid, elapsed, args = fields
        name = args.split()[0]
        try:
            processes[(pid, uid, name)] = cpu_seconds(elapsed)
        except ValueError:
            continue
    if not processes:
        raise RuntimeError("Android не вернул читаемые счётчики CPU.")
    return processes


class Phone:
    def __init__(self):
        self.adb = next((str(path) for path in ADB_CANDIDATES if path.is_file()),
                        shutil.which("adb"))
        self.serial = None

    def command(self, *args, timeout=16, binary=False):
        if not self.adb:
            raise RuntimeError("Укажи adb.exe кнопкой «Выбрать ADB».")
        try:
            result = subprocess.run(
                [self.adb, *args], capture_output=True, timeout=timeout,
                encoding=None if binary else "utf-8", errors=None if binary else "replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Телефон не ответил вовремя. Проверь USB-подключение.") from exc
        if result.returncode:
            error = result.stderr or result.stdout
            if binary:
                error = error.decode("utf-8", errors="replace")
            raise RuntimeError(error.strip() or "Ошибка ADB.")
        return result.stdout if binary else result.stdout.strip()

    def connect(self):
        serial = self.usb_serial()
        if not serial:
            raise RuntimeError("Подключи один Android по USB и подтверди отладку на телефоне.")
        self.serial = serial
        return self.shell("getprop", "ro.product.device"), self.shell("getprop", "ro.build.version.incremental")

    def usb_serial(self):
        try:
            if self.command("-d", "get-state", timeout=3) == "device":
                return self.command("-d", "get-serialno", timeout=3)
        except RuntimeError:
            pass
        return None

    def keep_awake(self, start):
        if not self.serial or self.usb_serial() != self.serial:
            raise RuntimeError("Подключи выбранный телефон по USB.")
        sessions = self.screen_sessions()
        current = self.shell("settings", "get", *AWAKE_KEY)
        existing = sessions.get(self.serial)
        if not start:
            if not existing:
                return "Пульт не включал режим экрана на этом телефоне."
            return self.restore_awake(self.serial, sessions, current)
        if existing and current == existing["applied"]:
            if existing["until"] > time.time():
                minutes = max(1, int((existing["until"] - time.time() + 59) // 60))
                return f"Режим экрана уже активен, осталось около {minutes} мин."
            self.restore_awake(self.serial, sessions, current)
            current = self.shell("settings", "get", *AWAKE_KEY)
        if current != "null" and not re.fullmatch(r"\d{1,8}", current):
            raise RuntimeError("Android вернул неизвестное значение режима экрана.")
        mask = 0 if current == "null" else int(current)
        if mask & 2:
            if sessions.pop(self.serial, None):
                self.save_screen_sessions(sessions)
            return "Android уже настроен держать экран включённым при USB-питании."
        value = str(mask | 2)
        sessions[self.serial] = {"original": current, "applied": value, "until": time.time() + 3600}
        self.save_screen_sessions(sessions)
        self.shell("settings", "put", *AWAKE_KEY, value)
        if self.shell("settings", "get", *AWAKE_KEY) != value:
            raise RuntimeError("Android не подтвердил режим экрана.")
        return "Включён режим экрана на 60 минут при USB-питании."

    def screen_sessions(self):
        try:
            return json.loads(AWAKE_FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}

    def save_screen_sessions(self, sessions):
        AWAKE_FILE.parent.mkdir(parents=True, exist_ok=True)
        draft = AWAKE_FILE.with_suffix(".tmp")
        draft.write_text(json.dumps(sessions), encoding="utf-8")
        draft.replace(AWAKE_FILE)

    def restore_awake(self, serial, sessions, current):
        entry = sessions[serial]
        if current == entry["applied"]:
            original = entry["original"]
            if original == "null":
                self.command("-s", serial, "shell", "settings", "delete", *AWAKE_KEY)
            else:
                if not re.fullmatch(r"\d{1,8}", original):
                    raise RuntimeError("Не удалось прочитать исходное значение режима экрана.")
                self.command("-s", serial, "shell", "settings", "put", *AWAKE_KEY, original)
            if self.command("-s", serial, "shell", "settings", "get", *AWAKE_KEY) != original:
                raise RuntimeError("Android не подтвердил возврат режима экрана.")
            result = "Исходный режим экрана восстановлен."
        else:
            result = "Режим экрана уже изменён на телефоне. Текущее значение сохранено."
        sessions.pop(serial)
        self.save_screen_sessions(sessions)
        return result

    def check_awake(self, previous, serial, *, closing=False):
        sessions = self.screen_sessions()
        entry = sessions.get(serial)
        if entry and (closing or entry["until"] <= time.time() or previous != serial):
            current = self.command("-s", serial, "shell", "settings", "get", *AWAKE_KEY)
            return self.restore_awake(serial, sessions, current)
        return None

    def screenshot(self):
        if not self.serial:
            raise RuntimeError("Сначала подключи телефон.")
        data = self.command("-s", self.serial, "exec-out", "screencap", "-p", binary=True)
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("Android не вернул снимок экрана.")
        return data

    def trace_cpu(self, seconds, destination):
        if not self.serial or seconds not in (10, 20, 30):
            raise RuntimeError("Подключи телефон и выбери длительность записи.")
        remote = f"/data/misc/perfetto-traces/neon-{uuid.uuid4().hex}.perfetto-trace"
        draft = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.tmp")
        try:
            self.shell("perfetto", "-o", remote, "-t", f"{seconds}s", "sched", "freq", "idle", "am",
                       timeout=seconds + 30)
            self.command("-s", self.serial, "pull", remote, str(draft), timeout=70)
            if not draft.is_file() or not draft.stat().st_size:
                raise RuntimeError("Телефон не вернул файл трассы.")
            draft.replace(destination)
            return destination
        finally:
            draft.unlink(missing_ok=True)
            try:
                self.shell("rm", "-f", remote, timeout=5)
            except RuntimeError:
                pass

    def status_height_snapshot(self, trial=None):
        value = self.read_controls()[HEIGHT_KEY]
        self.shell("am", "start", "-W", "-a", "android.settings.DISPLAY_SETTINGS")
        changed = trial is not None and value != str(trial)
        try:
            if changed and self.set_control(HEIGHT_KEY, str(trial)) != str(trial):
                raise RuntimeError("Android не подтвердил пробное значение высоты.")
            for _ in range(5):
                time.sleep(.24)
                state = self.shell("dumpsys", "window", "displays")
                focused = re.search(r"mCurrentFocus=.*\bcom\.android\.settings/", state)
                edge = re.search(r"type=statusBars frame=\[0,0\]\[\d+,(\d+)\] visible=true", state)
                if focused and edge:
                    pixels = int(edge[1])
                    setting = trial if trial is not None else int(value) if value.isdecimal() else pixels
                    result = self.screenshot(), pixels, setting
                    break
            else:
                raise RuntimeError("Разблокируй телефон и повтори съёмку верхней строки.")
        finally:
            if changed:
                if self.set_control(HEIGHT_KEY, value) != value:
                    raise RuntimeError("Не удалось подтвердить возврат исходной высоты строки состояния.")
        return result

    def shell(self, *args, timeout=16):
        if not self.serial:
            raise RuntimeError("Сначала нажми «Подключиться».")
        # All dynamic shell arguments are package IDs or numeric settings validated by callers.
        return self.command("-s", self.serial, "shell", *args, timeout=timeout)

    def read_controls(self):
        if self.shell("getprop", "ro.product.device") != "dada" or "package:" not in self.shell("pm", "path", "com.turbo.settings"):
            raise RuntimeError("Эти настройки доступны на Xiaomi 15 dada с Turbo OS.")
        return {key: self.shell("settings", "get", *key) for key in CONTROLS}

    def set_control(self, key, value):
        if key in CONTROLS:
            self.read_controls()
        elif key not in STANDARD and key not in EXTRA:
            raise ValueError(key)
        if value == "null":
            self.shell("settings", "delete", *key)
        else:
            if not re.fullmatch(r"-?\d+(?:\.\d+)?", value):
                raise ValueError(value)
            self.shell("settings", "put", *key, value)
        return self.shell("settings", "get", *key)

    def packages(self):
        rows = self.shell("pm", "list", "packages", "--user", "0", "-3", "-U")
        return sorted(match.group(1) for line in rows.splitlines()
                      if (match := re.match(r"package:([^\s]+)", line)))

    def app_action(self, action, package):
        if not PACKAGE.fullmatch(package) or package not in self.packages():
            raise RuntimeError("Выбери обычное приложение из списка.")
        if action == "stop":
            self.shell("am", "force-stop", "--user", "0", package)
        else:
            self.shell("am", "start", "-a", "android.settings.APPLICATION_DETAILS_SETTINGS",
                       "-d", "package:" + package)

    def settings_nodes(self):
        path = f"/data/local/tmp/xiaomi-console-{os.getpid()}.xml"
        try:
            self.shell("uiautomator", "dump", path, timeout=9)
            return list(ET.fromstring(self.shell("cat", path)).iter("node"))
        finally:
            self.shell("rm", "-f", path)

    def open_turbo_icons(self):
        self.read_controls()
        self.shell("am", "start", "-a", "android.settings.SETTINGS", "-f", "0x10008000")
        for target in ("Модификации TURBO", "Иконки элементов"):
            for attempt in range(6):
                nodes = self.settings_nodes()
                visible = [node for node in nodes if node.get("package") == "com.android.settings"]
                if not visible:
                    raise RuntimeError("Разблокируй экран, затем повтори открытие меню.")
                row = next((node for node in visible if node.get("text") == target), None)
                if row is not None:
                    x1, y1, x2, y2 = bounds(row)
                    self.shell("input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))
                    break
                scroll = next((n for n in visible if n.get("scrollable") == "true"
                               and n.get("class", "").endswith(("RecyclerView", "ScrollView", "ListView"))), None)
                if scroll is None or attempt == 5:
                    raise RuntimeError(f"Пункт «{target}» не найден. Открой его вручную в настройках.")
                x1, y1, x2, y2 = bounds(scroll)
                x = str((x1 + x2) // 2)
                self.shell("input", "swipe", x, str(y2 - 100), x, str(y1 + 160), "500")
        labels = {node.get("text") for node in self.settings_nodes()}
        if "Стиль иконки Батареи" not in labels:
            raise RuntimeError("Телефон не открыл настройки стилей. Проверь разрешение на управление по USB.")

    def storage(self):
        raw = self.shell("df", "-h", "/data", "/sdcard")
        volumes = []
        for line in raw.splitlines()[1:]:
            fields = line.split()
            if len(fields) >= 6:
                volumes.append((fields[-1], fields[1], fields[2], fields[3], fields[4]))
        if not volumes:
            raise RuntimeError("Android не вернул данные о хранилище.")
        return volumes

    def copy_folder(self, name, target):
        if name not in FOLDERS:
            raise ValueError(name)
        dest = Path(target) / ("Xiaomi15_" + name + "_" + time.strftime("%Y%m%d_%H%M%S"))
        dest.mkdir(exist_ok=False)
        self.command("-s", self.serial, "pull", "/sdcard/" + name + "/.", str(dest), timeout=900)
        return dest

    def files(self, folder):
        if folder not in FOLDERS:
            raise ValueError(folder)
        entries = self.shell("ls", "-1Ap", "/sdcard/" + folder)
        return [entry for entry in entries.splitlines() if entry and entry.isprintable()]

    def copy_file(self, folder, name, destination):
        if not self.serial or folder not in FOLDERS or not name or name in (".", "..") or "/" in name:
            raise RuntimeError("Выбери файл из списка подключённого телефона.")
        self.command("-s", self.serial, "pull", f"/sdcard/{folder}/{name}", destination, timeout=300)


def bounds(node):
    return tuple(map(int, re.findall(r"\d+", node.get("bounds", ""))))


class Console:
    def __init__(self, window):
        self.window = window
        self.phone = Phone()
        self.scrcpy = find_scrcpy()
        self.screen_process = None
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.busy = False
        self.recording = False
        self.previous = None
        self.samples = []
        self.record_start = None
        self.sample_timer = None
        self.before = {}
        self.packages = []
        self.images = {}
        self.usb_seen = None
        self.auto_attempted = None
        self.auto_awake = tk.BooleanVar()
        self.values = {}
        self.standard_values = {}
        self.extra_values = {}
        self.current = {key: tk.StringVar() for key in (*STANDARD, *CONTROLS, *EXTRA)}
        self.changed = {key: tk.BooleanVar() for key in self.current}

        window.title("NEON DADA · Пульт Android")
        window.geometry("1120x780")
        window.minsize(880, 640)
        window.configure(bg=BG)
        window.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", background=PAPER, foreground=INK, bordercolor=LINE, lightcolor=PAPER, darkcolor=PAPER,
                        fieldbackground="#12141c", selectbackground="#363352", selectforeground=INK,
                        troughcolor=BG, insertcolor=INK, arrowcolor=INK)
        style.configure("TButton", padding=(10, 7), background="#282b37", foreground=INK,
                        bordercolor=LINE, lightcolor="#282b37", darkcolor="#282b37", relief="flat")
        style.map("TButton", background=[("active", "#393b50")])
        style.configure("Accent.TButton", background=GREEN, foreground=BG, bordercolor=GREEN,
                        lightcolor=GREEN, darkcolor=GREEN)
        style.map("Accent.TButton", background=[("active", "#ebff91")], foreground=[("active", BG)])
        style.configure("SegmentActive.TButton", background=CYAN, foreground=BG, bordercolor=CYAN,
                        lightcolor=CYAN, darkcolor=CYAN)
        style.map("SegmentActive.TButton", background=[("active", CYAN)], foreground=[("active", BG)])
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=INK, font=("Segoe UI", 10))
        style.configure("TCheckbutton", background=PAPER, foreground=INK)
        style.map("TCheckbutton", background=[("active", PAPER)])
        style.map("TCombobox", fieldbackground=[("readonly", "#12141c")], foreground=[("readonly", INK)])
        style.configure("Treeview", rowheight=27, font=("Segoe UI", 10), background=PAPER, fieldbackground=PAPER)

        header = tk.Frame(window, bg=PAPER, padx=21, pady=12)
        header.pack(fill="x")
        tk.Label(header, text="NEON DADA", bg=GREEN, fg=BG, padx=9, pady=3,
                 font=("Segoe UI Black", 16, "bold italic")).pack(side="left")
        self.connection = tk.StringVar(value="USB не подключён")
        tk.Label(header, textvariable=self.connection, bg=PAPER, fg=CYAN,
                 font=("Consolas", 10, "bold"), padx=16).pack(side="left")
        ttk.Button(header, text="Подключиться", style="Accent.TButton", command=self.connect).pack(side="right")
        ttk.Button(header, text="Выбрать ADB", command=self.choose_adb).pack(side="right", padx=8)
        self.note = tk.StringVar(value="Для применения настроек подключи телефон и разреши USB-отладку.")
        tk.Label(window, textvariable=self.note, bg=PAPER, fg=MUTED, anchor="w", padx=22,
                 pady=8, wraplength=820, justify="left").pack(side="bottom", fill="x")

        workspace = Workspace(window)
        workspace.pack(fill="both", expand=True)
        self.make_gallery(workspace)
        self.make_preview(workspace)
        self.make_storage(workspace)
        self.make_apps(workspace)
        self.make_cpu(workspace)
        self.make_screen_tools(workspace)
        self.make_credits(workspace)
        workspace.title("НАСТРОЙКИ")
        for label in ("Галерея", "Экран", "Анимации", "Turbo OS", "Ещё настройки"):
            workspace.link(label, "Галерея", lambda name=label: self.gallery.jump(name))
        workspace.title("ИНСТРУМЕНТЫ")
        for label in ("Живой экран", "До / После", "Хранилище", "Приложения", "CPU", "О проекте"):
            workspace.link(label, label)
        workspace.buttons["Галерея"].invoke()
        self.window.after(1500, self.poll_usb)

    def task(self, action, callback, *, quiet=False, failure=None):
        if self.busy:
            if not quiet:
                self.note.set("Дождись завершения текущей команды.")
            return False
        self.busy = True
        future = self.pool.submit(action)

        def finish():
            if not future.done():
                self.window.after(85, finish)
                return
            self.busy = False
            try:
                result = future.result()
            except Exception as exc:
                self.note.set(str(exc))
                if failure:
                    failure()
            else:
                callback(result)

        self.window.after(85, finish)
        return True

    def choose_adb(self):
        if self.busy or self.recording:
            return
        path = filedialog.askopenfilename(title="Выбери adb.exe", filetypes=[("ADB", "adb.exe")])
        if path:
            self.phone.adb = path
            self.connect()

    def connect(self, *, automatic=False):
        if self.busy:
            return
        if self.recording:
            self.stop_cpu()

        def action():
            device, build = self.phone.connect()
            standard = {key: self.phone.shell("settings", "get", *key) for key in (*STANDARD, *EXTRA)}
            turbo = {}
            if device == "dada":
                try:
                    turbo = self.phone.read_controls()
                except RuntimeError:
                    pass
            return device, build, standard, turbo

        def connected(result):
            self.before.clear()
            self.packages.clear()
            self.apps_list.delete(0, tk.END)
            self.file_list.delete(0, tk.END)
            self.listed_folder = None
            self.samples.clear()
            self.draw()
            self.clear_preview()
            for key, current in self.current.items():
                current.set("")
                self.changed[key].set(False)
            for key, value in result[2].items():
                fields = self.extra_values if key in EXTRA else self.standard_values
                fields[key].set("" if value == "null" else value)
                self.current[key].set(value)
            for key, field in self.values.items():
                value = result[3].get(key, "")
                field.set("" if value == "null" else value)
                if value:
                    self.current[key].set(value)
            self.connection.set(f"USB · {result[0]}")
            self.note.set(f"Подключён {result[0]} · {result[1]}")
            if automatic or self.auto_awake.get():
                self.auto_attempted = self.phone.serial
                self.change_awake(True)

        self.task(action, connected, failure=lambda: self.connection.set("USB не подключён"))

    def poll_usb(self):
        previous = self.usb_seen

        def detect():
            serial = self.phone.usb_serial()
            return serial, self.phone.check_awake(previous, serial) if serial else None

        def observed(result):
            serial, message = result
            self.usb_seen = serial
            if message:
                self.note.set(message)
            if not serial:
                self.auto_attempted = None
            elif self.auto_awake.get() and serial != self.auto_attempted:
                self.auto_attempted = serial
                self.connect(automatic=True)

        if self.phone.adb and not self.busy and (self.auto_awake.get() or AWAKE_FILE.exists()):
            self.task(detect, observed, quiet=True)
        self.window.after(2500, self.poll_usb)

    def toggle_auto_awake(self):
        self.auto_attempted = None

    def change_awake(self, start):
        def done(message):
            if start:
                self.usb_seen = self.phone.serial
            self.note.set(message)
        self.task(lambda: self.phone.keep_awake(start), done)

    def make_gallery(self, workspace):
        gallery = self.gallery = Gallery(workspace.content)
        workspace.add(gallery, text="Галерея")
        hero = tk.Canvas(gallery.feed, height=116, bg="#191c28", highlightthickness=0)
        hero.pack(fill="x", pady=(0, 7))

        def draw_hero(event):
            width = event.width
            hero.delete("all")
            hero.create_polygon(width - 248, 116, width - 113, 0, width, 0, width, 116,
                                fill="#332553", outline="")
            for x in range(width - 152, width + 120, 27):
                hero.create_line(x - 110, 116, x + 24, 0, fill="#574273", width=2)
            hero.create_polygon(width - 164, 116, width - 31, 0, width - 13, 0, width - 146, 116,
                                fill=PINK, outline="")
            hero.create_rectangle(0, 0, 5, 116, fill=GREEN, outline="")
            hero.create_text(23, 40, text="Галерея настроек", anchor="w", fill=INK,
                             font=("Segoe UI Black", 24, "bold italic"))
            hero.create_text(25, 82, text="Выбери вариант и сравни его с текущим.", anchor="w",
                             fill=CYAN, font=("Segoe UI", 10, "bold"))

        hero.bind("<Configure>", draw_hero)
        gallery.heading("Экран")
        awake = gallery.panel("Не выключать экран при USB-питании", "Действует 60 минут. Оставь пульт открытым для возврата настройки.")
        buttons = tk.Frame(awake, bg=PAPER)
        buttons.pack(anchor="w")
        ttk.Button(buttons, text="Начать 60 минут", style="Accent.TButton",
                   command=lambda: self.change_awake(True)).pack(side="left", padx=(0, 7))
        ttk.Button(buttons, text="Остановить", command=lambda: self.change_awake(False)).pack(side="left")
        ttk.Checkbutton(buttons, text="При подключении по USB", variable=self.auto_awake,
                        command=self.toggle_auto_awake).pack(side="left", padx=(13, 0))
        sections = {"Экран": list(STANDARD)[:2], "Анимации": list(STANDARD)[2:],
                    "Turbo OS": [HEIGHT_KEY, *(key for key in CONTROLS if key != HEIGHT_KEY)]}
        for section, keys in sections.items():
            if section != "Экран":
                gallery.heading(section)
            for key in keys:
                title, detail, kind, options = EXAMPLES[key[1]]
                value = tk.StringVar()
                controls = self.values if key in CONTROLS else self.standard_values
                controls[key] = value
                if key == HEIGHT_KEY:
                    self.status_height = gallery.status_height(value, self.comparison(HEIGHT_KEY), self.refresh_status_height,
                                                               lambda: self.refresh_status_height(trial=True),
                                                               lambda: self.update_setting(HEIGHT_KEY),
                                                               lambda: self.update_setting(HEIGHT_KEY, True), CONTROLS[key][1:])
                    continue
                gallery.setting(title, detail, kind, options, value, self.comparison(key),
                                lambda k=key: self.update_setting(k),
                                lambda k=key: self.update_setting(k, True),
                                lambda selected, show, k=key: self.capture_variant(k, selected, show))

        icons = gallery.panel("Значки строки состояния", "Схемы оформления батареи. Выбери доступный стиль в меню Turbo OS.")
        examples = tk.Frame(icons, bg=PAPER)
        examples.pack(fill="x", pady=(0, 8))
        for variant in ("fill", "outline"):
            Demo(examples, "battery", variant).pack(side="left", fill="x", expand=True, padx=3)
        ttk.Button(icons, text="Открыть стили значков", command=self.open_icons).pack(anchor="w")

        gallery.heading("Ещё настройки")
        links = gallery.panel("Системные разделы Android", "Открываются на экране подключённого телефона.")
        row = tk.Frame(links, bg=PAPER)
        row.pack(anchor="w")
        section = ttk.Combobox(row, values=list(SECTIONS), state="readonly")
        section.set("Все настройки")
        section.pack(side="left", padx=(0, 8))
        ttk.Button(row, text="Открыть на телефоне", command=lambda: self.open_settings(SECTIONS[section.get()])).pack(side="left")
        for group in dict.fromkeys(setting.group for setting in EXTRA.values()):
            gallery.heading(group)
            for key, setting in EXTRA.items():
                if setting.group != group:
                    continue
                field = self.extra_values[key] = tk.StringVar()
                gallery.compact_setting(setting, field, self.comparison(key),
                                        lambda k=key: self.update_setting(k),
                                        lambda k=key: self.update_setting(k, True))

    def display_value(self, key, value):
        labels = dict(EXTRA[key].options if key in EXTRA else EXAMPLES[key[1]][-1])
        if self.decimal_setting(key) and re.fullmatch(r"-?\d+(?:[.,]\d+)?", value):
            value = str(float(value.replace(",", ".")))
        return f"На телефоне · {labels.get(value, value) if value != 'null' else 'по умолчанию'}"

    def comparison(self, key):
        def describe(value):
            return self.display_value(key, value).removeprefix("На телефоне · ")
        return self.current[key], self.changed[key], describe

    def decimal_setting(self, key):
        return EXTRA[key].decimal if key in EXTRA else key[0] == "global" and key[1].endswith("_scale")

    def capture_variant(self, key, selected, show):
        if selected is None:
            self.note.set("Выбери один из двух вариантов на карточке.")
            return

        def take():
            current = self.phone.shell("settings", "get", *key)
            if self.display_value(key, current) != self.display_value(key, selected):
                raise RuntimeError("Перед съёмкой примени выбранный вариант на телефоне.")
            return self.phone.screenshot()

        def done(data):
            try:
                show(data)
            except tk.TclError:
                self.note.set("Не удалось прочитать снимок с телефона.")
            else:
                self.note.set("Снимок добавлен к карточке до закрытия пульта.")

        self.task(take, done)

    def refresh_status_height(self, trial=False):
        selected = None
        if trial:
            raw = self.values[HEIGHT_KEY].get()
            _, low, high = CONTROLS[HEIGHT_KEY]
            if not raw.isdecimal() or not low <= int(raw) <= high:
                self.note.set(f"Введи высоту от {low} до {high}.")
                return
            selected = int(raw)

        def loaded(result):
            if trial:
                self.status_height.set_trial(*result)
                message = "Пробный снимок справа. Исходная настройка возвращена."
            else:
                self.status_height.set_current(*result)
                self.current[HEIGHT_KEY].set(str(result[2]))
                message = "Слева текущий снимок строки состояния."
            self.note.set(message)

        self.task(lambda: self.phone.status_height_snapshot(selected), loaded)

    def make_screen_tools(self, workspace):
        page = ttk.Frame(workspace.content, padding=23)
        workspace.add(page, text="Живой экран")
        self.page_title(page, "Живой экран", "Управляй телефоном мышью или запиши видео через scrcpy.")
        preview = tk.Canvas(page, height=222, bg="#171a29", highlightthickness=1, highlightbackground=LINE)
        preview.pack(fill="x", pady=(6, 18))

        def draw(event):
            w = event.width
            preview.delete("all")
            for x in range(0, w + 230, 29):
                preview.create_line(x, 0, x - 220, 222, fill="#292d45")
            x = w // 2
            preview.create_polygon(x - 126, 177, x - 29, 34, x + 120, 34, x + 23, 177,
                                   fill="#2a1e45", outline="#533675", width=2)
            preview.create_polygon(x - 72, 179, x + 30, 37, x + 50, 37, x - 52, 179,
                                   fill=PINK, outline="")
            preview.create_rectangle(x - 46, 34, x + 45, 190, fill=BG, outline=CYAN, width=2)
            preview.create_rectangle(x - 32, 57, x + 31, 166, fill="#202b3e", outline="")
            preview.create_line(x - 44, 113, x - 15, 113, x - 5, 95, x + 10, 136,
                                x + 23, 113, x + 64, 113, fill=GREEN, width=3)

        preview.bind("<Configure>", draw)
        actions = ttk.Frame(page)
        actions.pack(fill="x")
        ttk.Button(actions, text="Открыть экран", style="Accent.TButton", command=self.open_scrcpy).pack(side="left")
        ttk.Button(actions, text="Записать MP4", command=lambda: self.open_scrcpy(True)).pack(side="left", padx=8)
        ttk.Button(actions, text="Выбрать scrcpy.exe", command=self.choose_scrcpy).pack(side="left")
        ttk.Button(actions, text="Скачать scrcpy", command=lambda: webbrowser.open(PROJECTS[0][2] + "/releases/latest")).pack(side="left", padx=8)
        self.scrcpy_status = tk.StringVar(value=self.scrcpy_label())
        ttk.Label(page, textvariable=self.scrcpy_status, foreground=CYAN, wraplength=670).pack(anchor="w", pady=12)
        ttk.Label(page, text="Для завершения записи закрой окно scrcpy.").pack(anchor="w")

    def page_title(self, page, title, detail):
        ttk.Label(page, text=title, font=("Segoe UI Black", 23, "bold italic"), foreground=GREEN).pack(anchor="w")
        ttk.Label(page, text=detail, foreground=MUTED, wraplength=680).pack(anchor="w", pady=(3, 10))

    def make_credits(self, workspace):
        gallery = Gallery(workspace.content)
        workspace.add(gallery, text="О проекте")
        self.page_title(gallery.feed, "О проекте", "Пульт Android с галереей настроек Xiaomi и Turbo OS.")
        for title, detail, url in PROJECTS:
            card = gallery.panel(title, detail)
            ttk.Button(card, text="Открыть проект ↗", command=lambda link=url: webbrowser.open(link)).pack(anchor="w")
        source = gallery.panel("NEON DADA", "Исходный код и релизы · MIT")
        ttk.Button(source, text="Репозиторий ↗", command=lambda: webbrowser.open(
            "https://github.com/bubinbei/xiaomi-phone-console")).pack(anchor="w")

    def scrcpy_label(self):
        return "scrcpy готов к запуску" if self.scrcpy else "Укажи scrcpy.exe из официального релиза."

    def choose_scrcpy(self):
        selected = filedialog.askopenfilename(title="Выбери scrcpy.exe", filetypes=[("scrcpy", "scrcpy.exe")])
        if selected:
            self.scrcpy = selected
            self.scrcpy_status.set(self.scrcpy_label())

    def open_scrcpy(self, record=False):
        if self.screen_process and self.screen_process.poll() is None:
            self.note.set("Окно scrcpy уже открыто. Закрой его, чтобы запустить новый сеанс.")
            return
        if not self.scrcpy or not self.phone.adb:
            self.note.set("Укажи scrcpy.exe и adb.exe.")
            return
        target = None
        if record:
            target = filedialog.asksaveasfilename(title="Записать экран", defaultextension=".mp4",
                                                filetypes=[("MP4 video", "*.mp4")])
            if not target:
                return

        def start():
            serial = self.phone.usb_serial()
            if not serial:
                raise RuntimeError("Подключи и авторизуй один телефон по USB.")
            args = [self.scrcpy, "-s", serial, "--no-audio", "--no-clipboard-autosync", "--window-title=NEON DADA · Android"]
            if target:
                args.extend(("--record", target))
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            log = STATE_DIR / "scrcpy.log"
            with log.open("wb") as stream:
                process = subprocess.Popen(args, env=dict(os.environ, ADB=self.phone.adb),
                                           stdout=stream, stderr=subprocess.STDOUT,
                                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return process, log

        def opened(result):
            self.screen_process, log = result
            self.note.set("scrcpy запускается.")
            self.window.after(800, lambda: self.check_scrcpy(log, target))

        self.task(start, opened)

    def check_scrcpy(self, log, target):
        if self.screen_process.poll() is None:
            self.note.set("Идёт запись экрана." if target else "Окно scrcpy открыто.")
        else:
            details = log.read_text(encoding="utf-8", errors="replace").splitlines()
            self.note.set(next((line for line in reversed(details) if "ERROR:" in line), "scrcpy завершился."))

    def make_preview(self, tabs):
        page = ttk.Frame(tabs.content, padding=16)
        tabs.add(page, text="До / После")
        page.columnconfigure((0, 1), weight=1, uniform="preview")
        page.rowconfigure(2, weight=1)
        self.preview = {}
        ttk.Label(page, text="Открой нужный экран на телефоне и сними его до и после изменения.").grid(row=0, columnspan=2, sticky="w", pady=(0, 8))
        for column, label in enumerate(("До", "После")):
            ttk.Button(page, text=f"Снять «{label}»", command=lambda name=label: self.capture(name)).grid(row=1, column=column, pady=(0, 5))
            panel = ttk.Label(page, text="Нет снимка", anchor="center")
            panel.grid(row=2, column=column, sticky="nsew", padx=5)
            self.preview[label] = panel
        page.bind("<Configure>", lambda _: self.resize_previews())

    def capture(self, label):
        def show(data):
            try:
                self.images[label] = tk.PhotoImage(data=base64.b64encode(data), format="png")
            except tk.TclError:
                self.note.set("Не удалось прочитать снимок с телефона.")
                return
            self.resize_previews()
            self.note.set(f"Снимок «{label}» получен.")
        self.task(self.phone.screenshot, show)

    def clear_preview(self):
        self.images.clear()
        for panel in self.preview.values():
            panel.configure(image="", text="Нет снимка")
            panel.image = None

    def resize_previews(self):
        for label, image in self.images.items():
            panel = self.preview[label]
            scale = max(1, (image.width() - 1) // max(100, panel.winfo_width()) + 1,
                        (image.height() - 1) // max(200, panel.winfo_height()) + 1)
            panel.image = image.subsample(scale)
            panel.configure(image=panel.image, text="")

    def open_icons(self):
        self.task(self.phone.open_turbo_icons, lambda _: self.note.set("Открыл «Иконки элементов». Выбери стиль на телефоне."))

    def update_setting(self, key, restore=False):
        extra = EXTRA.get(key)
        if extra:
            label, low, high = extra.title, extra.low, extra.high
            controls = self.extra_values
        else:
            turbo = key in CONTROLS
            label, low, high = (CONTROLS if turbo else STANDARD)[key]
            controls = self.values if turbo else self.standard_values
        if restore and key not in self.before:
            current = self.current[key].get()
            controls[key].set("" if current == "null" else current)
            self.note.set("Пробный выбор сброшен.")
            return
        value = self.before[key] if restore else controls[key].get()
        if not restore:
            try:
                number = float(value.replace(",", ".")) if self.decimal_setting(key) else int(value)
                if not low <= number <= high:
                    raise ValueError(value)
                value = str(number)
                if extra and extra.options and value not in dict(extra.options):
                    raise ValueError(value)
            except (TypeError, ValueError):
                self.note.set(f"Для «{label}» допустимо число от {low} до {high}.")
                return

        def action():
            previous = self.phone.shell("settings", "get", *key)
            verified = self.phone.set_control(key, value)
            if verified != value:
                try:
                    matches = float(verified) == float(value)
                except ValueError:
                    matches = False
                if not matches:
                    raise RuntimeError(f"Android вернул {verified} вместо {value}.")
            return previous, verified

        def done(result):
            previous, verified = result
            if restore:
                self.before.pop(key, None)
            elif self.display_value(key, previous) != self.display_value(key, verified):
                self.before.setdefault(key, previous)
            controls[key].set("" if verified == "null" else verified)
            self.current[key].set(verified)
            if key in self.before and self.display_value(key, verified) == self.display_value(key, self.before[key]):
                self.before.pop(key)
            self.changed[key].set(key in self.before)
            self.note.set(f"«{label}» — {verified if verified != 'null' else 'по умолчанию'}.")
            if key == HEIGHT_KEY:
                self.refresh_status_height()

        self.task(action, done)

    def open_settings(self, screen):
        def action():
            result = self.phone.shell("am", "start", "-W", "-a", "android.settings." + screen)
            if "Error:" in result or "Status: timeout" in result:
                raise RuntimeError("Этот раздел недоступен на подключённой прошивке.")

        self.task(action, lambda _: self.note.set("Открыл настройки на телефоне."))

    def make_storage(self, tabs):
        page = ttk.Frame(tabs.content, padding=23)
        tabs.add(page, text="Хранилище")
        self.page_title(page, "Хранилище", "Свободное место, общие папки и копирование файлов на ПК.")
        ttk.Button(page, text="Проверить свободное место", command=self.refresh_storage).pack(anchor="w")
        self.volumes = ttk.Treeview(page, columns=("volume", "size", "used", "free", "pct"),
                                    show="headings", height=4)
        for column, title in zip(self.volumes["columns"], ("Раздел", "Всего", "Занято", "Свободно", "Занято, %")):
            self.volumes.heading(column, text=title)
            self.volumes.column(column, width=115)
        self.volumes.pack(fill="x", pady=10)
        ttk.Label(page, text="Внутренняя память и общие файлы могут занимать один и тот же раздел.").pack(anchor="w")
        ttk.Button(page, text="Открыть управление хранилищем на телефоне",
                   command=lambda: self.open_settings("INTERNAL_STORAGE_SETTINGS")).pack(anchor="w", pady=14)
        row = ttk.Frame(page)
        row.pack(anchor="w")
        self.folder = ttk.Combobox(row, values=FOLDERS, state="readonly", width=16)
        self.folder.current(0)
        self.folder.pack(side="left")
        ttk.Button(row, text="Скопировать папку на ПК", command=self.backup).pack(side="left", padx=10)
        ttk.Button(row, text="Показать файлы", command=self.refresh_files).pack(side="left")
        self.file_list = tk.Listbox(page, exportselection=False, height=5, bg=PAPER, fg=INK,
                                    selectbackground="#463765", highlightbackground=LINE, relief="flat")
        self.file_list.pack(fill="both", expand=True, pady=(9, 6))
        ttk.Button(page, text="Скопировать выбранный файл", command=self.download_file).pack(anchor="w")
        self.listed_folder = None

    def refresh_files(self):
        folder = self.folder.get()

        def display(entries):
            self.file_list.delete(0, tk.END)
            if entries:
                self.file_list.insert(tk.END, *entries)
            self.listed_folder = folder
            self.note.set(f"{folder} · объектов: {len(entries)}")

        self.task(lambda: self.phone.files(folder), display)

    def download_file(self):
        chosen = self.file_list.curselection()
        if not chosen or self.folder.get() != self.listed_folder:
            self.note.set("Открой список для выбранной папки и выдели файл.")
            return
        name = self.file_list.get(chosen[0])
        if name.endswith("/"):
            self.note.set("Для копирования папки используй кнопку над списком.")
            return
        path = filedialog.asksaveasfilename(title="Скопировать файл на ПК", initialfile=re.sub(r'[<>:"/\\|?*]', "_", name))
        if path:
            folder = self.listed_folder
            self.task(lambda: self.phone.copy_file(folder, name, path), lambda _: self.note.set(f"Скопировано в {path}"))

    def refresh_storage(self):
        def fill(volumes):
            self.volumes.delete(*self.volumes.get_children())
            for volume in volumes:
                self.volumes.insert("", "end", values=volume)
            self.note.set("Хранилище проверено.")
        self.task(self.phone.storage, fill)

    def backup(self):
        if not self.phone.serial:
            self.note.set("Сначала подключи телефон.")
            return
        destination = filedialog.askdirectory(title="Куда сохранить копию")
        if destination:
            folder = self.folder.get()
            if self.task(lambda: self.phone.copy_folder(folder, destination),
                         lambda path: self.note.set(f"Скопировано в {path}")):
                self.note.set(f"Копирую {folder} на ПК. Оставь USB подключённым.")

    def make_apps(self, tabs):
        page = ttk.Frame(tabs.content, padding=23)
        tabs.add(page, text="Приложения")
        self.page_title(page, "Приложения", "Найди пакет и открой системную карточку на телефоне.")
        bar = ttk.Frame(page)
        bar.pack(fill="x")
        ttk.Button(bar, text="Обновить список", command=self.refresh_apps).pack(side="left")
        self.filter = tk.StringVar()
        self.filter.trace_add("write", lambda *_: self.show_apps())
        ttk.Entry(bar, textvariable=self.filter, width=30).pack(side="left", padx=10)
        ttk.Label(bar, text="Фильтр по пакету").pack(side="left")
        listing = ttk.Frame(page)
        listing.pack(fill="both", expand=True, pady=10)
        self.apps_list = tk.Listbox(listing, exportselection=False, font=("Consolas", 11), height=10,
                                    bg=PAPER, fg=INK, selectbackground="#463765", highlightbackground=LINE, relief="flat")
        scroll = ttk.Scrollbar(listing, command=self.apps_list.yview)
        self.apps_list.configure(yscrollcommand=scroll.set)
        self.apps_list.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        actions = ttk.Frame(page)
        actions.pack(fill="x")
        ttk.Button(actions, text="Открыть «О приложении»", command=lambda: self.app_action("details")).pack(side="left")
        ttk.Button(actions, text="Остановить", command=lambda: self.app_action("stop")).pack(side="left", padx=8)
        ttk.Label(page, text="Кэш, файлы и удаление доступны в карточке приложения на телефоне.").pack(anchor="w", pady=12)

    def refresh_apps(self):
        def data(packages):
            self.packages = packages
            self.show_apps()
            self.note.set(f"Найдено пользовательских приложений: {len(packages)}.")
        self.task(self.phone.packages, data)

    def show_apps(self):
        query = self.filter.get().casefold()
        self.apps_list.delete(0, tk.END)
        for package in self.packages:
            if query in package.casefold():
                self.apps_list.insert(tk.END, package)

    def app_action(self, action):
        selection = self.apps_list.curselection()
        if not selection:
            self.note.set("Выбери приложение.")
            return
        package = self.apps_list.get(selection[0])
        if action == "stop" and not messagebox.askyesno("Остановить приложение?", package):
            return
        self.task(lambda: self.phone.app_action(action, package),
                  lambda _: self.note.set("Команда выполнена."))

    def make_cpu(self, tabs):
        page = ttk.Frame(tabs.content, padding=23)
        tabs.add(page, text="CPU")
        self.page_title(page, "Монитор CPU", "Замеры выбранного пакета и системная трассировка Perfetto.")
        row = ttk.Frame(page)
        row.pack(fill="x")
        ttk.Label(row, text="Пакет").pack(side="left")
        self.cpu_package = ttk.Combobox(row, width=34, postcommand=self.populate_cpu_packages)
        self.cpu_package.pack(side="left", padx=8)
        ttk.Button(row, text="Начать замер", command=self.start_cpu).pack(side="left")
        ttk.Button(row, text="Стоп", command=self.stop_cpu).pack(side="left", padx=8)
        self.cpu_summary = ttk.Label(page, text="Разницы счётчиков CPU по пакетам, шаг около 10 с.")
        self.cpu_summary.pack(anchor="w", pady=10)
        self.chart = tk.Canvas(page, background="#131624", highlightthickness=1, highlightbackground=LINE, height=250)
        self.chart.pack(fill="both", expand=True)
        self.chart.bind("<Configure>", lambda _: self.draw())
        ttk.Label(page, text="График показывает секунды CPU за интервал. Очень короткие процессы между замерами могут быть пропущены.",
                  wraplength=820).pack(anchor="w", pady=9)
        trace = ttk.Frame(page)
        trace.pack(fill="x", pady=(4, 0))
        self.trace_seconds = ttk.Combobox(trace, values=(10, 20, 30), state="readonly", width=4)
        self.trace_seconds.set("10")
        self.trace_seconds.pack(side="left")
        ttk.Label(trace, text="с").pack(side="left", padx=(4, 8))
        ttk.Button(trace, text="Записать трассу", style="Accent.TButton", command=self.record_trace).pack(side="left")
        ttk.Button(trace, text="Открыть Perfetto ↗", command=lambda: webbrowser.open(PERFETTO_UI)).pack(side="left", padx=8)

    def record_trace(self):
        if not self.phone.serial:
            self.note.set("Сначала подключи телефон.")
            return
        destination = filedialog.asksaveasfilename(title="Сохранить трассу Perfetto", defaultextension=".perfetto-trace",
                                                  filetypes=[("Perfetto trace", "*.perfetto-trace")],
                                                  initialfile=time.strftime("neon-cpu-%Y%m%d-%H%M%S.perfetto-trace"))
        if destination:
            seconds = int(self.trace_seconds.get())
            if self.task(lambda: self.phone.trace_cpu(seconds, Path(destination)),
                         lambda path: self.note.set(f"Трасса сохранена: {path}. Открой её в Perfetto.")):
                self.note.set(f"Записываю системную трассу · {seconds} с.")

    def populate_cpu_packages(self):
        self.cpu_package.configure(values=self.packages)

    def start_cpu(self):
        if self.recording or self.busy:
            return
        package = self.cpu_package.get().strip()
        if not self.phone.serial or not PACKAGE.fullmatch(package):
            self.note.set("Подключи телефон и введи имя пакета, например com.android.settings.")
            return
        self.recording = True
        self.record_package = package
        self.samples.clear()
        self.previous = None
        self.record_start = None
        self.draw()
        self.sample_cpu()

    def stop_cpu(self):
        self.recording = False
        if self.sample_timer is not None:
            self.window.after_cancel(self.sample_timer)
            self.sample_timer = None
        self.note.set("Замер CPU остановлен.")

    def sample_cpu(self):
        self.sample_timer = None
        if not self.recording:
            return
        package = self.record_package

        def measure():
            processes = parse_processes(self.phone.shell("ps", "-A", "-o", "PID,UID,TIME,ARGS"))
            return time.monotonic(), {key: sec for key, sec in processes.items()
                                     if key[2] == package or key[2].startswith(package + ":")}

        def sample(result):
            if not self.recording:
                return
            now, current = result
            if self.previous is not None:
                used = sum(max(0, sec - self.previous[key]) for key, sec in current.items()
                           if key in self.previous)
                self.samples.append((now - self.record_start, used))
            else:
                self.record_start = now
            self.previous = current
            total = sum(value for _, value in self.samples)
            self.cpu_summary.config(text=f"{package} · {total:.1f} с CPU · интервалов: {len(self.samples)}")
            self.note.set("Замер CPU идёт.")
            self.draw()

        def failure():
            self.recording = False

        self.task(measure, sample, quiet=True, failure=failure)
        self.sample_timer = self.window.after(10000, self.sample_cpu)

    def draw(self):
        chart = self.chart
        chart.delete("all")
        width, height = chart.winfo_width(), chart.winfo_height()
        if width < 100 or height < 85:
            return
        left, top, right, bottom = 65, 24, width - 25, height - 38
        duration = max(10, self.samples[-1][0] if self.samples else 10)
        maximum = max(1, max((value for _, value in self.samples), default=0))
        for index in range(5):
            y = bottom - (bottom - top) * index / 4
            chart.create_line(left, y, right, y, fill=LINE)
            chart.create_text(left - 9, y, text=f"{maximum * index / 4:.1f}",
                              anchor="e", fill="#c1d5ed")
        chart.create_text(left, bottom + 16, text="0 с", anchor="w", fill="#c1d5ed")
        chart.create_text(right, bottom + 16, text=f"{duration:.0f} с от старта", anchor="e", fill="#c1d5ed")
        if not self.samples:
            chart.create_text(width / 2, height / 2, text="График появится после двух замеров.", fill="#c1d5ed")
            return
        points = []
        for elapsed, value in self.samples:
            x = left + (right - left) * elapsed / duration
            y = bottom - (bottom - top) * value / maximum
            points.extend((x, y))
        if len(points) > 2:
            chart.create_line(*points, fill=CYAN, width=3)
        x, y = points[-2:]
        chart.create_oval(x-4, y-4, x+4, y+4, fill=GREEN, outline="")

    def close(self):
        if self.busy:
            self.note.set("Дождись завершения текущей команды перед закрытием.")
            return
        self.recording = False

        def restore():
            serial = self.phone.usb_serial()
            if serial:
                self.phone.check_awake(serial, serial, closing=True)

        if self.phone.adb and AWAKE_FILE.exists():
            self.task(restore, lambda _: self.destroy())
        else:
            self.destroy()

    def destroy(self):
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.window.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Console(root)
    root.mainloop()
