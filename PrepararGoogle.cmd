@echo off
cd /d "%~dp0"
py -3 -c "import sys,tkinter;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 (
    py -3 -m pip install google-auth-oauthlib keyring requests
) else (
    python -c "import sys,tkinter;sys.exit(sys.version_info < (3,11))" >nul 2>&1
    if errorlevel 1 (
        echo Instala Python 3.11 o superior con Tk y el lanzador py. Consulta LEEME.txt.
        pause
        exit /b 1
    )
    python -m pip install google-auth-oauthlib keyring requests
)
pause
