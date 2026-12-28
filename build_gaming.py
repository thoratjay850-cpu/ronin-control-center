"""Build the gaming theme as a separate Windows app folder."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)

from PyInstaller.__main__ import run

run([
    "--noconfirm", "--clean", "--windowed", "--name", "RoninControlCenter",
    "--distpath", str(ROOT / "dist_gaming"),
    "--workpath", str(ROOT / "build_gaming_cache"),
    "--specpath", str(ROOT / "build_gaming_cache"),
    "--add-data", f"{ROOT / 'hardware' / 'layout.json'};hardware",
    "--add-data", f"{ROOT / 'assets' / 'ronin_jt.svg'};assets",
    "--add-data", f"{ROOT / 'assets' / 'jay_thorat_logo.jpg'};assets",
    "--add-data", f"{ROOT / 'LICENSE'};.",
    "--add-data", f"{ROOT / 'UPSTREAM_NOTICE.md'};.",
    str(ROOT / "main.py"),
])
