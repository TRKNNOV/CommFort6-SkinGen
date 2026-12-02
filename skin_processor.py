import os
import io
import re
import colorsys
import zipfile
from collections import deque
import numpy as np
from PIL import Image
from color_engine import transform_rgb, ensure_readable_text, TV_MODES

RGB_PATTERN = re.compile(r"RGB\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", re.IGNORECASE)

LIGHT_BG_FOLDERS = (
    "chatwindow/",
    "inputwindow/",
    "userlist/",
    "userlist2/",
    "smiliespanel/",
)

BALLOON_FOLDERS = (
    "baloonleft/",
    "baloonright/",
)


def classify_image_role(arc_name):
    """Определяет визуальную роль картинки по её пути внутри архива скина."""
    low = arc_name.replace("\\", "/").lower()
    if "balooncenter/" in low:
        return "chat_bg"
    if "baloonleft/" in low and "background" in low:
        return "left_balloon_bg"
    if "baloonright/" in low and "background" in low:
        return "light_header"
    if any(folder in low for folder in LIGHT_BG_FOLDERS) and "background" in low:
        return "chat_bg"
    if any(p in low for p in ("topic/", "name/", "state/", "userlist/header/", "userlist2/header/")):
        return "light_header"
    if any(p in low for p in ("top/", "channelslist/", "mainpanel/", "userlist2top/")):
        return "panel_surface"
    return "element"


def recolor_image_array(rgb_arr, hue_deg, mode_name, mask_bool=None, lift_dark_panels=False):
    """Векторная перекраска массива пикселей (H, W, 3) в пространстве HSV."""
    mode = TV_MODES.get(mode_name, TV_MODES["Стандартный"])
    arr = rgb_arr.astype(np.float32) / 255.0
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]

    maxc = np.maximum(np.maximum(r, g), b)
    minc = np.minimum(np.minimum(r, g), b)
    v = maxc
    deltac = maxc - minc
    s = np.where(maxc != 0, deltac / np.where(maxc == 0, 1.0, maxc), 0.0)

    target_h = (hue_deg % 360) / 360.0
    new_h = np.full_like(v, target_h)

    if lift_dark_panels:
        if mode["dark"]:
            new_v = np.clip(0.16 + v * 0.65, 0.14, 0.42)
            new_s = np.clip(0.45 * mode["sat_mult"], 0.25, 0.75)
        else:
            new_v = np.clip(0.34 + v * 0.75, 0.32, 0.88)
            new_s = np.clip(0.68 * mode["sat_mult"], 0.30, 0.95)
    else:
        new_s = np.clip(np.where(s > 0.06, s * mode["sat_mult"], 0.16 * mode["sat_mult"]), 0.0, 1.0)
        new_v = v * mode["val_mult"]
        if mode["dark"]:
            new_v = np.clip(0.16 + (1.0 - v) * 0.25, 0.10, 0.48)
            new_s = np.clip(new_s * 0.65, 0.05, 0.65)

    if mode["contrast"] != 1.0:
        new_v = np.clip(0.5 + (new_v - 0.5) * mode["contrast"], 0.0, 1.0)

    i = np.floor(new_h * 6.0).astype(np.int32)
    f = (new_h * 6.0) - i
    p = new_v * (1.0 - new_s)
    q = new_v * (1.0 - f * new_s)
    t = new_v * (1.0 - (1.0 - f) * new_s)
    i = i % 6

    nr = np.choose(i, [new_v, q, p, p, t, new_v])
    ng = np.choose(i, [t, new_v, new_v, q, p, p])
    nb = np.choose(i, [p, p, t, new_v, new_v, q])

    out = np.stack([nr, ng, nb], axis=-1)
    out_u8 = np.clip(np.round(out * 255.0), 0, 255).astype(np.uint8)

    if mask_bool is not None:
        result = rgb_arr.copy()
        result[mask_bool] = out_u8[mask_bool]
        return result
    return out_u8


def _rgb_to_hue(rgb_tuple):
    r, g, b = [c / 255.0 for c in rgb_tuple]
    h, _, _ = colorsys.rgb_to_hsv(r, g, b)
    return h * 360.0

def tint_with_custom_rgb(rgb_arr, custom_rgb, mask_bool=None):
    """Тонирует массив пикселей точным пользовательским цветом (включая белый/серый/чёрный)."""
    arr_f = rgb_arr.astype(np.float32) / 255.0
    lum = 0.299 * arr_f[..., 0] + 0.587 * arr_f[..., 1] + 0.114 * arr_f[..., 2]
    # Мягко сохраняем перепад света/тени оригинала (±15%) вокруг выбранного цвета
    shade = np.clip(0.88 + lum * 0.24, 0.80, 1.08)[..., None]
    target = np.array(custom_rgb, dtype=np.float32) * shade
    out_u8 = np.clip(np.round(target), 0, 255).astype(np.uint8)
    if mask_bool is not None:
        res = rgb_arr.copy()
        res[mask_bool] = out_u8[mask_bool]
        return res
    return out_u8

def get_uniform_chat_bg(hue_deg, mode_name, custom_bg_rgb=None):
    """Единый цвет фона для чата, системных сообщений, списков пользователей и смайлов."""
    if custom_bg_rgb is not None:
        return tuple(custom_bg_rgb)

    presets = {
        "Стандартный": (0.18, 0.94),
        "Динамичный":  (0.28, 0.95),
        "Контрастный": (0.09, 0.98),
        "Пастельный":  (0.12, 0.95),
        "Ночной":      (0.18, 0.16),
    }
    sat, val = presets.get(mode_name, (0.18, 0.94))
    r, g, b = colorsys.hsv_to_rgb((hue_deg % 360) / 360.0, sat, val)
    return (int(r * 255), int(g * 255), int(b * 255))


def get_light_header_bg(hue_deg, mode_name, custom_panel_rgb=None):
    """Цвет светлых плашек и исходящих сообщений (BaloonRight)."""
    if custom_panel_rgb is not None:
        r, g, b = custom_panel_rgb
        # Если панель почти белая или очень светлая — делаем плашки слегка тонированными
        if (r + g + b) > 680:
            return (max(0, r - 18), max(0, g - 18), max(0, b - 18))
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        nr, ng, nb = colorsys.hsv_to_rgb(h, min(1.0, s * 0.55), min(1.0, max(0.25, v * 1.15)))
        return (int(nr * 255), int(ng * 255), int(nb * 255))

    presets = {
        "Стандартный": (0.30, 0.88),
        "Динамичный":  (0.45, 0.90),
        "Контрастный": (0.52, 0.76),
        "Пастельный":  (0.22, 0.91),
        "Ночной":      (0.32, 0.26),
    }
    sat, val = presets.get(mode_name, (0.30, 0.88))
    r, g, b = colorsys.hsv_to_rgb((hue_deg % 360) / 360.0, sat, val)
    return (int(r * 255), int(g * 255), int(b * 255))


def get_left_balloon_bg(hue_deg, mode_name, custom_bg_rgb=None, custom_panel_rgb=None):
    """Мягкий промежуточный оттенок для входящих сообщений (BaloonLeft)."""
    c_bg = get_uniform_chat_bg(hue_deg, mode_name, custom_bg_rgb)
    c_hd = get_light_header_bg(hue_deg, mode_name, custom_panel_rgb)
    return tuple((a + b) // 2 for a, b in zip(c_bg, c_hd))


def process_png(img_pil, hue_deg, mode_name, custom_panel_rgb=None, arc_name="", custom_bg_rgb=None):
    """Перекрашивает PNG с учетом роли элемента."""
    rgba = img_pil.convert("RGBA")
    arr = np.array(rgba)
    rgb = arr[..., :3]
    alpha = arr[..., 3]
    visible_mask = alpha > 0

    role = classify_image_role(arc_name)

    if role == "chat_bg":
        base_bg = get_uniform_chat_bg(hue_deg, mode_name, custom_bg_rgb)
        result_rgb = rgb.copy()
        result_rgb[visible_mask] = np.array(base_bg, dtype=np.uint8)
        return Image.fromarray(np.dstack([result_rgb, alpha]), mode="RGBA")

    if role == "left_balloon_bg":
        left_bg = get_left_balloon_bg(hue_deg, mode_name, custom_bg_rgb, custom_panel_rgb)
        result_rgb = rgb.copy()
        result_rgb[visible_mask] = np.array(left_bg, dtype=np.uint8)
        return Image.fromarray(np.dstack([result_rgb, alpha]), mode="RGBA")

    if role == "light_header":
        header_bg = get_light_header_bg(hue_deg, mode_name, custom_panel_rgb)
        result_rgb = rgb.copy()
        result_rgb[visible_mask] = np.array(header_bg, dtype=np.uint8)
        return Image.fromarray(np.dstack([result_rgb, alpha]), mode="RGBA")

    if custom_panel_rgb is not None:
        r, g, b = custom_panel_rgb
        # Для иконок кнопок (role == "element") делаем автоматический контрастный сдвиг от цвета самой панели
        if role == "element":
            if (r + g + b) > 540:
                btn_rgb = (max(0, r - 115), max(0, g - 115), max(0, b - 115))
            else:
                btn_rgb = (min(255, r + 70), min(255, g + 70), min(255, b + 70))
            new_rgb = tint_with_custom_rgb(rgb, btn_rgb, mask_bool=visible_mask)
        else:
            new_rgb = tint_with_custom_rgb(rgb, custom_panel_rgb, mask_bool=visible_mask)
        return Image.fromarray(np.dstack([new_rgb, alpha]), mode="RGBA")

    lift = (role == "panel_surface")
    new_rgb = recolor_image_array(rgb, hue_deg, mode_name, mask_bool=visible_mask, lift_dark_panels=lift)
    return Image.fromarray(np.dstack([new_rgb, alpha]), mode="RGBA")
def process_bmp(img_pil, hue_deg, mode_name, custom_panel_rgb=None, arc_name="", custom_bg_rgb=None, orig_refs=None):
    """
    Перекрашивает BMP: защищает хромакей RGB(255,0,255) и фон delivery_icon,
    выравнивает фоны чата/облачков и разделяет оттенки входящих/исходящих сообщений.
    """
    rgb_img = img_pil.convert("RGB")
    arr = np.array(rgb_img)
    low = arc_name.replace("\\", "/").lower()

    magenta = np.array((255, 0, 255), dtype=np.uint8)
    is_magenta = np.all(arr == magenta, axis=-1)

    if any(folder in low for folder in BALLOON_FOLDERS) and "background" in low:
        bg_col = (
            get_left_balloon_bg(hue_deg, mode_name, custom_bg_rgb, custom_panel_rgb)
            if "baloonleft/" in low
            else get_light_header_bg(hue_deg, mode_name, custom_panel_rgb)
        )
        new_arr = arr.copy()
        new_arr[~is_magenta] = np.array(bg_col, dtype=np.uint8)
        return Image.fromarray(new_arr, mode="RGB")

    if any(folder in low for folder in LIGHT_BG_FOLDERS) and "background" in low:
        base_bg = np.array(get_uniform_chat_bg(hue_deg, mode_name, custom_bg_rgb), dtype=np.uint8)
        new_arr = arr.copy()
        new_arr[~is_magenta] = base_bg
        return Image.fromarray(new_arr, mode="RGB")

    if "delivery_icon" in low:
        corner = arr[0:1, 0:1]
        bg_mask = is_magenta | np.all(arr == corner, axis=-1)
        if custom_panel_rgb is not None:
            hue_deg = _rgb_to_hue(custom_panel_rgb)
        new_arr = recolor_image_array(arr, hue_deg, mode_name, mask_bool=(~bg_mask), lift_dark_panels=True)
        return Image.fromarray(new_arr, mode="RGB")

    if "userlist/header/" in low or "userlist2/header/" in low:
        header_bg = np.array(get_light_header_bg(hue_deg, mode_name, custom_panel_rgb), dtype=np.uint8)
        new_arr = arr.copy()
        new_arr[~is_magenta] = header_bg
        return Image.fromarray(new_arr, mode="RGB")

    if "baloon" in low:
        chat_bg = np.array(get_uniform_chat_bg(hue_deg, mode_name, custom_bg_rgb), dtype=np.uint8)
        if "balooncenter/" in low:
            new_arr = arr.copy()
            new_arr[~is_magenta] = chat_bg
            return Image.fromarray(new_arr, mode="RGB")

        fill_col = (
            get_left_balloon_bg(hue_deg, mode_name, custom_bg_rgb, custom_panel_rgb)
            if "baloonleft/" in low
            else get_light_header_bg(hue_deg, mode_name, custom_panel_rgb)
        )
        balloon_fill = np.array(fill_col, dtype=np.uint8)

        refs = orig_refs or {}
        orig_out = refs.get("chat")
        orig_in = refs.get("baloonleft") if "baloonleft/" in low else refs.get("baloonright")

        arr_i16 = arr.astype(np.int16)
        is_outer_bg = np.zeros(arr.shape[:2], dtype=bool)
        is_inner_fill = np.zeros(arr.shape[:2], dtype=bool)

        if orig_out is not None and orig_in is not None and orig_out != orig_in:
            d_out = np.max(np.abs(arr_i16 - np.array(orig_out, dtype=np.int16)), axis=-1)
            d_in = np.max(np.abs(arr_i16 - np.array(orig_in, dtype=np.int16)), axis=-1)
            is_non_contour = (d_out <= 8) | (d_in <= 8)
            is_outer_bg = is_non_contour & (d_out < d_in) & (~is_magenta)
            is_inner_fill = is_non_contour & (d_in <= d_out) & (~is_magenta)

            # Отсекаем ошибочные пиксели заливки (252,252,252) снаружи от хвостика в corner4
            bname = os.path.basename(low)
            if "corner4" in bname and "baloonleft/" in low:
                h_img, w_img, _ = arr.shape
                visited = np.zeros((h_img, w_img), dtype=bool)
                q = deque([(0, 0)])
                visited[0, 0] = True
                while q:
                    cy, cx = q.popleft()
                    is_outer_bg[cy, cx] = True
                    is_inner_fill[cy, cx] = False
                    for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                        if 0 <= ny < h_img and 0 <= nx < w_img:
                            if not visited[ny, nx] and is_non_contour[ny, nx] and not is_magenta[ny, nx]:
                                visited[ny, nx] = True
                                q.append((ny, nx))
        elif orig_out is not None:
            h_img, w_img, _ = arr.shape
            rh, cw = h_img - 1, w_img - 1
            bname = os.path.basename(low)

            d_out = np.max(np.abs(arr_i16 - np.array(orig_out, dtype=np.int16)), axis=-1)
            is_white_area = (d_out <= 6) & (~is_magenta)

            outer_seeds = []
            if "top" in bname:
                outer_seeds = [(0, x) for x in range(w_img)]
            elif "bottom" in bname:
                outer_seeds = [(rh, x) for x in range(w_img)]
            elif "left" in bname:
                outer_seeds = [(y, 0) for y in range(h_img)]
            elif "right" in bname:
                outer_seeds = [(y, cw) for y in range(h_img)]
            elif "corner1" in bname:
                outer_seeds = [(0, x) for x in range(w_img)] + [(y, 0) for y in range(h_img)]
            elif "corner2" in bname:
                outer_seeds = [(0, x) for x in range(w_img)] + [(y, cw) for y in range(h_img)]
            elif "corner3" in bname:
                outer_seeds = [(rh, x) for x in range(w_img)]
            elif "corner4" in bname:
                outer_seeds = [(rh, x) for x in range(w_img)]

            q = deque()
            for y, x in outer_seeds:
                if is_white_area[y, x] and not is_outer_bg[y, x]:
                    is_outer_bg[y, x] = True
                    q.append((y, x))

            while q:
                cy, cx = q.popleft()
                for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                    if 0 <= ny < h_img and 0 <= nx < w_img:
                        if is_white_area[ny, nx] and not is_outer_bg[ny, nx]:
                            is_outer_bg[ny, nx] = True
                            q.append((ny, nx))

            is_inner_fill = is_white_area & (~is_outer_bg)

        is_contour = (~is_magenta) & (~is_outer_bg) & (~is_inner_fill)

        if custom_panel_rgb is not None:
            new_arr = tint_with_custom_rgb(arr, custom_panel_rgb, mask_bool=...)
        else:
            new_arr = recolor_image_array(arr, hue_deg, mode_name, mask_bool=..., lift_dark_panels=True)
        new_arr[is_outer_bg] = chat_bg
        new_arr[is_inner_fill] = balloon_fill
        return Image.fromarray(new_arr, mode="RGB")

    if custom_panel_rgb is not None:
        new_arr = tint_with_custom_rgb(arr, custom_panel_rgb, mask_bool=...)
    else:
        new_arr = recolor_image_array(arr, hue_deg, mode_name, mask_bool=..., lift_dark_panels=True)
    return Image.fromarray(new_arr, mode="RGB")


def detect_ini_role(section_name, key_name, arc_name=""):
    """Определяет роль параметра с учетом пути файла, [Секции] и имени ключа."""
    sec = section_name.lower()
    k = key_name.lower()
    low_path = arc_name.replace("\\", "/").lower()

    # 1. Внутренний фон облачков сообщений
    if any(w in k for w in ("contentcolor", "quotecolor")):
        if "baloonleft/" in low_path:
            return "left_balloon_fill"
        if "baloonright/" in low_path:
            return "balloon_fill"
        return "bg"

    # 2. Единый фон для чата, системных сообщений и групп в списках пользователей
    if any(w in k for w in ("background", "bg")) or "groups" in sec:
        return "bg"

    # 3. Гиперссылки в чате -> роль "link"
    if any(w in k for w in ("hyperlink", "link")):
        return "link"

    # 4. Ники в шапке облачков ([Header_font]) и выделенные имена -> роль "accent"
    if "header_font" in sec or any(w in k for w in ("mynick", "name_over", "name_pressed", "color_name")):
        return "accent"

    # 5. Вкладки каналов и вкладки групп смайлов -> светлый шрифт на цветной панели
    if any(s in sec for s in ("normal_font", "active_font", "new_font")) or (
        "smiliespanel/buttons/" in low_path and "font" in sec
    ):
        return "tab_text"

    # 6. Обычные шрифты сообщений, списков и времени -> роль "text"
    if "font" in sec or "font" in k or k in (
        "main", "system", "mymessages", "othermessages", "errors",
        "hotcolor", "offlinecolor", "hintcolor", "color_time"
    ):
        return "text"

    # 7. Выделение и сетка в списке пользователей
    if any(s in sec for s in ("selection", "gridlines")):
        return "panel"

    return "panel"


CHAT_FONT_FOLDERS = (
    "chatwindow/",
    "baloonleft/",
    "baloonright/",
    "balooncenter/",
    "inputwindow/",
)


def process_ini_text(content, settings, arc_name=""):
    """Обновляет цвета RGB(r,g,b) и пользовательский шрифт чата/ввода в .ini файле."""
    hue = settings["hue"]
    mode = settings["mode"]
    custom_on = settings.get("custom_enabled", False)
    custom = settings.get("custom_colors", {})

    custom_bg = tuple(custom["bg"]) if (custom_on and "bg" in custom) else None
    custom_panel = tuple(custom["panel"]) if (custom_on and "panel" in custom) else None

    font_family = settings.get("font_family", "").strip()
    if font_family.startswith(("По умолчанию", "────")):
        font_family = ""
    font_size = int(settings.get("font_size", 0))

    low_path = arc_name.replace("\\", "/").lower()
    is_chat_font_file = any(folder in low_path for folder in CHAT_FONT_FOLDERS)

    ref_bg = get_uniform_chat_bg(hue, mode, custom_bg)
    ref_header = get_light_header_bg(hue, mode, custom_panel)
    ref_left_balloon = get_left_balloon_bg(hue, mode, custom_bg, custom_panel)
    ref_panel = custom_panel if custom_panel is not None else transform_rgb((90, 95, 110), hue, mode, role="panel")

    current_section = ""
    out_lines = []

    for line in content.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("[") and "]" in stripped:
            current_section = stripped
            out_lines.append(line)
            continue

        if "=" not in line or stripped.startswith((";", "#")):
            out_lines.append(line)
            continue

        key_part, val_part = line.split("=", 1)
        sec_low = current_section.lower()
        key_low = key_part.strip().lower()

        # Делаем заголовок облачка полужирным
        if sec_low == "[header_font]" and key_low == "bold":
            out_lines.append(f"{key_part}=1\n")
            continue

        # Подмена гарнитуры и размера шрифта в окне чата и поле ввода
        if is_chat_font_file and ("font" in sec_low or "font" in key_low):
            if key_low in ("name", "fontname", "font") and font_family:
                out_lines.append(f"{key_part}={font_family}\n")
                continue
            if key_low in ("size", "fontsize") and font_size > 0:
                try:
                    orig_sz = int(val_part.strip())
                    delta = font_size - 9
                    new_sz = max(7, min(22, orig_sz + delta))
                    out_lines.append(f"{key_part}={new_sz}\n")
                    continue
                except ValueError:
                    pass

        role = detect_ini_role(current_section, key_part.strip(), arc_name=arc_name)

        def replace_rgb(match):
            orig = (int(match.group(1)), int(match.group(2)), int(match.group(3)))

            if role == "bg":
                new_rgb = ref_bg
            elif role == "balloon_fill":
                new_rgb = ref_header
            elif role == "left_balloon_fill":
                new_rgb = ref_left_balloon
            elif role == "tab_text":
                new_rgb = ensure_readable_text((255, 255, 255), ref_panel)
            elif custom_on and role in custom:
                new_rgb = tuple(custom[role])
            else:
                new_rgb = transform_rgb(orig, hue, mode, role=role)

            if role in ("text", "accent", "link"):
                new_rgb = ensure_readable_text(new_rgb, ref_bg)

            nr, ng, nb = new_rgb
            return f"RGB({nr},{ng},{nb})"

        new_val = RGB_PATTERN.sub(replace_rgb, val_part)
        out_lines.append(f"{key_part}={new_val}")

    return "".join(out_lines)
def generate_skin_folder(source_skin_path, target_skin_path, settings):
    """
    Читает эталонный скин (.zip или папку), определяет опорные цвета фона и облачков,
    перекрашивает все .png, .bmp и .ini в оперативной памяти и сохраняет в .zip.
    """
    custom_on = settings.get("custom_enabled", False)
    custom_colors = settings.get("custom_colors", {})
    custom_panel = tuple(custom_colors["panel"]) if (custom_on and "panel" in custom_colors) else None
    custom_bg = tuple(custom_colors["bg"]) if (custom_on and "bg" in custom_colors) else None

    new_skin_root, _ = os.path.splitext(os.path.basename(target_skin_path))
    raw_entries = []

    if zipfile.is_zipfile(source_skin_path):
        with zipfile.ZipFile(source_skin_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                raw_entries.append((info.filename, zf.read(info.filename)))
    else:
        for root, _, files in os.walk(source_skin_path):
            for fname in files:
                full_p = os.path.join(root, fname)
                rel_p = os.path.relpath(full_p, source_skin_path).replace("\\", "/")
                with open(full_p, "rb") as f:
                    raw_entries.append((rel_p, f.read()))

    orig_refs = {"chat": None, "baloonleft": None, "baloonright": None}
    for rel_path, data in raw_entries:
        lp = rel_path.replace("\\", "/").lower()
        if lp.endswith((".png", ".bmp")):
            try:
                if "chatwindow/background." in lp:
                    with Image.open(io.BytesIO(data)) as im:
                        c = im.convert("RGB")
                        orig_refs["chat"] = c.getpixel((c.width // 2, c.height // 2))
                elif "baloonleft/background." in lp:
                    with Image.open(io.BytesIO(data)) as im:
                        c = im.convert("RGB")
                        orig_refs["baloonleft"] = c.getpixel((c.width // 2, c.height // 2))
                elif "baloonright/background." in lp:
                    with Image.open(io.BytesIO(data)) as im:
                        c = im.convert("RGB")
                        orig_refs["baloonright"] = c.getpixel((c.width // 2, c.height // 2))
            except Exception:
                pass

    top_parts = {p.split("/", 1).__getitem__(0) for p, _ in raw_entries if "/" in p}
    has_single_root = (len(top_parts) == 1) and all("/" in p for p, _ in raw_entries)

    if os.path.exists(target_skin_path):
        os.remove(target_skin_path)

    with zipfile.ZipFile(target_skin_path, "w", zipfile.ZIP_DEFLATED) as out_zip:
        for rel_path, data in raw_entries:
            if has_single_root:
                _, rest = rel_path.split("/", 1)
                arc_name = f"{new_skin_root}/{rest}"
            else:
                arc_name = rel_path

            _, ext = os.path.splitext(arc_name)
            ext = ext.lower()

            if ext == ".png":
                with Image.open(io.BytesIO(data)) as im:
                    res = process_png(
                        im,
                        settings["hue"],
                        settings["mode"],
                        custom_panel_rgb=custom_panel,
                        arc_name=arc_name,
                        custom_bg_rgb=custom_bg
                    )
                buf = io.BytesIO()
                res.save(buf, format="PNG")
                out_zip.writestr(arc_name, buf.getvalue())

            elif ext == ".bmp":
                with Image.open(io.BytesIO(data)) as im:
                    res = process_bmp(
                        im,
                        settings["hue"],
                        settings["mode"],
                        custom_panel_rgb=custom_panel,
                        arc_name=arc_name,
                        custom_bg_rgb=custom_bg,
                        orig_refs=orig_refs
                    )
                buf = io.BytesIO()
                res.save(buf, format="BMP")
                out_zip.writestr(arc_name, buf.getvalue())

            elif ext == ".ini":
                enc = "cp1251"
                text = None
                for candidate in ("utf-8-sig", "cp1251", "utf-8"):
                    try:
                        text = data.decode(candidate)
                        enc = candidate
                        break
                    except UnicodeDecodeError:
                        continue
                if text is None:
                    text = data.decode("cp1251", errors="replace")

                new_text = process_ini_text(text, settings, arc_name=arc_name)
                out_zip.writestr(arc_name, new_text.encode(enc))

            else:
                out_zip.writestr(arc_name, data)
