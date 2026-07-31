@echo off
:: Stop EWS Spare Parts Tracking APP - Windows

echo Stopping APP on port 5001...

for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5001') do (
    echo Killing process PID: %%a
    taskkill /PID %%a /F >nul 2>&1
)

echo APP stopped.
pause
