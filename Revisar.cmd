@echo off
cd /d "%~dp0"
set "PY=py -3"
py -3 -c "import tkinter" >nul 2>&1
if errorlevel 1 set "PY=python"
%PY% -m unittest -v test_languages && %PY% prueba.py && %PY% Demo.py && echo OK
pause
