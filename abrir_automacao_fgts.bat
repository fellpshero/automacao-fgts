@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if errorlevel 1 (
    echo Python Launcher nao encontrado.
    echo Instale o Python 3.10 ou mais recente com Tcl/Tk.
    pause
    exit /b 1
)

py -3 -c "import tkinter" >nul 2>&1
if errorlevel 1 (
    echo Tkinter nao esta disponivel.
    echo Reinstale o Python incluindo Tcl/Tk e o Python Launcher.
    pause
    exit /b 1
)

py -3 -c "import playwright" >nul 2>&1
if errorlevel 1 (
    echo Dependencias do projeto nao encontradas.
    echo Execute preparar_windows.bat para instalar as bibliotecas.
    pause
    exit /b 1
)

py -3 "%~dp0interface.py"
exit /b 0
