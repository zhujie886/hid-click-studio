@echo off
setlocal

for /f "tokens=2 delims==" %%P in ('wmic process where "name='pythonw.exe' and commandline like '%%glass_server.py%%'" get ProcessId /value 2^>nul ^| find "="') do (
    taskkill /PID %%P /F >nul 2>nul
)

echo 已关闭旧网页后台服务。
pause
