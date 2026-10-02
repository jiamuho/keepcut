@echo off
cd /d "%~dp0"

:: 优先采用无控制台窗口的 pythonw.exe 启动 (彻底去除黑框命令窗口)
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py %*
    exit /b 0
)

:: 兜底检测系统 pythonw
where pythonw >nul 2>nul
if %errorlevel% equ 0 (
    start "" pythonw main.py %*
    exit /b 0
)

:: 终极降级：若无 pythonw，使用 python 并由 main.py 自动隐藏黑框
if exist ".venv\Scripts\python.exe" (
    start "" ".venv\Scripts\python.exe" main.py %*
    exit /b 0
)

python main.py %*
