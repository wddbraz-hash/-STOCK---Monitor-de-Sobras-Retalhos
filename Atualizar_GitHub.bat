@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo [1/3] Extraindo dados do banco ARDIS Stock...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Export-Dados.ps1"

echo [2/3] Preparando envio para o GitHub...
git add .
git commit -m "Sync automatico %date% %time:~0,5%"

echo [3/3] Publicando no GitHub Pages...
git push origin main

echo.
echo Concluido!
timeout /t 4 >nul

