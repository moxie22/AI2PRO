@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   第二步练习：改三行，看回答怎么变
echo ========================================
echo.
if "%DEEPSEEK_KEY%"=="" set /p DEEPSEEK_KEY=请粘贴 DeepSeek API key（sk- 开头），回车：
"C:\Users\wfx21\.workbuddy\binaries\python\versions\3.13.12\python.exe" step2_basics.py
echo.
echo 运行结束。按任意键关闭窗口。
pause >nul
