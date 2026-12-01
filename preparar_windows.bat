@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if errorlevel 1 goto python_missing

py -3 -c "import sys; raise SystemExit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 goto python_version

py -3 -c "import tkinter" >nul 2>&1
if errorlevel 1 goto tkinter_missing

py -3 -m pip --version >nul 2>&1
if errorlevel 1 (
    echo Instale pip para o Python 3 da maquina antes de continuar.
    pause
    exit /b 1
)

if not exist "%USERPROFILE%\Downloads\GuiasFGTS" mkdir "%USERPROFILE%\Downloads\GuiasFGTS"

py -3 -m pip install -r requirements.txt
if errorlevel 1 goto install_failed

echo.
echo Preparacao concluida. Use abrir_automacao_fgts.bat para iniciar o aplicativo.
pause
exit /b 0

:python_missing
echo Instale o Python 3.10 ou mais recente com o Python Launcher para Windows.
goto failed

:python_version
echo A versao do Python encontrada e antiga. E necessario Python 3.10 ou mais recente.
goto failed

:tkinter_missing
echo Tkinter nao esta disponivel. Reinstale o Python incluindo Tcl/Tk and IDLE.
goto failed

:install_failed
echo Nao foi possivel instalar as dependencias. Verifique a conexao e tente novamente.
goto failed

:failed
pause
exit /b 1
