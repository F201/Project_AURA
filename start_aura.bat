@echo off
cd /d "%~dp0"
echo Starting Project AURA silently via PM2 (no extra windows, no browser popup)...
call pm2.cmd delete all >nul 2>&1
call pm2.cmd start ecosystem.config.js
call pm2.cmd save >nul 2>&1
call pm2.cmd status
echo.
echo AURA is running in the background:
echo   Web Dashboard : http://localhost:5173
echo   AI Service    : http://localhost:8001
echo   Logs          : pm2 logs
echo   Stop          : pm2 stop all
