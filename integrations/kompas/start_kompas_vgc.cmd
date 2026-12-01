@echo off
py -3.14 "%~dp0start_kompas_vgc.py" %*
if errorlevel 1 pause
