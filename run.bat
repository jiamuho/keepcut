@echo off
chcp 65001 >nul
title 眸选 (Glint) - 专业人像连拍智能选片系统
echo 正在启动「眸选 (Glint)」...
cd /d "%~dp0"
call .venv\Scripts\python.exe main.py
if %errorlevel% neq 0 (
    echo.
    echo 程序异常退出，错误码: %errorlevel%
    pause
)
