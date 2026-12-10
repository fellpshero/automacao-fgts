@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if errorlevel 1 goto python_missing
:python_check_ok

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
echo Python nao encontrado. Tentando instalar Python 3.12 via winget...
where winget >nul 2>&1
if errorlevel 1 (
    echo winget nao encontrado neste Windows.
    echo Baixe e instale o Python 3.10 ou mais recente em https://www.python.org/downloads/
    echo Marque a opcao "Add Python to PATH" e "py launcher" durante a instalacao.
    goto failed
)

winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
if errorlevel 1 (
    echo Falha ao instalar o Python automaticamente via winget.
    echo Baixe manualmente em https://www.python.org/downloads/
    goto failed
)

where py >nul 2>&1
if errorlevel 1 (
    echo.
    echo Python instalado com sucesso!
    echo Feche esta janela e execute preparar_windows.bat novamente para concluir a instalacao das bibliotecas.
    pause
    exit /b 0
)

echo Python instalado. Continuando a preparacao...
goto python_check_ok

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
