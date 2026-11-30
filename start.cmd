@echo off
rem Double-click to start Rooh & Clay. Options pass through, e.g.  start.cmd -Dev
title Rooh ^& Clay
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
if errorlevel 1 pause
