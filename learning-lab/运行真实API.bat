@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   第三步实验：接入真实天气 API
echo ========================================
echo.
if "%DEEPSEEK_KEY%"=="" set /p DEEPSEEK_KEY=请粘贴 DeepSeek API key（sk- 开头），回车：
"C:\Users\wfx21\.workbuddy\binaries\python\versions\3.13.12\python.exe" step3_real.py
echo.
echo 运行结束。按任意键关闭窗口。
pause >nul
