@echo off
chcp 65001 >nul
title 小肥猴 H3-tela Studio
cd /d "%~dp0"
if exist "..\python\python.exe" (
  "..\python\python.exe" -X utf8 -B server.py
) else (
  python -X utf8 -B server.py
)
pause
