"""Windows control center for the EvoFox Ronin TKL Wired (320F:5055)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF, QRadialGradient
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QColorDialog, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox, QPushButton, QSizePolicy,
    QSlider, QStackedWidget, QVBoxLayout, QWidget,
)

from hardware import colors, effects, keymap, macros, protocol
from hardware.profile_store import ProfileStore
from hardware.ronin_device import DeviceError, RoninDevice, enumerate_devices

ROOT = Path(__file__).resolve().parent
LAYOUT = json.loads((ROOT / "hardware" / "layout.json").read_text(encoding="utf-8"))["keys"]
APP_ICON = ROOT / "assets" / "ronin_jt.svg"
USER_LOGO = ROOT / "assets" / "jay_thorat_logo.jpg"
STYLE = """
QWidget{color:#eeeef0;font-family:'Segoe UI'}
QMainWindow,QWidget#gamingShell{background:#101114}
QWidget#sidebar{background:#111216;border-right:1px solid #303137}
QLabel#brand{color:#ffffff;font-size:25px;font-weight:800;letter-spacing:2px}
QLabel#muted{color:#a1a3ad;font-size:12px}
QLabel#heading{color:#ffffff;font-size:27px;font-weight:700}
QPushButton{background:#22242a;color:#eeeef0;border:1px solid #393b43;border-radius:6px;padding:8px 11px}
QPushButton:hover{background:#303239;border-color:#f05454}
QPushButton:pressed{background:#3b272b}
QPushButton#navButton{text-align:left;padding:11px 14px;background:#17191e;border:1px solid #2b2d34;font-weight:600}
QPushButton#navButton:hover{border-color:#f05454;background:#252127}
QPushButton#navButton:checked{background:#302024;border:1px solid #b63e45;border-left:4px solid #ff525a;color:#ffffff}
QPushButton#primary{background:#d33b46;border:1px solid #f15a62;color:#ffffff;font-weight:700}
QPushButton#primary:hover{background:#ed4953}
QPushButton#key{padding:2px;background:#202228;border:1px solid #3b3e47;font-size:12px}
QPushButton#key:checked{border:2px solid #ff525a;background:#3a2329}
QComboBox,QLineEdit,QListWidget{background:#14161b;border:1px solid #393c45;border-radius:6px;padding:7px;color:#eeeef0;selection-background-color:#a72f38}
QComboBox QAbstractItemView{background:#1b1d23;color:#eeeef0;selection-background-color:#a72f38}
QSlider::groove:horizontal{height:5px;background:#393b44;border-radius:2px}
QSlider::sub-page:horizontal{background:#d33b46;border-radius:2px}
QSlider::handle:horizontal{background:#f15a62;width:14px;margin:-5px 0;border-radius:7px}
QCheckBox::indicator{width:15px;height:15px;background:#191b21;border:1px solid #575a65;border-radius:3px}
QCheckBox::indicator:checked{background:#d33b46;border-color:#f15a62}
QPushButton:disabled,QComboBox:disabled{color:#777984}
"""


def text_on_color(rgb):
    r, g, b = rgb
    return '#101114' if .2126 * r + .7152 * g + .0722 * b > 145 else '#ffffff'


class GamingPage(QWidget):
    """Graphite background with a restrained red light and angled panels."""

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        width, height = self.width(), self.height()
        base = QLinearGradient(0, 0, width, height)
        base.setColorAt(0, QColor('#17191e'))
        base.setColorAt(1, QColor('#0b0c10'))
        painter.fillRect(self.rect(), base)
        glow = QRadialGradient(QPointF(width * .94, height * .04), max(width, height) * .55)
        glow.setColorAt(0, QColor(125, 30, 39, 92))
        glow.setColorAt(1, QColor(25, 12, 18, 0))
        painter.fillRect(self.rect(), glow)
        painter.save()
        painter.setClipRect(QRectF(width * .62, 0, width * .38, height))
        painter.setPen(QPen(QColor(180, 73, 81, 33), 1))
        for x in range(int(width * .62) - height, width + height, 32):
            painter.drawLine(QPointF(x, height), QPointF(x + height * .62, 0))
        painter.setPen(QPen(QColor(208, 75, 84, 65), 2))
        for offset in (0, 20, 40):
            painter.drawPolyline(QPolygonF([QPointF(width * .72 + offset, 0),
                QPointF(width * .84 + offset, height * .18), QPointF(width + offset, height * .18)]))
        painter.restore()
        painter.setPen(QPen(QColor('#b93640'), 2))
        painter.drawLine(QPointF(28, 8), QPointF(86, 8))
        painter.end()


class KeyboardPreview(QWidget):
    """Position keys using the layout's fractional key units."""

    def __init__(self):
        super().__init__()
        self.keys = []
        self.setMinimumHeight(230)
        self.setMaximumHeight(460)

    def add_key(self, button, item):
        button.setParent(self)
        self.keys.append((button, item))
        self.arrange_keys()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange_keys()

    def arrange_keys(self):
        if not self.keys:
            return
        units_w = max(k['x'] + k['w'] for _, k in self.keys)
        units_h = max(k['y'] + k['h'] for _, k in self.keys)
        scale = min(max(1, self.width() - 4) / units_w,
                    max(1, self.height() - 4) / units_h)
        left = (self.width() - units_w * scale) / 2
        top = (self.height() - units_h * scale) / 2
        gap = min(5, max(2, scale * .07))
        for button, key in self.keys:
            x = round(left + key['x'] * scale + gap / 2)
            y = round(top + key['y'] * scale + gap / 2)
            right = round(left + (key['x'] + key['w']) * scale - gap / 2)
            bottom = round(top + (key['y'] + key['h']) * scale - gap / 2)
            button.setGeometry(x, y, max(1, right - x), max(1, bottom - y))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ronin Control Center | JAY THORAT")
        if USER_LOGO.is_file():
            self.setWindowIcon(QIcon(str(USER_LOGO)))
        elif APP_ICON.is_file():
            self.setWindowIcon(QIcon(str(APP_ICON)))
        self.resize(1240, 820)
        self.store = ProfileStore()
        self.device: RoninDevice | None = None
        self.settings, self.table, self.key_colors, self.macro_list = self.store.get(self.store.active)
        self.selected: dict[int, dict] = {}
        self.rgb = (166, 108, 255)
        self.key_buttons: dict[int, QPushButton] = {}
        shell = QWidget(); shell.setObjectName('gamingShell'); row = QHBoxLayout(shell); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(0)
        sidebar = QWidget(); sidebar.setObjectName('sidebar')
        nav = QVBoxLayout(sidebar); nav.setContentsMargins(18, 22, 18, 18); nav.setSpacing(9)
        if USER_LOGO.is_file():
            logo = QLabel(); logo.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            logo.setPixmap(QPixmap(str(USER_LOGO)).scaled(82, 82, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            nav.addWidget(logo)
        brand = QLabel("RONIN"); brand.setObjectName("brand"); nav.addWidget(brand)
        muted = QLabel("CONTROL CENTER"); muted.setObjectName("muted"); nav.addWidget(muted)
        nav.addSpacing(18)
        self.pages = QStackedWidget()
        self.page_names = ["Overview", "Lighting", "Key Remapping", "Macros", "Profiles"]
        for i, name in enumerate(self.page_names):
            b = QPushButton(name); b.setObjectName('navButton'); b.setCheckable(True); b.clicked.connect(lambda _=False, n=i: self.go(n)); nav.addWidget(b)
            if i == 0: self.nav_buttons = []
            self.nav_buttons.append(b)
        nav.addStretch()
        author = QLabel("JAY THORAT"); author.setObjectName("muted"); author.setStyleSheet("font-weight:700;letter-spacing:1px"); nav.addWidget(author)
        self.device_badge = QLabel("Disconnected"); self.device_badge.setObjectName("muted"); nav.addWidget(self.device_badge)
        row.addWidget(sidebar, 0)
        for page in (self.overview_page(), self.lighting_page(), self.remap_page(), self.macros_page(), self.profiles_page()):
            self.pages.addWidget(page)
        row.addWidget(self.pages, 1); self.setCentralWidget(shell)
        self.go(0); self.refresh_all()

    def header(self, title, desc):
        box = QWidget(); box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        layout = QVBoxLayout(box); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(4)
        a = QLabel(title); a.setObjectName("heading"); b = QLabel(desc); b.setObjectName("muted"); b.setWordWrap(True)
        layout.addWidget(a); layout.addWidget(b); return box

    def overview_page(self):
        w=GamingPage(); l=QVBoxLayout(w); l.setContentsMargins(28,25,28,20); l.addWidget(self.header("Ronin TKL Wired", "Hardware controls for Evision VID 320F / PID 5055."))
        l.addSpacing(18); self.status=QLabel("Not connected. Connect to read the keyboard's current settings."); self.status.setWordWrap(True); self.status.setStyleSheet("font-size:16px")
        connect=QPushButton("Connect and read keyboard"); connect.setObjectName("primary"); connect.clicked.connect(self.connect_device)
        l.addWidget(self.status); l.addWidget(connect,0,Qt.AlignLeft)
        note=QLabel("Connect performs read requests only. Every device write requires an explicit Apply or Save action. Macro definitions are stored locally; the keyboard does not expose a macro read command."); note.setWordWrap(True); note.setObjectName("muted"); l.addSpacing(14); l.addWidget(note); l.addStretch(); return w

    def lighting_page(self):
        w=GamingPage(); l=QVBoxLayout(w); l.setContentsMargins(28,22,28,18); l.addWidget(self.header("Lighting Studio", "Choose one of the keyboard's effects, tune it, or assign per-key RGB."))
        row=QHBoxLayout(); self.effect=QComboBox()
        for e in effects.EFFECTS: self.effect.addItem(e.name, e.value)
        self.effect.currentIndexChanged.connect(self.update_effect_controls)
        row.addWidget(QLabel("Effect")); row.addWidget(self.effect,1)
        self.color_button=QPushButton("Choose colour"); self.color_button.clicked.connect(self.choose_color); row.addWidget(self.color_button)
        l.addLayout(row)
        opts=QHBoxLayout(); self.brightness=QSlider(Qt.Horizontal); self.brightness.setRange(0,4)
        self.speed=QSlider(Qt.Horizontal); self.speed.setRange(0,4)
        opts.addWidget(QLabel("Brightness")); opts.addWidget(self.brightness,1); opts.addWidget(QLabel("Speed")); opts.addWidget(self.speed,1)
        self.direction=QComboBox(); self.direction.addItems(effects.DIRECTIONS); opts.addWidget(self.direction)
        self.rainbow=QCheckBox("Rainbow blend"); opts.addWidget(self.rainbow); l.addLayout(opts)
        self.keyboard_preview=KeyboardPreview()
        for item in LAYOUT:
            slot=keymap.slot_for_key(item)
            if slot is None: continue
            b=QPushButton(item["name"]); b.setObjectName("key"); b.setCheckable(True)
            b.clicked.connect(lambda checked, s=slot, x=item, btn=b: self.select_key(s,x,btn,checked))
            self.keyboard_preview.add_key(b, item)
            self.key_buttons[slot]=b
        l.addWidget(self.keyboard_preview,1)
        actions=QHBoxLayout(); pick=QPushButton("Paint selected keys"); pick.clicked.connect(self.paint_selected)
        clear=QPushButton("Clear selection"); clear.clicked.connect(self.clear_selection)
        apply=QPushButton("Apply lighting to keyboard"); apply.setObjectName("primary"); apply.clicked.connect(self.apply_lighting)
        actions.addWidget(pick); actions.addWidget(clear); actions.addStretch(); actions.addWidget(apply); l.addLayout(actions); return w

    def update_effect_controls(self):
        if not hasattr(self,"brightness"): return
        e=effects.effect_by_value(self.effect.currentData())
        self.brightness.setEnabled(e.brightness); self.speed.setEnabled(e.speed)
        self.direction.setEnabled(e.direction); self.rainbow.setEnabled(e.color and e.value!=19)

    def remap_page(self):
        w=GamingPage(); l=QVBoxLayout(w); l.setContentsMargins(28,22,28,18); l.addWidget(self.header("Key Remapping", "Select a key, choose its new action, then save the key table to the keyboard."))
        row=QHBoxLayout(); self.remap_key=QComboBox()
        for it in LAYOUT:
            if keymap.slot_for_key(it) is not None: self.remap_key.addItem(it["name"], keymap.slot_for_key(it))
        row.addWidget(QLabel("Physical key")); row.addWidget(self.remap_key,1)
        self.action_combo=QComboBox(); self.action_combo.addItem("Keyboard key", "key"); self.action_combo.addItem("Media action", "media"); self.action_combo.addItem("Mouse button", "mouse"); self.action_combo.addItem("Macro", "macro")
        row.addWidget(QLabel("Action type")); row.addWidget(self.action_combo,1); l.addLayout(row)
        self.action_value=QComboBox(); l.addWidget(self.action_value)
        self.action_combo.currentIndexChanged.connect(self.populate_actions); self.populate_actions()
        save=QPushButton("Save remapping to keyboard"); save.setObjectName("primary"); save.clicked.connect(self.save_remapping); l.addWidget(save,0,Qt.AlignLeft)
        self.remap_info=QLabel("Choose a physical key to view its current action."); self.remap_info.setObjectName("muted"); l.addWidget(self.remap_info); self.remap_key.currentIndexChanged.connect(self.show_remap); self.show_remap(); l.addStretch(); return w

    def macros_page(self):
        w=GamingPage(); l=QVBoxLayout(w); l.setContentsMargins(28,22,28,18); l.addWidget(self.header("Macro Library", "Create simple keyboard sequences, assign them in Key Remapping, then save the macro block and key table."))
        self.macro_name=QLineEdit(); self.macro_name.setPlaceholderText("Macro name")
        self.macro_text=QLineEdit(); self.macro_text.setPlaceholderText("Example: Ctrl+C, wait 100 ms, Ctrl+V")
        l.addWidget(self.macro_name); l.addWidget(self.macro_text)
        row=QHBoxLayout(); add=QPushButton("Add macro"); add.clicked.connect(self.add_macro); remove=QPushButton("Remove selected"); remove.clicked.connect(self.remove_macro); row.addWidget(add); row.addWidget(remove); l.addLayout(row)
        self.macros_widget=QListWidget(); l.addWidget(self.macros_widget,1)
        save=QPushButton("Save macros to keyboard"); save.setObjectName("primary"); save.clicked.connect(self.save_macros); l.addWidget(save,0,Qt.AlignLeft)
        tip=QLabel("Supported input: comma-separated keys or modifier chords (Ctrl, Shift, Alt, Win + A–Z/0–9/F1–F12/Enter/Space) and 'wait N ms'. Definitions are kept per profile on this PC."); tip.setWordWrap(True); tip.setObjectName("muted"); l.addWidget(tip); return w

    def profiles_page(self):
        w=GamingPage(); l=QVBoxLayout(w); l.setContentsMargins(28,22,28,18); l.addWidget(self.header("Profiles", "Profiles are stored locally. Load edits locally, then use Apply profile to write them to the keyboard."))
        self.profile_list=QListWidget(); l.addWidget(self.profile_list,1)
        row=QHBoxLayout(); self.profile_name=QLineEdit(); self.profile_name.setPlaceholderText("New profile name"); row.addWidget(self.profile_name,1)
        for label,fn in (("Create",self.create_profile),("Load",self.load_profile),("Delete",self.delete_profile)):
            b=QPushButton(label); b.clicked.connect(fn); row.addWidget(b)
        l.addLayout(row); apply=QPushButton("Apply profile to keyboard"); apply.setObjectName("primary"); apply.clicked.connect(self.apply_profile); l.addWidget(apply,0,Qt.AlignLeft); return w

    def go(self, index):
        self.pages.setCurrentIndex(index)
        for i,b in enumerate(self.nav_buttons): b.setChecked(i==index)
        if index==4: self.refresh_profiles()

    def connect_device(self):
        try:
            devices=enumerate_devices()
            if not devices: raise DeviceError("Ronin 320F:5055 control interface was not found. Check USB and close EvoFox's configurator, then retry.")
            if self.device: self.device.close()
            self.device=RoninDevice(devices[0]); self.status.setText("Reading settings, key map and per-key colours…")
            QApplication.processEvents()
            self.settings,self.table,self.key_colors=self.device.read_snapshot()
            self.store.put_current(self.settings,self.table,self.key_colors,self.macro_list)
            self.device_badge.setText("Ronin connected")
            self.status.setText(f"Connected: {devices[0].manufacturer} {devices[0].product}. Current settings, key table and colour table read from device. Macro contents cannot be read by this protocol.")
            self.refresh_all()
        except Exception as e:
            if self.device:
                self.device.close(); self.device=None
            self.device_badge.setText("Disconnected")
            self.status.setText(str(e)); QMessageBox.warning(self,"Connection failed",str(e))

    def require_device(self):
        if not self.device:
            QMessageBox.information(self,"Connect keyboard","Connect and read the keyboard first."); return False
        return True

    def select_key(self,slot,item,button,checked):
        if checked: self.selected[slot]=item
        else: self.selected.pop(slot,None)

    def choose_color(self):
        c=QColorDialog.getColor(QColor(*self.rgb),self,"Choose key colour")
        if c.isValid(): self.rgb=(c.red(),c.green(),c.blue()); self.color_button.setStyleSheet(f"background:{c.name()};color:{text_on_color(self.rgb)}")

    def paint_selected(self):
        if not self.selected: QMessageBox.information(self,"Select keys","Select one or more keys first."); return
        for slot in self.selected: self.key_colors.set(slot,self.rgb)
        self.settings.effect=19; self.settings.rainbow=False
        self.effect.setCurrentIndex(self.effect.findData(19)); self.rainbow.setChecked(False)
        self.update_effect_controls(); self.refresh_keys()

    def clear_selection(self):
        self.selected.clear()
        for b in self.key_buttons.values(): b.setChecked(False)

    def apply_lighting(self):
        if not self.require_device(): return
        e=effects.effect_by_value(self.effect.currentData())
        self.settings.effect=e.value
        if e.brightness: self.settings.brightness=self.brightness.value()
        if e.speed: self.settings.speed=4-self.speed.value()
        if e.direction: self.settings.right_to_left=(self.direction.currentIndex()==0)
        if e.color:
            self.settings.color=self.rgb
            self.settings.rainbow=self.rainbow.isChecked() if e.value!=19 else False
        try:
            if e.value==19: self.device.apply_key_colors(self.key_colors)
            self.device.apply_settings(self.settings)
            self.persist_profile(); self.status.setText(f"Applied {e.name} lighting to keyboard.")
        except Exception as ex: QMessageBox.critical(self,"Apply failed",str(ex))

    def populate_actions(self):
        if not hasattr(self,"action_value"): return
        kind=self.action_combo.currentData(); self.action_value.clear()
        pairs={"key":sorted(keymap.KEYS.items(),key=lambda x:x[1]),"media":keymap.MEDIA,"mouse":keymap.MOUSE}
        if kind in pairs:
            for code,name in pairs[kind]: self.action_value.addItem(name,code)
        elif kind=="macro":
            for i,m in enumerate(self.macro_list): self.action_value.addItem(m.name,i)
        self.show_remap()

    def show_remap(self):
        if not hasattr(self,"remap_info"): return
        slot=self.remap_key.currentData(); self.remap_info.setText(f"Current action: {self.table.get(slot).describe([m.name for m in self.macro_list])}")

    def save_remapping(self):
        if not self.require_device(): return
        slot=self.remap_key.currentData(); kind=self.action_combo.currentData(); value=self.action_value.currentData()
        if value is None: QMessageBox.information(self,"Choose an action","Choose or create an action first."); return
        action={"key":keymap.Action.key,"media":keymap.Action.media,"mouse":keymap.Action.mouse,"macro":keymap.Action.macro}[kind](value)
        self.table.set(slot,action)
        try:
            self.device.apply_key_table(self.table,self.macro_list); self.persist_profile(); self.show_remap()
            QMessageBox.information(self,"Saved","Key table and current macro block sent to keyboard.")
        except Exception as e: QMessageBox.critical(self,"Save failed",str(e))

    def parse_macro(self,text):
        out=[]; names={v.lower():k for k,v in keymap.KEYS.items()}; mods={"ctrl":0xE0,"shift":0xE1,"alt":0xE2,"win":0xE3}
        for token in text.split(","):
            token=token.strip()
            if not token: continue
            if token.lower().startswith("wait ") and token.lower().endswith(" ms"):
                delay=int(token[5:-3].strip()); out.append(macros.Step(False,0,delay)); continue
            parts=[p.strip().lower() for p in token.split("+")]
            if not parts or parts[-1] not in names: raise ValueError(f"Unsupported key: {token}")
            hid=names[parts[-1]]; mod_hids=[mods[p] for p in parts[:-1] if p in mods]
            if len(mod_hids)!=len(parts)-1: raise ValueError(f"Unsupported modifier in: {token}")
            for m in mod_hids: out.extend((macros.Step(True,m),))
            out.extend((macros.Step(True,hid),macros.Step(False,hid)))
            for m in reversed(mod_hids): out.append(macros.Step(False,m))
        if not out: raise ValueError("Add at least one key or wait step.")
        return out

    def add_macro(self):
        name=self.macro_name.text().strip()
        if not name: QMessageBox.information(self,"Macro name","Enter a name."); return
        if len(self.macro_list)>=macros.MAX_MACROS: QMessageBox.warning(self,"Macro limit",f"Maximum {macros.MAX_MACROS} macros."); return
        try: new=macros.Macro(name,self.parse_macro(self.macro_text.text()))
        except Exception as e: QMessageBox.warning(self,"Macro format",str(e)); return
        self.macro_list.append(new); self.macro_name.clear(); self.macro_text.clear(); self.refresh_macros(); self.persist_profile()

    def save_macros(self):
        if not self.require_device(): return
        if not self.macro_list:
            QMessageBox.information(self,"No macros","Create at least one macro first."); return
        try:
            self.device.apply_macros(self.macro_list); self.persist_profile()
            QMessageBox.information(self,"Macros saved","The macro block was sent to the keyboard. Assign a macro to a key separately in Key Remapping.")
        except Exception as e: QMessageBox.critical(self,"Save macros failed",str(e))

    def remove_macro(self):
        i=self.macros_widget.currentRow()
        if i<0: return
        self.macro_list.pop(i); self.table.macro_deleted(i); self.refresh_macros(); self.populate_actions(); self.persist_profile()

    def persist_profile(self): self.store.put_current(self.settings,self.table,self.key_colors,self.macro_list)

    def refresh_all(self):
        self.rgb = self.settings.color
        if hasattr(self,"color_button"):
            self.color_button.setStyleSheet(f"background:rgb({self.rgb[0]},{self.rgb[1]},{self.rgb[2]});color:{text_on_color(self.rgb)}")
        self.effect.setCurrentIndex(max(0,self.effect.findData(self.settings.effect))); self.brightness.setValue(min(4,self.settings.brightness)); self.speed.setValue(4-min(4,self.settings.speed)); self.direction.setCurrentIndex(0 if self.settings.right_to_left else 1); self.rainbow.setChecked(self.settings.rainbow); self.update_effect_controls()
        self.refresh_keys(); self.refresh_macros(); self.refresh_profiles(); self.show_remap()

    def refresh_keys(self):
        for slot,b in self.key_buttons.items():
            rgb=self.key_colors.get(slot); b.setStyleSheet(f"background:rgb({rgb[0]},{rgb[1]},{rgb[2]});color:{text_on_color(rgb)}") if any(rgb) else b.setStyleSheet("")

    def refresh_macros(self):
        if not hasattr(self,"macros_widget"): return
        self.macros_widget.clear()
        for m in self.macro_list: self.macros_widget.addItem(f"{m.name} — {len(m.steps)} steps")
        if hasattr(self,"action_combo"): self.populate_actions()

    def refresh_profiles(self):
        if hasattr(self,"profile_list"):
            self.profile_list.clear(); self.profile_list.addItems(self.store.names()); self.profile_list.setCurrentRow(self.store.names().index(self.store.active))

    def create_profile(self):
        try: self.persist_profile(); self.store.create(self.profile_name.text()); self.profile_name.clear(); self.load_active_profile()
        except Exception as e: QMessageBox.warning(self,"Profile",str(e))

    def load_active_profile(self):
        self.settings,self.table,self.key_colors,self.macro_list=self.store.get(self.store.active); self.refresh_all()

    def load_profile(self):
        item=self.profile_list.currentItem()
        if item: self.persist_profile(); self.store.active=item.text(); self.store.save(); self.load_active_profile()

    def delete_profile(self):
        item=self.profile_list.currentItem()
        if not item: return
        try: self.store.delete(item.text()); self.load_active_profile()
        except Exception as e: QMessageBox.warning(self,"Profile",str(e))

    def apply_profile(self):
        if not self.require_device(): return
        try:
            if self.table.macro_slots() and not self.macro_list: raise ValueError("This profile refers to macros but has no local macro definitions. Recreate them before applying.")
            self.device.apply_key_colors(self.key_colors); self.device.apply_key_table(self.table,self.macro_list); self.device.apply_settings(self.settings); self.persist_profile()
            QMessageBox.information(self,"Profile applied",f"{self.store.active} settings, colours and key table applied.")
        except Exception as e: QMessageBox.critical(self,"Apply failed",str(e))

    def closeEvent(self,event):
        if self.device: self.device.close()
        event.accept()


def main():
    app=QApplication(sys.argv); app.setStyleSheet(STYLE); window=MainWindow(); window.show(); sys.exit(app.exec())


if __name__=="__main__": main()
