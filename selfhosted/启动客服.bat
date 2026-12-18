@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   自建客服 - 本地启动
echo ========================================
echo.
if "%DEEPSEEK_KEY%"=="" set /p DEEPSEEK_KEY=请粘贴 DeepSeek API key（sk- 开头），回车：
if "%ADMIN_TOKEN%"=="" set ADMIN_TOKEN=change-me
python server.py
pause
