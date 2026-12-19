@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   temperature 实验：同一个问题，改一个数字
echo ========================================
echo.
python temperature_lab.py
echo.
echo 运行结束。按任意键关闭窗口。
pause >nul
