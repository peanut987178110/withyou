@echo off
rem ---------------------------------------------------------------------------
rem WithYou public demo: server in demo mode + optional Cloudflare quick tunnel.
rem
rem Guest accounts, their chat and their audio all live in backend\data\demo.*,
rem never in your own withyou.db / audio folder. Closing this window stops both
rem processes; guest data survives until it expires (12h) and is swept on the
rem next guest login or restart.
rem ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"

if "%WITHYOU_DB%"=="" set "WITHYOU_DB=%~dp0backend\data\demo.db"
if "%WITHYOU_AUDIO_DIR%"=="" set "WITHYOU_AUDIO_DIR=%~dp0backend\data\demo-audio"
if "%WITHYOU_GUEST_TTL_HOURS%"=="" set "WITHYOU_GUEST_TTL_HOURS=12"
if "%WITHYOU_MAX_GUESTS%"=="" set "WITHYOU_MAX_GUESTS=400"
set "WITHYOU_DEMO=1"
rem The tunnel is the only thing that sees the visitor's address, so the
rem per-address limits have to believe its forwarded header.
set "WITHYOU_TRUST_PROXY=1"

echo Starting WithYou in demo mode on http://127.0.0.1:8765
start "withyou-demo" cmd /c python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765
timeout /t 4 >nul

set "CF="
where cloudflared >nul 2>nul && set "CF=cloudflared"
if not defined CF if exist "%USERPROFILE%\cloudflared-dl\cloudflared.exe" set "CF=%USERPROFILE%\cloudflared-dl\cloudflared.exe"

if not defined CF goto notunnel

echo.
echo Opening a public tunnel. The https://....trycloudflare.com address is below.
echo Send that link to anyone. Keep this window open while the demo runs.
echo.
"%CF%" tunnel --url http://127.0.0.1:8765 --no-autoupdate
goto end

:notunnel
echo.
echo cloudflared was not found, so the demo is only reachable on this machine.
echo Install it once with:  winget install --id Cloudflare.cloudflared -e --source winget
echo Or download cloudflared.exe into %USERPROFILE%\cloudflared-dl\
echo.
pause

:end
endlocal
