@echo off
chcp 65001 >nul
rem Run from source (creates the environment and installs the dependencies when needed)
cd /d "%~dp0"
if not exist .venv (
    py -3 -m venv .venv || python -m venv .venv
)
fc /b requirements.txt .venv\requirements.txt >nul 2>&1 || (
    .venv\Scripts\python -m pip install --upgrade pip
    .venv\Scripts\python -m pip install -r requirements.txt && copy /y requirements.txt .venv\requirements.txt >nul
)
start "" .venv\Scripts\pythonw.exe main.py
