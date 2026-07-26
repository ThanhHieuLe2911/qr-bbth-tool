@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Khong tim thay moi truong .venv.
    echo Hay tao .venv va cai requirements.txt truoc khi chay.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" main.py
endlocal

