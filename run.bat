@echo off
chcp 65001 >nul
title WorkOut

cd /d "%~dp0"

where pythonw >nul 2>nul
if %errorlevel% equ 0 (
    start "" pythonw "%~dp0main.py" --minimized
    echo WorkOut 已在后台启动，请查看任务栏右下角托盘图标。
) else (
    start "" python "%~dp0main.py"
    echo WorkOut 已启动，请查看任务栏右下角托盘图标。
)

timeout /t 2 >nul
exit
