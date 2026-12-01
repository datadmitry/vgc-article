@echo off
py -3.14 "%~dp0show_in_kompas.py" %*
if errorlevel 1 pause
