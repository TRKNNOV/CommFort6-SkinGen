import colorsys
import json
import base64
import re
from urllib.parse import unquote

# 12 базовых цветов (название: угол оттенка Hue от 0 до 360)
BASE_COLORS = {
    "Красный": 0,
    "Оранжевый": 28,
    "Желтый": 52,
    "Лаймовый": 85,
    "Зеленый": 130,
    "Бирюзовый": 172,
    "Голубой": 198,
    "Синий": 222,
    "Индиго": 250,
    "Фиолетовый": 278,
    "Пурпурный": 308,
    "Малиновый": 336,
}

# Режимы изображения по аналогии с настройками ТВ
TV_MODES = {
    "Стандартный": {"sat_mult": 1.0, "val_mult": 1.0, "dark": False, "contrast": 1.0},
    "Динамичный":  {"sat_mult": 1.35, "val_mult": 1.05, "dark": False, "contrast": 1.1},
    "Контрастный": {"sat_mult": 1.15, "val_mult": 0.95, "dark": False, "contrast": 1.25},
    "Пастельный":  {"sat_mult": 0.60, "val_mult": 1.05, "dark": False, "contrast": 0.9},
    "Ночной":      {"sat_mult": 0.85, "val_mult": 0.35, "dark": True, "contrast": 1.15},
}


def clamp(val, min_v=0.0, max_v=1.0):
    return max(min_v, min(max_v, val))


def get_luminance(rgb):
    """Вычисляет воспринимаемую яркость цвета (от 0.0 до 1.0) для проверки читаемости."""
    r, g, b = [x / 255.0 for x in rgb]
    return 0.299 * r + 0.587 * g + 0.114 * b


def transform_rgb(rgb, target_hue_deg, mode_name="Стандартный", role="general"):
    """
    Пересчитывает исходный цвет (R, G, B) под выбранный оттенок и ТВ-режим.
    role: 'bg' (фон), 'panel' (кнопки/рамки), 'text' (шрифт), 'accent' (ссылки/ники)
    """
    mode = TV_MODES.get(mode_name, TV_MODES["Стандартный"])
    r, g, b = [x / 255.0 for x in rgb]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)

    target_h = (target_hue_deg % 360) / 360.0

    # Смещаем оттенок, сохраняя небольшую естественную вариативность оригинала
    new_h = target_h if s > 0.05 else target_h
    new_s = clamp(s * mode["sat_mult"] if s > 0.08 else 0.18 * mode["sat_mult"])
    new_v = v * mode["val_mult"]

    # Логика для Ночного режима
    if mode["dark"]:
        if role == "bg":
            new_v = clamp(0.14 + (1.0 - v) * 0.08, 0.10, 0.24)
            new_s = clamp(new_s * 0.45, 0.05, 0.35)
        elif role == "panel":
            new_v = clamp(0.22 + v * 0.15, 0.18, 0.42)
            new_s = clamp(new_s * 0.75, 0.10, 0.65)
        elif role == "text":
            new_v = clamp(0.88 + v * 0.10, 0.85, 0.98)
            new_s = clamp(new_s * 0.20, 0.0, 0.25)
        elif role == "accent":
            new_v = clamp(0.75 + v * 0.20, 0.70, 0.95)
            new_s = clamp(new_s * 0.85, 0.35, 0.85)
    else:
        # Логика для светлых режимов
        if role == "bg":
            new_v = clamp(0.92 + (v - 0.5) * 0.12, 0.86, 0.99)
            new_s = clamp(new_s * 0.22, 0.03, 0.25)
        elif role == "text":
            new_v = clamp(v * 0.45, 0.05, 0.25)
            new_s = clamp(new_s * 0.5, 0.0, 0.45)
        elif role == "accent":
            new_v = clamp(v * 0.80, 0.30, 0.70)
            new_s = clamp(new_s * 1.1, 0.45, 1.0)

    # Применяем контрастность относительно середины (0.5)
    if mode["contrast"] != 1.0 and role not in ("bg", "text"):
        new_v = clamp(0.5 + (new_v - 0.5) * mode["contrast"])

    nr, ng, nb = colorsys.hsv_to_rgb(new_h, new_s, clamp(new_v))
    return (int(round(nr * 255)), int(round(ng * 255)), int(round(nb * 255)))


def ensure_readable_text(text_rgb, bg_rgb):
    """Гарантирует контраст текста относительно фона (защита от 'вырвиглаз')."""
    bg_lum = get_luminance(bg_rgb)
    txt_lum = get_luminance(text_rgb)
    if abs(bg_lum - txt_lum) < 0.55:
        return (20, 22, 28) if bg_lum > 0.5 else (235, 238, 245)
    return text_rgb


def encode_preset(settings_dict, skin_name="Тема CommFort 6"):
    """Кодирует настройки темы в компактную BBCode-ссылку для чата CommFort 6."""
    payload = {
        "hue": settings_dict["hue"],
        "mode": settings_dict["mode"],
        "custom_enabled": settings_dict.get("custom_enabled", False),
        "custom_colors": settings_dict.get("custom_colors", {}),
        "font_family": settings_dict.get("font_family", ""),
        "font_size": settings_dict.get("font_size", 0),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    clean_name = (skin_name or "Тема CommFort 6").strip().replace("]", ")").replace("[", "(")
    return f"[url=CF6:{b64}]{clean_name}[/url]"


def decode_preset(code_str):
    """Извлекает и декодирует код темы (поддерживает cf6:..., cf6://..., [url=CF6:...] и CF6THEME:...)."""
    text = unquote(code_str.strip())
    match = re.search(r"(?:CF6THEME:|CF6:/*)([A-Za-z0-9_\-=]+)", text, re.IGNORECASE)
    if not match:
        raise ValueError("Неверный формат кода темы. Ожидается ссылка или строка CF6:...")
    b64 = match.group(1)
    b64 += "=" * ((4 - len(b64) % 4) % 4)
    raw = base64.urlsafe_b64decode(b64.encode("ascii"))
    data = json.loads(raw.decode("utf-8"))
    if "hue" not in data or "mode" not in data:
        raise ValueError("Повреждённые данные пресета.")
    return data
