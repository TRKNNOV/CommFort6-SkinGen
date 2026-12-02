import os
import zipfile
import io
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from color_engine import transform_rgb, ensure_readable_text
from skin_processor import process_png, process_bmp


def rgb_to_hex(rgb):
    r, g, b = rgb
    return f"#{r:02x}{g:02x}{b:02x}"


class LiveChatPreview(ttk.LabelFrame):
    def __init__(self, parent, on_element_click=None):
        super().__init__(parent, text=" Живое мини-превью интерфейса CommFort 6 ", padding=8)
        self.on_element_click = on_element_click

        # Кэш исходных миниатюр из базового скина
        self.raw_buttons = []
        self.raw_border = None
        self.tk_images = []  # удерживаем ссылки, чтобы сборщик мусора не очистил картинки

        self.canvas = tk.Canvas(
            self, width=410, height=310,
            bg="#dcdcdc", highlightthickness=1, highlightbackground="#999999"
        )
        self.canvas.pack(fill="both", expand=True)

        hint = ttk.Label(
            self,
            text="Подсказка: кликните по фону, тексту или панели на макете для быстрой замены цвета",
            foreground="#555555",
            font=("Segoe UI", 8),
            wraplength=400
        )
        hint.pack(anchor="w", pady=(5, 0))

    def load_base_assets(self, base_skin_path):
        """Сканирует .zip или папку базового скина и берет реальные PNG-кнопки и BMP-рамки."""
        self.raw_buttons.clear()
        self.raw_border = None

        if not base_skin_path or not os.path.exists(base_skin_path):
            return

        if zipfile.is_zipfile(base_skin_path):
            with zipfile.ZipFile(base_skin_path, "r") as zf:
                names = sorted(zf.namelist())
                pngs = sorted([n for n in names if n.lower().endswith(".png")], key=lambda x: (0 if "button" in x.lower() else 1, x))
                bmps = sorted([n for n in names if n.lower().endswith(".bmp")], key=lambda x: (0 if "border" in x.lower() else 1, x))

                for name in pngs[:15]:
                    try:
                        with Image.open(io.BytesIO(zf.read(name))) as im:
                            w, h = im.size
                            if 14 <= w <= 64 and 14 <= h <= 64:
                                self.raw_buttons.append(im.convert("RGBA").resize((24, 24), Image.Resampling.LANCZOS))
                        if len(self.raw_buttons) >= 5:
                            break
                    except Exception:
                        continue

                for name in bmps[:8]:
                    try:
                        with Image.open(io.BytesIO(zf.read(name))) as im:
                            bw, bh = im.size
                            if bw >= 8 and bh >= 8:
                                self.raw_border = im.convert("RGB")
                                break
                    except Exception:
                        continue
            return

    def _compute_palette(self, settings):
        """Вычисляет итоговые цвета ключевых блоков для предпросмотра."""
        hue = settings["hue"]
        mode = settings["mode"]
        custom_on = settings.get("custom_enabled", False)
        custom = settings.get("custom_colors", {})

        bg1 = tuple(custom["bg"]) if (custom_on and "bg" in custom) else transform_rgb((255, 255, 255), hue, mode, "bg")
        # Вторая полоса сообщений слегка отличается по светлоте (Board_background_2)
        bg2 = tuple(max(0, min(255, c - 12 if sum(bg1) > 380 else c + 12)) for c in bg1)

        panel = tuple(custom["panel"]) if (custom_on and "panel" in custom) else transform_rgb((210, 218, 232), hue, mode, "panel")
        header = tuple(max(0, min(255, c - 22)) for c in panel)

        text_main = tuple(custom["text"]) if (custom_on and "text" in custom) else transform_rgb((15, 15, 15), hue, mode, "text")
        text_main = ensure_readable_text(text_main, bg1)

        accent = tuple(custom["accent"]) if (custom_on and "accent" in custom) else transform_rgb((0, 90, 200), hue, mode, "accent")
        accent = ensure_readable_text(accent, bg1)

        link = tuple(custom["link"]) if (custom_on and "link" in custom) else transform_rgb((0, 128, 64), hue, mode, "accent")
        link = ensure_readable_text(link, bg1)

        return {
            "bg1": bg1,
            "bg2": bg2,
            "panel": panel,
            "header": header,
            "text": text_main,
            "accent": accent,
            "link": link,
        }
    def render(self, settings):
        # Настройки пользовательского шрифта для сообщений и поля ввода
        raw_font = settings.get("font_family", "").strip()
        if not raw_font or raw_font.startswith(("По умолчанию", "────")):
            chat_font_family = "Segoe UI"
        else:
            chat_font_family = raw_font

        raw_size = int(settings.get("font_size", 0))
        # На компактном превью масштабируем кегль мягко (от 8 до 12 pt)
        preview_sz = max(7, min(12, raw_size - 1)) if raw_size > 0 else 8
        nick_font = (chat_font_family, preview_sz, "bold")
        msg_font = ("Segoe UI", 8, "normal")
        link_font = ("Segoe UI", 8, "underline")
        input_font = ("Segoe UI", 8, "italic")
        """Перерисовывает живой макет окна чата за доли секунды."""
        self.canvas.delete("all")
        self.tk_images.clear()

        pal = self._compute_palette(settings)
        c_bg1 = rgb_to_hex(pal["bg1"])
        c_bg2 = rgb_to_hex(pal["bg2"])
        c_panel = rgb_to_hex(pal["panel"])
        c_header = rgb_to_hex(pal["header"])
        c_text = rgb_to_hex(pal["text"])
        c_accent = rgb_to_hex(pal["accent"])
        c_link = rgb_to_hex(pal["link"])

        w, h = 406, 306
        x0, y0 = 2, 2

        # 1. Внешняя рамка и основа окна (с учетом перекрашенного BMP, если он найден)
        self.canvas.create_rectangle(x0, y0, x0 + w, y0 + h, fill=c_panel, outline="#666666", width=1, tags="role_panel")

        if self.raw_border is not None:
            try:
                recolored_bmp = process_bmp(self.raw_border, settings["hue"], settings["mode"], pal["panel"])
                strip = recolored_bmp.resize((w, 6), Image.Resampling.NEAREST)
                tk_strip = ImageTk.PhotoImage(strip)
                self.tk_images.append(tk_strip)
                self.canvas.create_image(x0, y0, anchor="nw", image=tk_strip, tags="role_panel")
            except Exception:
                pass

        # 2. Шапка окна CommFort
        self.canvas.create_rectangle(x0 + 2, y0 + 2, x0 + w - 2, y0 + 26, fill=c_header, outline="", tags="role_panel")
        self.canvas.create_text(
            x0 + 10, y0 + 14, anchor="w",
            text="CommFort 6 — [Основной канал]",
            fill=rgb_to_hex(ensure_readable_text((255, 255, 255), pal["header"])),
            font=("Segoe UI", 9, "bold"),
            tags="role_panel"
        )

        # 3. Левая панель с реальными перекрашенными кнопками (MainPanel)
        panel_x = x0 + 4
        panel_y = y0 + 30
        self.canvas.create_rectangle(panel_x, panel_y, panel_x + 34, y0 + h - 4, fill=c_panel, outline="#888888", tags="role_panel")

        if self.raw_buttons:
            for idx, btn_img in enumerate(self.raw_buttons):
                rec_btn = process_png(btn_img, settings["hue"], settings["mode"], pal["panel"])
                tk_btn = ImageTk.PhotoImage(rec_btn)
                self.tk_images.append(tk_btn)
                self.canvas.create_image(panel_x + 5, panel_y + 6 + idx * 32, anchor="nw", image=tk_btn, tags="role_panel")
        else:
            for idx in range(5):
                by = panel_y + 6 + idx * 32
                self.canvas.create_rectangle(panel_x + 5, by, panel_x + 29, by + 24, fill=c_header, outline="#555555", tags="role_panel")

        # 4. Область сообщений (Board)
        chat_x1 = panel_x + 38
        chat_y1 = panel_y
        chat_x2 = x0 + w - 112
        chat_y2 = y0 + h - 42

        self.canvas.create_rectangle(chat_x1, chat_y1, chat_x2, chat_y2, fill=c_bg1, outline="#888888", tags="role_bg")

        messages = [
            ("12:40 ", "Администратор: ", "Добро пожаловать в чат!", c_bg1, c_accent, c_text, "role_text"),
            ("12:41 ", "Алексей: ", "Всем привет! Как новая тема?", c_bg2, c_accent, c_text, "role_text"),
            ("12:42 ", "Мария: ", "Отлично читается, супер!", c_bg1, c_accent, c_text, "role_text"),
            ("12:43 ", "Бот: ", "https://commfort.com", c_bg2, c_accent, c_link, "role_link"),
        ]

        row_h = max(24, preview_sz * 3)
        for idx, (ts, nick, msg, row_bg, nick_col, msg_col, msg_tag) in enumerate(messages):
            ry1 = chat_y1 + 2 + idx * row_h
            ry2 = ry1 + row_h
            if ry2 > chat_y2 - 2:
                break
            self.canvas.create_rectangle(chat_x1 + 1, ry1, chat_x2 - 1, ry2, fill=row_bg, outline="", tags="role_bg")

            nick_id = self.canvas.create_text(
                chat_x1 + 6, ry1 + row_h // 2, anchor="w",
                text=ts + nick, fill=nick_col, font=nick_font,
                tags="role_accent"
            )
            bbox = self.canvas.bbox(nick_id)
            offset_x = (bbox[2] - chat_x1 + 4) if bbox else (104 if idx != 0 else 128)
            avail_w = max(40, chat_x2 - (chat_x1 + offset_x) - 6)
            max_chars = max(8, int(avail_w / max(5, preview_sz * 0.65)))

            self.canvas.create_text(
                chat_x1 + offset_x, ry1 + row_h // 2, anchor="w",
                text=msg[:max_chars] + ("..." if len(msg) > max_chars else ""),
                fill=msg_col,
                font=link_font if msg_tag == "role_link" else msg_font,
                tags=msg_tag
            )

        # 5. Список пользователей справа (UserList)
        ul_x1 = chat_x2 + 4
        ul_y1 = chat_y1
        ul_x2 = x0 + w - 4
        ul_y2 = y0 + h - 4

        self.canvas.create_rectangle(ul_x1, ul_y1, ul_x2, ul_y2, fill=c_bg1, outline="#888888", tags="role_bg")
        self.canvas.create_rectangle(ul_x1 + 1, ul_y1 + 1, ul_x2 - 1, ul_y1 + 20, fill=c_panel, outline="", tags="role_panel")
        self.canvas.create_text(ul_x1 + 6, ul_y1 + 10, anchor="w", text="В чате (4)", fill=c_text, font=("Segoe UI", 8, "bold"), tags="role_text")

        users = ["Администратор", "Алексей", "Мария", "Елена"]
        for idx, uname in enumerate(users):
            uy = ul_y1 + 28 + idx * 18
            self.canvas.create_oval(ul_x1 + 6, uy - 3, ul_x1 + 12, uy + 3, fill=c_accent, outline="", tags="role_accent")
            self.canvas.create_text(ul_x1 + 16, uy, anchor="w", text=uname, fill=c_text, font=("Segoe UI", 8), tags="role_text")

        # 6. Поле ввода сообщения
        in_x1 = chat_x1
        in_y1 = chat_y2 + 4
        in_x2 = chat_x2
        in_y2 = y0 + h - 4
        self.canvas.create_rectangle(in_x1, in_y1, in_x2, in_y2, fill=c_bg1, outline="#888888", tags="role_bg")
        self.canvas.create_text(in_x1 + 8, (in_y1 + in_y2) // 2, anchor="w", text="Введите сообщение...", fill="#888888", font=input_font, tags="role_bg")

        # Привязка кликов для быстрой настройки цвета элемента
        if self.on_element_click:
            for tag, role in [
                ("role_bg", "bg"),
                ("role_panel", "panel"),
                ("role_text", "text"),
                ("role_accent", "accent"),
                ("role_link", "link"),
            ]:
                self.canvas.tag_bind(tag, "<Button-1>", lambda e, r=role: self.on_element_click(r))
