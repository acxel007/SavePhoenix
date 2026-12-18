@echo off
cd /d "%~dp0"
py -3 -c "import sys,tkinter;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 (
    py -3 -m pip install google-auth-oauthlib keyring requests
) else (
    python -c "import sys,tkinter;sys.exit(sys.version_info < (3,11))" >nul 2>&1
    if errorlevel 1 (
        echo Python 3.11+ with Tk required / Se requiere Python 3.11+ con Tk / Requer Python 3.11+ com Tk.
        echo README.md - README.en.md - README.pt.md
        pause
        exit /b 1
    )
    python -m pip install google-auth-oauthlib keyring requests
)
pause
