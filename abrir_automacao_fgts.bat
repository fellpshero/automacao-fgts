@echo off
setlocal
cd /d "%~dp0"

if not exist "%~dp0.venv\Scripts\pythonw.exe" (
    echo Ambiente Python nao encontrado.
    echo Execute preparar_windows.bat uma vez antes de abrir o aplicativo.
    pause
    exit /b 1
)

start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0interface.py"
