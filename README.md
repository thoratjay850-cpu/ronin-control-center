# Ronin Control Center

Branded by JAY THORAT. The app uses the supplied logo in its window and sidebar.

The gaming theme uses a graphite background, angled red accents and a highlighted navigation sidebar. Build it with `build_gaming.py` to create the separate `dist_gaming\RoninControlCenter` folder.

Windows desktop utility for the EvoFox Ronin TKL Wired (VID `320F`, PID `5055`).

## Current implementation

- Reads settings, key map and per-key RGB data from the Ronin vendor HID interface.
- Writes the keyboard's effect, brightness, speed, direction and custom per-key colours.
- Edits key actions (keyboard, media, mouse or macro) and writes the device key table.
- Builds keyboard macros from simple comma-separated key chords and wait steps.
- Stores lighting, key maps, colours and macro definitions in local profiles.
- Device writes require explicit Apply/Save clicks; connecting only reads data.

The app has been connected to the physical Ronin Wired (`320F:5055`) and read its settings, key map and colour table. Macro definitions are not readable from this device protocol; keep the local profile that contains them. Actual device writes still need a first Apply validation. Avoid using the official configurator at the same time.

## Run from source

1. Install Python 3.10+ on Windows.
2. In this folder, run `py -m pip install -r requirements.txt`.
3. Run `py main.py`.

## Build Windows application

If Python, PySide6, hidapi and PyInstaller are installed, open `build_app.py` in IDLE and choose **Run > Run Module (F5)**. The final folder bundle is placed under `dist_final\RoninControlCenter`; run `RoninControlCenter.exe` while keeping its `_internal` folder beside it. The same build can be started with `python build_app.py` from a working command prompt.

## License and protocol attribution

This project includes and adapts protocol, key map, macro, effect and layout material from KeyDen. The resulting distribution is GPL-3.0-or-later; see `LICENSE` and `UPSTREAM_NOTICE.md`.
