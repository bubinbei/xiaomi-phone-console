"""Extra Android controls and public metadata for the designer prototype."""

import json
import shutil
from pathlib import Path
from typing import NamedTuple


class Setting(NamedTuple):
    group: str
    title: str
    detail: str
    low: float
    high: float
    decimal: bool = False
    options: tuple = ()


TOGGLE = (("0", "Выкл."), ("1", "Вкл."))
HEIGHT_KEY = ("global", "custom_status_bar_height")
HEIGHT_SETTING = Setting("Turbo OS", "Высота строки состояния",
                         "Сравни эталонный снимок и макет. Пунктир отмечает измеренную границу Android.", 90, 140)
HEIGHT_REFERENCE = 99
HEIGHT_REFERENCE_EDGE = 99
HEIGHT_PRESETS = (("99", "Компактная · 99"), ("123", "Высокая · 123"))
EXTRA = {
    ("system", "screen_brightness"): Setting("Дисплей", "Ручная яркость", "Используется, когда автояркость выключена.", 20, 255),
    ("system", "font_scale"): Setting("Дисплей", "Размер системного шрифта", "Обычный размер — 1,0. Дополнительные размеры зависят от прошивки.", .85, 1.5, True),
    ("system", "accelerometer_rotation"): Setting("Дисплей", "Автоповорот", "Разрешает поворот экрана по датчику.", 0, 1, options=TOGGLE),
    ("system", "user_rotation"): Setting("Дисплей", "Фиксированная ориентация", "Действует при выключенном автоповороте. Приложение может задать собственную ориентацию.", 0, 3,
                                         options=(("0", "0°"), ("1", "90°"), ("2", "180°"), ("3", "270°"))),
    ("system", "peak_refresh_rate"): Setting("Дисплей", "Предел частоты обновления", "Записывает предпочитаемый предел Android. Фактический режим определяет дисплей и прошивка.", 60, 120, True,
                                            (("60.0", "60 Гц"), ("90.0", "90 Гц"), ("120.0", "120 Гц"))),
    ("system", "time_12_24"): Setting("Дисплей", "Формат часов", "Меняет предпочтение Android для системных часов.", 12, 24,
                                     options=(("12", "12 часов"), ("24", "24 часа"))),
    ("system", "status_bar_show_battery_percent"): Setting("Дисплей", "Проценты батареи Android", "Turbo OS может использовать собственный стиль индикатора.", 0, 1, options=TOGGLE),
    ("system", "haptic_feedback_enabled"): Setting("Звук и вибрация", "Тактильный отклик", "Системная вибрация при взаимодействии с элементами интерфейса.", 0, 1, options=TOGGLE),
    ("system", "sound_effects_enabled"): Setting("Звук и вибрация", "Звук касаний", "Включает системные звуковые эффекты интерфейса.", 0, 1, options=TOGGLE),
    ("system", "dtmf_tone"): Setting("Звук и вибрация", "Звук набора номера", "Зависит от используемого приложения телефона.", 0, 1, options=TOGGLE),
    ("system", "vibrate_when_ringing"): Setting("Звук и вибрация", "Вибрация при звонке", "Системное предпочтение входящего звонка.", 0, 1, options=TOGGLE),
    ("secure", "charging_sounds_enabled"): Setting("Звук и вибрация", "Звук подключения зарядки", "Прошивка может использовать собственный сигнал зарядки.", 0, 1, options=TOGGLE),
    ("secure", "charging_vibration_enabled"): Setting("Звук и вибрация", "Вибрация при зарядке", "Действие зависит от прошивки и режима звука.", 0, 1, options=TOGGLE),
    ("global", "lockscreen_sounds_enabled"): Setting("Звук и вибрация", "Звуки блокировки", "Управляет звуками экрана блокировки.", 0, 1, options=TOGGLE),
    ("system", "pointer_speed"): Setting("Управление", "Скорость мыши", "От −7 до +7 для внешней мыши. Ноль — стандартная скорость.", -7, 7),
    ("system", "show_touches"): Setting("Управление", "Показывать касания", "Отмечает точки касаний на экране и в записи.", 0, 1, options=TOGGLE),
    ("system", "pointer_location"): Setting("Управление", "Координаты указателя", "Включает отладочную полоску и траекторию касаний.", 0, 1, options=TOGGLE),
    ("secure", "long_press_timeout"): Setting("Управление", "Время долгого нажатия", "Задержка длинного нажатия, в миллисекундах.", 300, 1500,
                                             options=(("300", "300 мс"), ("500", "500 мс"), ("1000", "1000 мс"), ("1500", "1500 мс"))),
}


def export_designer_catalog():
    catalog = [dict(id=key, **setting._asdict()) for (_, key), setting in EXTRA.items()]
    catalog.insert(0, dict(id=HEIGHT_KEY[1], kind="status_bar_dual", **HEIGHT_SETTING._asdict(),
                           reference=HEIGHT_REFERENCE, edge=HEIGHT_REFERENCE_EDGE, presets=HEIGHT_PRESETS,
                           image="assets/status-context.png"))
    root = Path(__file__).resolve().parent
    target = root / "designer" / "catalog.json"
    target.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    assets = target.parent / "assets"
    assets.mkdir(exist_ok=True)
    shutil.copyfile(root / "gallery_media" / "status-context.png", assets / "status-context.png")


if __name__ == "__main__":
    export_designer_catalog()
