@echo off
setlocal
python build_app.py
if errorlevel 1 (
  echo Build failed. Check Python, PySide6, hidapi, and PyInstaller installation.
  pause
  exit /b 1
)
echo.
echo Build complete. Check dist_final\RoninControlCenter\RoninControlCenter.exe
pause
