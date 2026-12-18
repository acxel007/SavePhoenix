@echo off
cd /d "%~dp0"
set "PY=py -3"
if exist "..\runtime\python.exe" set "PY=..\runtime\python.exe"
%PY% -c "import tkinter" >nul 2>&1
if errorlevel 1 set "PY=python"
%PY% -m unittest discover -v && %PY% prueba.py && %PY% Demo.py && echo OK
pause
