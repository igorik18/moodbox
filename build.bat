@echo off
chcp 65001 >nul
rem Сборка Moodbox.exe: результат в папке dist
cd /d "%~dp0"
if not exist .venv (
    py -3 -m venv .venv || python -m venv .venv
)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller
.venv\Scripts\pyinstaller --noconfirm --clean moodbox.spec || goto :error
echo.
echo Готово: dist\Moodbox.exe
pause
exit /b 0
:error
echo Сборка не удалась
pause
exit /b 1
