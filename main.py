import os
import sys
import socket
import threading
import colorsys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser, font as tkfont

from color_engine import BASE_COLORS, TV_MODES, encode_preset, decode_preset
from skin_processor import generate_skin_folder
from skin_manager import SkinManager, sanitize_folder_name, PREFIX, MAX_SKINS
from preview_widget import LiveChatPreview

HELP_TEXT = """ГЕНЕРАТОР ЦВЕТОВЫХ ТЕМ ДЛЯ COMMFORT 6 — СПРАВКА

Программа позволяет за пару кликов создавать собственные цветовые оболочки для клиента CommFort 6 на базе любого стандартного скина (Modern, Classic, Touch, Flat и др.) с живым предпросмотром.

1. РАСПОЛОЖЕНИЕ И ЭТАЛОННЫЙ СКИН
• Папка Skins — путь к директории оболочек установленного CommFort 6 (по умолчанию: C:\\Program Files (x86)\\CommFort\\Skins). Если клиент установлен в другую папку, укажите её через кнопку «Обзор...».
• Основа — выбор базового скина (.zip-архива или папки), от которого берутся форма кнопок, шрифты, иконки и структура интерфейса. Рекомендуемые основы: Modern.zip, Touch.zip, Classic.zip.

ВАЖНО: Если CommFort 6 установлен в системную папку Program Files, запускайте генератор от имени Администратора, чтобы Windows разрешила запись готового .zip-файла в папку Skins.

2. ОСНОВНОЙ ЦВЕТ
• 12 быстрых кнопок — мгновенный выбор базового оттенка (Красный, Оранжевый, Жёлтый, Лаймовый, Зелёный, Бирюзовый, Голубой, Синий, Индиго, Фиолетовый, Пурпурный, Малиновый).
• Ползунок «Точный оттенок» — плавная настройка цвета по всему цветовому кругу (от 0 до 359 градусов) для подбора промежуточных тонов.

3. РЕЖИМ ИЗОБРАЖЕНИЯ
Работает по принципу пресетов изображения в телевизоре, меняя баланс яркости, насыщенности и контраста всей оболочки:
• Стандартный — сбалансированная заводская палитра со спокойным фоном чата и выразительными панелями.
• Динамичный — более сочный, яркий фон сообщений и насыщенные элементы управления.
• Контрастный — максимально светлый фон окна чата в сочетании с глубокими, плотными плашками и тёмными панелями для резкого разделения блоков.
• Пастельный — мягкие, приглушённые тона с пониженной контрастностью, комфортные для глаз при долгом общении.
• Ночной — полноценная тёмная тема: глубокий тёмный фон чата и списков, приглушённые плашки облачков и светлый читаемый текст.

4. ПОЛЬЗОВАТЕЛЬСКАЯ НАСТРОЙКА (РУЧНОЙ ПОДБОР)
Позволяет раскрасить ключевые элементы интерфейса по отдельности:
• Включите галочку «Включить ручной подбор цветов для элементов» или просто кликните мышкой прямо по нужному элементу на макете в окне живого мини-превью справа.
• Доступные элементы: Фон чата, Панели, Текст, Ники, Ссылки.
• Программа автоматически следит за читаемостью текста и не даст шрифту слиться с выбранным фоном.

5. ЖИВОЕ МИНИ-ПРЕВЬЮ И ОБМЕН ТЕМАМИ В ЧАТЕ
• Окно справа показывает макет интерфейса CommFort 6 с реальными кнопками выбранного базового скина и обновляется мгновенно.
• Копировать код темы — сохраняет текущие настройки в буфер обмена в виде компактной ссылки (вида [url=CF6:...]Имя_скина[/url]). Эту строку можно отправить в канал или приват другому пользователю.
• Клик по ссылке в чате или кнопка «Вставить код из буфера» — загружает тему из чата прямо в редактор для просмотра и установки.

6. СОХРАНЕНИЕ И УПРАВЛЕНИЕ СОЗДАННЫМИ ТЕМАМИ (ДО 10 ШТ.)
Все созданные программой темы получают префикс «CFColor_», поэтому родные оболочки CommFort 6 никогда не затрагиваются.

7. ШРИФТ ЗАГОЛОВКА ОБЛАЧКОВ (ВРЕМЯ И НИК)
• Позволяет выбрать любую системную гарнитуру и размер (8–16 pt) для оформления времени и имени отправителя в режиме облачков сообщений (в классическом режиме ленты без облачков CommFort 6 использует системный шрифт из настроек клиента).

Как включить тему в CommFort 6:
1. Откройте в чате: Настройка программы -> Вид -> Программа -> Графическая оболочка.
2. Выберите тему с префиксом «CFColor_...» из выпадающего списка (перезапуск клиента CommFort не требуется).

Лимит 10 тем и защита от удаления:
• Программа хранит до 10 сгенерированных оболочек, чтобы не засорять список в настройках чата.
• При создании 11-й темы автоматически удаляется самая старая тема со статусом «Обычный (автозамена)».
• Темы со статусом «Защищён» никогда не удаляются автоматически. Если защищены все 10 слотов, программа предложит выбрать вручную, какую тему заменить.

Кнопки управления списком:
• Защитить / Снять — поставить или снять замок с выбранной темы.
• Загрузить — вернуть настройки выбранной темы на экран для доработки.
• Удалить — полностью удалить .zip-файл темы с диска.

--------------------------------------------------------------------
Разработка и идея при участии ИИ-ассистента Google Gemini
====================================================================

"""


def get_app_dir():
    """Возвращает папку запуска скрипта или скомпилированного .exe."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def register_cf6_protocol():
    """Регистрирует обработчик ссылок cf6: в реестре текущего пользователя (HKCU)."""
    if sys.platform != "win32":
        return
    try:
        import winreg
        if getattr(sys, "frozen", False):
            cmd = f'"{sys.executable}" "%1"'
        else:
            script_path = os.path.abspath(__file__)
            cmd = f'"{sys.executable}" "{script_path}" "%1"'

        key_path = r"Software\Classes\cf6"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:CommFort 6 Skin Theme")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path + r"\shell\open\command") as cmd_k:
            winreg.SetValueEx(cmd_k, "", 0, winreg.REG_SZ, cmd)
    except Exception:
        pass

SINGLE_INSTANCE_PORT = 49661


def send_uri_to_running_instance(uri_str):
    """Если генератор уже запущен, передаёт ему ссылку cf6: и возвращает True."""
    try:
        with socket.create_connection(("127.0.0.1", SINGLE_INSTANCE_PORT), timeout=0.4) as sock:
            sock.sendall(uri_str.encode("utf-8"))
        return True
    except OSError:
        return False

def hue_to_hex(hue_deg):
    r, g, b = colorsys.hsv_to_rgb((hue_deg % 360) / 360.0, 0.85, 0.90)
    return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"


class SkinGeneratorApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Генератор цветовых тем для CommFort 6")
        self.geometry("880x710")
        self.minsize(850, 690)
        icon_path = os.path.join(getattr(sys, "_MEIPASS", get_app_dir()), "app_icon.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        # Классический нативный стиль Windows
        style = ttk.Style(self)
        for theme_name in ("vista", "winnative", "xpnative", "clam"):
            if theme_name in style.theme_names():
                style.theme_use(theme_name)
                break

        self.manager = SkinManager(base_dir=get_app_dir())

        # Текущее состояние настроек
        self.selected_color_name = tk.StringVar(value="Синий")
        self.hue_var = tk.IntVar(value=BASE_COLORS["Синий"])
        self.mode_var = tk.StringVar(value="Стандартный")
        self.custom_enabled = tk.BooleanVar(value=False)
        self.protect_new_var = tk.BooleanVar(value=False)
        self.skin_name_var = tk.StringVar(value="Синий_Стандартный")
        self.font_family_var = tk.StringVar(value="По умолчанию (из скина)")
        self.font_size_var = tk.StringVar(value="По умолчанию")

        self.custom_colors = {
            "bg": (255, 255, 255),
            "panel": (210, 218, 232),
            "text": (15, 15, 15),
            "accent": (0, 90, 200),
            "link": (0, 128, 64),
        }

        self._build_ui()
        self._init_paths()

        register_cf6_protocol()
        self._start_uri_listener()
        if len(sys.argv) > 1 and "cf6:" in sys.argv[1].lower():
            uri_arg = sys.argv[1]
            self.after(150, lambda: self._load_from_uri(uri_arg))
    def _start_uri_listener(self):
        """Слушает локальный порт, чтобы ссылки из чата открывались в текущем окне."""
        def _listen():
            try:
                srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                srv.bind(("127.0.0.1", SINGLE_INSTANCE_PORT))
                srv.listen(5)
                while True:
                    conn, _ = srv.accept()
                    with conn:
                        data = conn.recv(8192).decode("utf-8", errors="ignore").strip()
                        if data and "cf6:" in data.lower():
                            self.after(0, lambda u=data: self._on_external_uri(u))
            except OSError:
                pass

        threading.Thread(target=_listen, daemon=True).start()

    def _on_external_uri(self, uri_str):
        self.deiconify()
        self.lift()
        self.focus_force()
        self._load_from_uri(uri_str)

    def _build_ui(self):
        main_pad = ttk.Frame(self, padding=10)
        main_pad.pack(fill="both", expand=True)

        # --- Верхняя панель: Путь к папке Skins и выбор базового скина ---
        top_box = ttk.LabelFrame(main_pad, text=" Расположение и эталонный скин ", padding=8)
        top_box.pack(fill="x", pady=(0, 8))

        ttk.Label(top_box, text="Папка Skins:").grid(row=0, column=0, sticky="w")
        self.dir_var = tk.StringVar(value=self.manager.skins_dir)
        ttk.Entry(top_box, textvariable=self.dir_var, state="readonly", width=55).grid(row=0, column=1, padx=6, sticky="ew")
        ttk.Button(top_box, text="Обзор...", command=self._browse_skins_dir).grid(row=0, column=2)

        ttk.Label(top_box, text="Основа:").grid(row=0, column=3, padx=(14, 4), sticky="w")
        self.base_skin_var = tk.StringVar()
        self.base_combo = ttk.Combobox(top_box, textvariable=self.base_skin_var, state="readonly", width=18)
        self.base_combo.grid(row=0, column=4, sticky="e")
        self.base_combo.bind("<<ComboboxSelected>>", self._on_base_skin_changed)
        ttk.Button(top_box, text="Справка", width=10, command=self._show_help_dialog).grid(row=0, column=5, padx=(10, 0))
        top_box.columnconfigure(1, weight=1)

        # --- Средняя часть: Слева настройки, Справа живое превью ---
        mid_frame = ttk.Frame(main_pad)
        mid_frame.pack(fill="both", expand=True)

        left_col = ttk.Frame(mid_frame)
        left_col.pack(side="left", fill="both", expand=True, padx=(0, 8))

        # 1. Выбор основного цвета (12 кнопок + ползунок оттенка)
        color_box = ttk.LabelFrame(left_col, text=" 1. Основной цвет ", padding=8)
        color_box.pack(fill="x", pady=(0, 8))

        grid_colors = ttk.Frame(color_box)
        grid_colors.pack(fill="x")

        for idx, (cname, hue_val) in enumerate(BASE_COLORS.items()):
            r, c = divmod(idx, 4)
            btn_frame = ttk.Frame(grid_colors)
            btn_frame.grid(row=r, column=c, padx=3, pady=3, sticky="ew")

            swatch = tk.Label(btn_frame, bg=hue_to_hex(hue_val), width=2, relief="solid", bd=1)
            swatch.pack(side="left", padx=(0, 4))

            btn = ttk.Button(
                btn_frame, text=cname, width=11,
                command=lambda n=cname, h=hue_val: self._select_base_color(n, h)
            )
            btn.pack(side="left", fill="x", expand=True)

        for c in range(4):
            grid_colors.columnconfigure(c, weight=1)

        slider_row = ttk.Frame(color_box)
        slider_row.pack(fill="x", pady=(6, 0))
        ttk.Label(slider_row, text="Точный оттенок:").pack(side="left")
        hue_scale = ttk.Scale(
            slider_row, from_=0, to=359, variable=self.hue_var,
            command=lambda _: self._on_hue_slide()
        )
        hue_scale.pack(side="left", fill="x", expand=True, padx=6)

        # 2. Режимы изображения (как в телевизоре)
        mode_box = ttk.LabelFrame(left_col, text=" 2. Режим изображения ", padding=8)
        mode_box.pack(fill="x", pady=(0, 8))

        modes_row = ttk.Frame(mode_box)
        modes_row.pack(fill="x")
        for mname in TV_MODES.keys():
            rb = ttk.Radiobutton(
                modes_row, text=mname, value=mname, variable=self.mode_var,
                command=self._on_mode_changed
            )
            rb.pack(side="left", padx=(0, 8))

        # 3. Пользовательский режим (ручная настройка 5 ключевых ролей)
        custom_box = ttk.LabelFrame(left_col, text=" 3. Пользовательская настройка ", padding=8)
        custom_box.pack(fill="x")

        ttk.Checkbutton(
            custom_box, text="Включить ручной подбор цветов для элементов",
            variable=self.custom_enabled, command=self._refresh_preview
        ).pack(anchor="w", pady=(0, 6))

        roles_row = ttk.Frame(custom_box)
        roles_row.pack(fill="x")
        role_labels = [
            ("bg", "Фон чата"),
            ("panel", "Панели"),
            ("text", "Текст"),
            ("accent", "Ники"),
            ("link", "Ссылки"),
        ]
        for r_key, r_title in role_labels:
            ttk.Button(
                roles_row, text=r_title, width=9,
                command=lambda k=r_key: self._pick_custom_color(k)
            ).pack(side="left", padx=(0, 4))

        # 4. Шрифт заголовка облачков (время и ник)
        font_box = ttk.LabelFrame(left_col, text=" 4. Шрифт заголовка сообщений (время и ник) ", padding=8)
        font_box.pack(fill="x", pady=(8, 0))

        ttk.Label(font_box, text="Гарнитура:").pack(side="left")
        self.font_combo = ttk.Combobox(
            font_box, textvariable=self.font_family_var, state="readonly", width=24
        )
        self.font_combo["values"] = self._build_font_list()
        self.font_combo.pack(side="left", padx=(6, 12))
        self.font_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_preview())

        ttk.Label(font_box, text="Размер:").pack(side="left")
        self.size_combo = ttk.Combobox(
            font_box, textvariable=self.font_size_var, state="readonly", width=14,
            values=["По умолчанию", "8", "9", "10", "11", "12", "13", "14", "15", "16"]
        )
        self.size_combo.pack(side="left", padx=(6, 0))
        self.size_combo.bind("<<ComboboxSelected>>", lambda _: self._refresh_preview())

        # Правая колонка: Живое мини-превью и кнопки обмена пресетами
        right_col = ttk.Frame(mid_frame)
        right_col.pack(side="right", fill="both")

        self.preview = LiveChatPreview(right_col, on_element_click=self._pick_custom_color)
        self.preview.pack(fill="both", expand=True)

        share_row = ttk.Frame(right_col)
        share_row.pack(fill="x", pady=(6, 0))
        ttk.Button(share_row, text="Копировать код темы", command=self._export_to_clipboard).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(share_row, text="Вставить код из буфера", command=self._import_from_clipboard).pack(side="right", fill="x", expand=True)

        # --- Нижняя панель: Сохранение и менеджер 10 созданных тем ---
        save_box = ttk.LabelFrame(main_pad, text=" Сохранение в CommFort 6 ", padding=8)
        save_box.pack(fill="x", pady=(8, 8))

        ttk.Label(save_box, text=f"Имя скина ({PREFIX}...):").pack(side="left")
        ttk.Entry(save_box, textvariable=self.skin_name_var, width=28).pack(side="left", padx=6)
        ttk.Checkbutton(save_box, text="Защитить от затирания", variable=self.protect_new_var).pack(side="left", padx=6)
        ttk.Button(save_box, text="Создать и установить скин", command=self._create_skin).pack(side="right")

        mgr_box = ttk.LabelFrame(main_pad, text=f" Созданные цветовые скины (лимит: {MAX_SKINS} шт.) ", padding=8)
        mgr_box.pack(fill="both", expand=True)

        cols = ("name", "status", "folder")
        self.tree = ttk.Treeview(mgr_box, columns=cols, show="headings", height=4)
        self.tree.heading("name", text="Название темы")
        self.tree.heading("status", text="Защита от удаления")
        self.tree.heading("folder", text="Папка в CommFort\\Skins")
        self.tree.column("name", width=220)
        self.tree.column("status", width=180, anchor="center")
        self.tree.column("folder", width=240)
        self.tree.pack(side="left", fill="both", expand=True)

        mgr_btns = ttk.Frame(mgr_box)
        mgr_btns.pack(side="right", fill="y", padx=(8, 0))
        ttk.Button(mgr_btns, text="Защитить / Снять", width=18, command=self._toggle_selected_lock).pack(pady=2)
        ttk.Button(mgr_btns, text="Загрузить", width=18, command=self._load_selected_preset).pack(pady=2)
        ttk.Button(mgr_btns, text="Удалить", width=18, command=self._delete_selected_skin).pack(pady=2)
    # --- Логика и обработчики событий ---

    def _init_paths(self):
        bases = self.manager.get_available_base_skins()
        self.base_combo["values"] = bases
        if bases:
            saved = self.manager.base_skin
            if saved in bases:
                self.base_skin_var.set(saved)
            else:
                first_base, *_ = bases
                default_pick = next((b for b in bases if "default" in b.lower() or "modern" in b.lower()), first_base)
                self.base_skin_var.set(default_pick)
                self.manager.base_skin = default_pick
            self._on_base_skin_changed()
        self._refresh_tree()
        self._refresh_preview()

    def _browse_skins_dir(self):
        chosen = filedialog.askdirectory(title="Выберите папку Skins клиента CommFort 6")
        if chosen:
            self.manager.skins_dir = chosen
            self.dir_var.set(chosen)
            self._init_paths()

    def _on_base_skin_changed(self, _event=None):
        base = self.base_skin_var.get()
        self.manager.base_skin = base
        if self.manager.skins_dir and base:
            self.preview.load_base_assets(os.path.join(self.manager.skins_dir, base))
            self._refresh_preview()

    def _select_base_color(self, name, hue_val):
        self.custom_enabled.set(False)
        self.selected_color_name.set(name)
        self.hue_var.set(hue_val)
        self.skin_name_var.set(f"{name}_{self.mode_var.get()}")
        self._refresh_preview()

    def _on_hue_slide(self):
        self.custom_enabled.set(False)
        h = int(self.hue_var.get())
        self.selected_color_name.set(f"Оттенок_{h}")
        self.skin_name_var.set(f"Оттенок_{h}_{self.mode_var.get()}")
        self._refresh_preview()

    def _on_mode_changed(self):
        self.custom_enabled.set(False)
        self.skin_name_var.set(f"{self.selected_color_name.get()}_{self.mode_var.get()}")
        self._refresh_preview()

    def _pick_custom_color(self, role):
        cur = tuple(self.custom_colors.get(role, (128, 128, 128)))
        picked_rgb, _hex = colorchooser.askcolor(color=cur, title="Выберите цвет элемента")
        if picked_rgb:
            self.custom_colors[role] = tuple(int(c) for c in picked_rgb)
            self.custom_enabled.set(True)
            self.skin_name_var.set("Пользовательский")
            self._refresh_preview()

    def _build_font_list(self):
        """Формирует список шрифтов: лучшие читаемые сверху, затем разделитель и все системные."""
        installed = sorted(
            {f for f in tkfont.families() if f and not f.startswith("@")},
            key=str.lower
        )
        installed_map = {f.lower(): f for f in installed}

        recommended = [
            "Segoe UI", "Tahoma", "Arial", "Verdana", "Calibri",
            "Roboto", "Trebuchet MS", "Georgia", "Consolas", "Comic Sans MS"
        ]
        top_picks = [installed_map[r.lower()] for r in recommended if r.lower() in installed_map]
        rest = [f for f in installed if f not in top_picks]

        result = ["По умолчанию (из скина)"] + top_picks
        if rest:
            result.append("────────────────────")
            result.extend(rest)
        return result

    def _current_settings(self):
        fam = self.font_family_var.get()
        if fam.startswith(("По умолчанию", "────")):
            fam = ""
        sz_raw = self.font_size_var.get()
        sz = int(sz_raw) if sz_raw.isdigit() else 0
        return {
            "hue": int(self.hue_var.get()),
            "mode": self.mode_var.get(),
            "custom_enabled": self.custom_enabled.get(),
            "custom_colors": self.custom_colors,
            "font_family": fam,
            "font_size": sz,
        }

    def _refresh_preview(self):
        self.preview.render(self._current_settings())

    def _refresh_tree(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        for item in self.manager.get_managed_skins():
            lock_txt = "🔒 Защищён" if item.get("protected") else "Обычный (автозамена)"
            self.tree.insert("", "end", iid=item["folder"], values=(item["display_name"], lock_txt, item["folder"]))

    def _ask_manual_replace_dialog(self, protected_items):
        """Окно выбора скина для затирания, если все 10 слотов защищены."""
        dlg = tk.Toplevel(self)
        dlg.title("Достигнут лимит защищенных скинов (10/10)")
        dlg.geometry("420x300")
        dlg.transient(self)
        dlg.grab_set()

        ttk.Label(
            dlg,
            text="Все 10 слотов защищены от перезаписи.\nВыберите скин, который можно заменить новым:",
            padding=10
        ).pack(anchor="w")

        lb = tk.Listbox(dlg, height=10)
        lb.pack(fill="both", expand=True, padx=10)
        for item in protected_items:
            lb.insert("end", f"{item['display_name']}  [{item['folder']}]")
        lb.selection_set(0)

        chosen_folder = {"val": None}

        def confirm():
            sel = lb.curselection()
            if sel:
                idx, *_ = sel
                chosen_folder["val"] = protected_items[idx]["folder"]
            dlg.destroy()

        btn_row = ttk.Frame(dlg, padding=10)
        btn_row.pack(fill="x")
        ttk.Button(btn_row, text="Заменить выбранный", command=confirm).pack(side="left")
        ttk.Button(btn_row, text="Отмена", command=dlg.destroy).pack(side="right")

        self.wait_window(dlg)
        return chosen_folder["val"]

    def _create_skin(self):
        sdir = self.manager.skins_dir
        base = self.base_skin_var.get()
        if not sdir or not os.path.isdir(sdir) or not base:
            messagebox.showerror("Ошибка", "Укажите папку Skins и выберите базовый скин CommFort 6.")
            return

        raw_name = self.skin_name_var.get().strip() or "Новая_тема"
        folder_name = sanitize_folder_name(raw_name)
        if not folder_name.lower().endswith(".zip"):
            folder_name = f"{folder_name}.zip"

        status, info = self.manager.check_slot_before_create(folder_name)
        if status == "NEED_USER_CHOICE":
            victim = self._ask_manual_replace_dialog(info)
            if not victim:
                return
            self.manager.delete_skin(victim)

        src_path = os.path.join(sdir, base)
        dst_path = os.path.join(sdir, folder_name)
        settings = self._current_settings()

        try:
            generate_skin_folder(src_path, dst_path, settings)
            self.manager.register_created_skin(
                folder_name=folder_name,
                display_name=raw_name,
                settings=settings,
                protected=self.protect_new_var.get()
            )
            self._refresh_tree()
            messagebox.showinfo(
                "Скин готов!",
                f"Оболочка «{folder_name}» успешно создана.\n\n"
                f"Откройте в CommFort 6: Настройка программы -> Вид -> Программа -> Графическая оболочка "
                f"и выберите «{folder_name}» (перезапуск чата не требуется)."
            )
        except Exception as e:
            messagebox.showerror("Ошибка генерации", f"Не удалось создать скин:\n{e}")

    def _toggle_selected_lock(self):
        sel = self.tree.selection()
        if sel:
            folder_id, *_ = sel
            self.manager.toggle_protection(folder_id)
            self._refresh_tree()

    def _delete_selected_skin(self):
        sel = self.tree.selection()
        if sel:
            folder_id, *_ = sel
            if messagebox.askyesno("Удаление", f"Удалить скин {folder_id}?"):
                self.manager.delete_skin(folder_id)
                self._refresh_tree()

    def _load_selected_preset(self):
        sel = self.tree.selection()
        if not sel:
            return
        folder_id, *_ = sel
        for item in self.manager.get_managed_skins():
            if item["folder"] == folder_id and item.get("settings"):
                self._apply_settings_dict(item["settings"], item["display_name"])
                break

    def _apply_settings_dict(self, st, title="Импорт"):
        self.hue_var.set(st.get("hue", 220))
        self.mode_var.set(st.get("mode", "Стандартный"))
        self.custom_enabled.set(st.get("custom_enabled", False))
        if "custom_colors" in st:
            self.custom_colors.update(st["custom_colors"])

        fam = st.get("font_family", "")
        self.font_family_var.set(fam if fam else "По умолчанию (из скина)")
        sz = int(st.get("font_size", 0))
        self.font_size_var.set(str(sz) if sz > 0 else "По умолчанию")

        self.skin_name_var.set(title)
        self._refresh_preview()
    def _export_to_clipboard(self):
        skin_name = self.skin_name_var.get().strip() or "Моя тема"
        code = encode_preset(self._current_settings(), skin_name=skin_name)
        self.clipboard_clear()
        self.clipboard_append(code)
        messagebox.showinfo(
            "Код скопирован",
            f"Ссылка на тему «{skin_name}» скопирована в буфер обмена!\n"
            f"Вставьте её в чат CommFort — она отобразится как аккуратная ссылка с названием."
        )

    def _import_from_clipboard(self):
        try:
            raw = self.clipboard_get()
            st = decode_preset(raw)
            self._apply_settings_dict(st, "Из_чата")
            messagebox.showinfo("Тема загружена", "Пресет из буфера обмена применен в окне предпросмотра!")
        except Exception as e:
            messagebox.showerror("Ошибка импорта", f"Не удалось прочитать код темы из буфера:\n{e}")

    def _load_from_uri(self, uri_str):
        """Загружает настройки темы, если программа открыта по клику на ссылку cf6: в чате."""
        try:
            st = decode_preset(uri_str)
            self._apply_settings_dict(st, "Из_ссылки_чата")
            messagebox.showinfo("Тема загружена", "Настройки темы успешно загружены из ссылки чата!")
        except Exception as exc:
            messagebox.showerror("Ошибка ссылки", f"Не удалось прочитать настройки из ссылки:\n{exc}")

    def _show_help_dialog(self):
        """Открывает всплывающее окно со справкой и прокруткой."""
        dlg = tk.Toplevel(self)
        dlg.title("Справка — Генератор цветовых тем для CommFort 6")
        dlg.geometry("640x520")
        dlg.minsize(520, 400)
        dlg.transient(self)

        frame = ttk.Frame(dlg, padding=10)
        frame.pack(fill="both", expand=True)

        text_box = tk.Text(
            frame, wrap="word", font=("Segoe UI", 9),
            bg="#ffffff", fg="#111111", padx=10, pady=8, relief="solid", bd=1
        )
        scroll = ttk.Scrollbar(frame, orient="vertical", command=text_box.yview)
        text_box.configure(yscrollcommand=scroll.set)

        scroll.pack(side="right", fill="y")
        text_box.pack(side="left", fill="both", expand=True)

        text_box.insert("1.0", HELP_TEXT)
        text_box.configure(state="disabled")

        btn_row = ttk.Frame(dlg, padding=(10, 0, 10, 10))
        btn_row.pack(fill="x")
        ttk.Button(btn_row, text="Закрыть", width=14, command=dlg.destroy).pack(side="right")


if __name__ == "__main__":
    if len(sys.argv) > 1 and "cf6:" in sys.argv[1].lower():
        if send_uri_to_running_instance(sys.argv[1]):
            sys.exit(0)
    app = SkinGeneratorApp()
    app.mainloop()
