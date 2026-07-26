@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Khong tim thay moi truong .venv.
    pause
    exit /b 1
)

echo Dang chay kiem thu...
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 (
    echo Kiem thu that bai. Dung dong goi.
    pause
    exit /b 1
)

echo Dang dong goi QR_BBTH_Tool.exe...
".venv\Scripts\python.exe" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name QR_BBTH_Tool ^
    --icon "assets\app_icon.ico" ^
    --add-data "assets\app_icon.png;assets" ^
    main.py

if errorlevel 1 (
    echo Dong goi that bai.
    pause
    exit /b 1
)

echo.
echo Hoan tat: %CD%\dist\QR_BBTH_Tool.exe
pause
endlocal
