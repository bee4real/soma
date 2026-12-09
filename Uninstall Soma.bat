@echo off
title Uninstall Soma
powershell -NoProfile -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\Programs\Soma\installer\uninstall.ps1"
