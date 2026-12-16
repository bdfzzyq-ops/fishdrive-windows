@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
where docker >nul 2>&1 || (echo Install Docker Desktop with Linux containers first. & pause & exit /b 1)
docker info >nul 2>&1 || (echo Start Docker Desktop first. & pause & exit /b 1)
if not exist .env powershell.exe -NoProfile -Command "$p=[guid]::NewGuid().ToString('N')+'Aa7'; Set-Content -LiteralPath '.env' -Encoding ASCII -Value ('ADMIN_PASSWORD='+$p)"
if not exist .env goto fail
for %%D in (data logs backups uploads) do if not exist %%D mkdir %%D
if not exist data\mode.txt echo preview>data\mode.txt
set "dc=docker compose -f compose.local.yml"
:menu
echo.
echo [1] Start / open dashboard   [2] Preview only
echo [3] Send only                [4] Send and confirm
echo [5] Delivery and stock log   [6] Stop server
echo [7] Show server logs         [8] Initial admin password
echo [9] Rebuild                 [0] Exit menu
echo Current delivery mode:
type data\mode.txt
set "action="
set /p "action=Choose: "
if "%action%"=="0" exit /b
if "%action%"=="1" goto startapp
if "%action%"=="2" echo preview>data\mode.txt
if "%action%"=="3" goto sendmode
if "%action%"=="4" goto shipmode
if "%action%"=="5" %dc% exec -T desk python -m app.drive_local
if "%action%"=="6" %dc% stop
if "%action%"=="7" %dc% logs --tail 35 desk
if "%action%"=="8" type .env
if "%action%"=="9" %dc% up -d --build
goto menu
:sendmode
choice /M "Send real links for matching orders"
if errorlevel 2 goto menu
echo send>data\mode.txt
goto menu
:shipmode
choice /M "Send real links and confirm eligible orders on Xianyu"
if errorlevel 2 goto menu
echo ship>data\mode.txt
goto menu
:startapp
%dc% up -d --wait --wait-timeout 240
if errorlevel 1 goto fail
start "" "http://127.0.0.1:17880"
goto menu
:fail
echo Startup failed. Check Docker Desktop and logs.
pause
