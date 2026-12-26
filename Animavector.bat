@echo off
title Animavector
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
py servidor.py %*
if errorlevel 1 pause
