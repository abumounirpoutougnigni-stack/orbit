@echo off
chcp 65001 >nul
title Installation Orbit Agent

:: Verifier les droits administrateur
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Demande d'elevation administrateur...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo === Installation de Orbit Agent ===
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0infra\installer-agent.ps1"
if %errorlevel% neq 0 (
    echo.
    echo [ERREUR] L'installation a rencontre un probleme.
    pause
    exit /b 1
)

echo.
echo Installation terminee avec succes.
pause
