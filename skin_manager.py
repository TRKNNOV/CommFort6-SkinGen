import os
import json
import time
import shutil
import re

PREFIX = "CFColor_"
MAX_SKINS = 10
REGISTRY_FILE = "cf_skingen_registry.json"


def find_default_skins_dir():
    """Автоматически ищет папку Skins установленного клиента CommFort 6."""
    candidates = [
        r"C:\Program Files (x86)\CommFort\Skins",
        r"C:\Program Files\CommFort\Skins",
        os.path.join(os.environ.get("APPDATA", ""), "CommFort", "Skins"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "CommFort", "Skins"),
    ]
    for path in candidates:
        if path and os.path.isdir(path):
            return path
    return ""


def sanitize_folder_name(name):
    """Очищает имя скина от запрещенных в Windows символов и добавляет префикс."""
    clean = re.sub(r'[\\/*?:"<>|]', "", name).strip()
    if not clean:
        clean = f"Theme_{int(time.time())}"
    if not clean.startswith(PREFIX):
        clean = f"{PREFIX}{clean}"
    return clean


class SkinManager:
    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.path.dirname(os.path.abspath(__file__))
        self.registry_path = os.path.join(self.base_dir, REGISTRY_FILE)
        self.data = self._load_registry()

    def _load_registry(self):
        if os.path.exists(self.registry_path):
            try:
                with open(self.registry_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if "skins_dir" not in data or not os.path.isdir(data["skins_dir"]):
                        data["skins_dir"] = find_default_skins_dir()
                    data.setdefault("base_skin", "")
                    data.setdefault("items", [])
                    return data
            except Exception:
                pass
        return {
            "skins_dir": find_default_skins_dir(),
            "base_skin": "",
            "items": []
        }

    def save_registry(self):
        with open(self.registry_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    @property
    def skins_dir(self):
        return self.data.get("skins_dir", "")

    @skins_dir.setter
    def skins_dir(self, value):
        self.data["skins_dir"] = value
        self.save_registry()

    @property
    def base_skin(self):
        return self.data.get("base_skin", "")

    @base_skin.setter
    def base_skin(self, value):
        self.data["base_skin"] = value
        self.save_registry()

    def get_available_base_skins(self):
        """Возвращает список стандартных скинов (.zip или папок без префикса CFColor_)."""
        sdir = self.skins_dir
        if not sdir or not os.path.isdir(sdir):
            return []
        result = []
        for entry in os.listdir(sdir):
            if entry.startswith(PREFIX):
                continue
            full = os.path.join(sdir, entry)
            if os.path.isdir(full) or entry.lower().endswith(".zip"):
                result.append(entry)
        return sorted(result)

    def sync_items(self):
        """Синхронизирует реестр с реальными .zip и папками в CommFort\\Skins."""
        sdir = self.skins_dir
        if not sdir or not os.path.isdir(sdir):
            return []

        existing = {
            d for d in os.listdir(sdir)
            if d.startswith(PREFIX) and (os.path.isdir(os.path.join(sdir, d)) or d.lower().endswith(".zip"))
        }

        synced = [item for item in self.data["items"] if item["folder"] in existing]
        known = {item["folder"] for item in synced}

        for name in sorted(existing - known):
            disp = name[len(PREFIX):]
            if disp.lower().endswith(".zip"):
                disp = disp[:-4]
            synced.append({
                "folder": name,
                "display_name": disp,
                "protected": False,
                "created_at": os.path.getmtime(os.path.join(sdir, name)),
                "settings": {}
            })

        self.data["items"] = synced
        self.save_registry()
        return synced

    def get_managed_skins(self):
        return self.sync_items()

    def toggle_protection(self, folder_name):
        """Включает или снимает замок (защиту от перезаписи) для скина."""
        for item in self.data["items"]:
            if item["folder"] == folder_name:
                item["protected"] = not item.get("protected", False)
                self.save_registry()
                return item["protected"]
        return False

    def delete_skin(self, target_name):
        """Удаляет .zip архив или папку скина и убирает запись из реестра."""
        sdir = self.skins_dir
        if sdir:
            target = os.path.join(sdir, target_name)
            if os.path.isdir(target):
                shutil.rmtree(target, ignore_errors=True)
            elif os.path.isfile(target):
                os.remove(target)
        self.data["items"] = [i for i in self.data["items"] if i["folder"] != target_name]
        self.save_registry()
        
    def check_slot_before_create(self, desired_folder_name):
        """
        Проверяет лимит (10 скинов) перед созданием нового.
        Возвращает:
          ("OK", None) — место есть или имя перезаписывает существующий незащищенный скин
          ("AUTO_REPLACED", old_folder) — удален самый старый незащищенный скин
          ("NEED_USER_CHOICE", list_of_items) — все 10 слотов заняты защищенными скинами!
        """
        items = self.sync_items()

        # Если скин с таким же именем уже существует
        for item in items:
            if item["folder"] == desired_folder_name:
                if item.get("protected", False):
                    return ("NEED_USER_CHOICE", items)
                self.delete_skin(desired_folder_name)
                return ("AUTO_REPLACED", desired_folder_name)

        if len(items) < MAX_SKINS:
            return ("OK", None)

        # Ищем незащищенные скины и удаляем самый старый по дате создания
        unprotected = [i for i in items if not i.get("protected", False)]
        if unprotected:
            oldest = min(unprotected, key=lambda x: x.get("created_at", 0))
            old_folder = oldest["folder"]
            self.delete_skin(old_folder)
            return ("AUTO_REPLACED", old_folder)

        # Все 10 скинов защищены пользователем
        return ("NEED_USER_CHOICE", items)

    def register_created_skin(self, folder_name, display_name, settings, protected=False):
        """Сохраняет информацию о созданном скине в реестр."""
        self.data["items"] = [i for i in self.data["items"] if i["folder"] != folder_name]
        self.data["items"].append({
            "folder": folder_name,
            "display_name": display_name,
            "protected": protected,
            "created_at": time.time(),
            "settings": settings
        })
        self.save_registry()
