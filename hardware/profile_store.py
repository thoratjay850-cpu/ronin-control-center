"""Local profile storage for settings, remaps, per-key colours and macros."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

from . import colors, effects, keymap, macros, protocol


class ProfileStore:
    def __init__(self, path: Path | None = None):
        appdata = Path(os.environ.get("APPDATA") or Path.home())
        self.path = path or appdata / "RoninControlCenter" / "profiles.json"
        self.profiles: dict[str, dict] = {}
        self.active = "Default"
        self.load()

    @staticmethod
    def _empty() -> dict:
        settings = protocol.Settings()
        settings.effect = 6  # Normal/static single-colour preset
        settings.brightness = 4
        settings.speed = 2
        settings.color = (166, 108, 255)
        return {
            "settings": bytes(settings.raw).hex(),
            "keys": bytes(keymap.DEFAULT_TABLE).hex(),
            "colors": bytes(colors.TABLE_LEN).hex(),
            "macros": [],
        }

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            self.profiles = {"Default": self._empty()}
            return
        if not isinstance(raw, dict):
            self.profiles = {"Default": self._empty()}
            return

        # Migrate the starter's local-only profiles without losing its contents.
        source = raw.get("profiles", raw)
        if isinstance(source, dict):
            for name, item in source.items():
                if not isinstance(item, dict):
                    continue
                if "settings" in item and "keys" in item and "colors" in item:
                    self.profiles[str(name)] = self._validate(item)
                else:
                    self.profiles[str(name)] = self._migrate_preview(item)
        self.active = str(raw.get("active", "Default"))
        if not self.profiles:
            self.profiles["Default"] = self._empty()
        if self.active not in self.profiles:
            self.active = next(iter(self.profiles))

    def _validate(self, item: dict) -> dict:
        result = self._empty()
        for field, size in (("settings", protocol.FUNC_LEN), ("keys", keymap.TABLE_LEN),
                            ("colors", colors.TABLE_LEN)):
            try:
                data = bytes.fromhex(item[field])
                if len(data) == size:
                    result[field] = data.hex()
            except (KeyError, TypeError, ValueError):
                pass
        result["macros"] = []
        for value in item.get("macros", [])[:macros.MAX_MACROS]:
            try:
                macro = macros.Macro.from_json(value)
            except (KeyError, TypeError, ValueError):
                continue
            result["macros"].append(macro.to_json())
        if isinstance(item.get("legacy_macro_notes"), list):
            result["legacy_macro_notes"] = item["legacy_macro_notes"]
        return result

    def _migrate_preview(self, item: dict) -> dict:
        """Keep useful starter preview values in the new local profile format."""
        result = self._empty()
        settings = protocol.Settings()
        effect_names = {effect.name.lower(): effect.value for effect in effects.EFFECTS}
        old_effect = str(item.get("effect", "Normal")).replace(" (preview)", "").lower()
        if old_effect in effect_names:
            settings.effect = effect_names[old_effect]
        brightness = item.get("brightness", 80)
        try:
            settings.brightness = max(0, min(4, round(float(brightness) / 25)))
        except (TypeError, ValueError):
            pass
        result["settings"] = bytes(settings.raw).hex()

        # Old macro entries were descriptions only. Keep them in a separate field
        # so they are never mistaken for device macros or uploaded to the keyboard.
        notes = item.get("macros", [])
        if notes:
            result["legacy_macro_notes"] = notes
        return result

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"active": self.active, "profiles": self.profiles}
        fd, tmp_name = tempfile.mkstemp(prefix=".profiles-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp_name, self.path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def names(self) -> list[str]:
        return list(self.profiles)

    def current_data(self) -> dict:
        return self.profiles[self.active]

    def put_current(self, settings: protocol.Settings, table: keymap.KeyTable,
                    key_colors: colors.KeyColors, macro_list: list[macros.Macro]) -> None:
        previous = self.profiles.get(self.active, {})
        updated = {
            "settings": bytes(settings.raw).hex(),
            "keys": bytes(table.raw).hex(),
            "colors": bytes(key_colors.raw).hex(),
            "macros": [macro.to_json() for macro in macro_list],
        }
        if "legacy_macro_notes" in previous:
            updated["legacy_macro_notes"] = previous["legacy_macro_notes"]
        self.profiles[self.active] = updated
        self.save()

    def get(self, name: str) -> tuple[protocol.Settings, keymap.KeyTable, colors.KeyColors, list[macros.Macro]]:
        item = self.profiles[name]
        data = self._validate(item)
        macro_list = [macros.Macro.from_json(value) for value in data["macros"]]
        return (
            protocol.Settings.from_bytes(bytes.fromhex(data["settings"])),
            keymap.KeyTable(bytes.fromhex(data["keys"])),
            colors.KeyColors(bytes.fromhex(data["colors"])),
            macro_list,
        )

    def create(self, name: str) -> None:
        name = name.strip()
        if not name:
            raise ValueError("Profile name is required.")
        if name in self.profiles:
            raise ValueError("That profile already exists.")
        self.profiles[name] = self._empty()
        self.active = name
        self.save()

    def delete(self, name: str) -> None:
        if name == "Default":
            raise ValueError("The Default profile cannot be deleted.")
        self.profiles.pop(name, None)
        if not self.profiles:
            self.profiles["Default"] = self._empty()
        if self.active == name:
            self.active = next(iter(self.profiles))
        self.save()

