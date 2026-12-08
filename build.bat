@echo off
chcp 65001 >nul
rem Build Moodbox.exe into the dist folder
cd /d "%~dp0"
if not exist .venv (
    py -3 -m venv .venv || python -m venv .venv
)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller
.venv\Scripts\pyinstaller --noconfirm --clean moodbox.spec || goto :error
echo.
echo Done: dist\Moodbox.exe
pause
exit /b 0
:error
echo Build failed
pause
exit /b 1
