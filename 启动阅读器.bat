@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul || (echo [ERROR] Python not found in PATH & pause & exit /b 1)
echo Starting Ennead reader local server...
python serve.py
pause
