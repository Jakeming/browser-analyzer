@echo off
chcp 65001 >nul
title browser-analyzer API Server
cd /d "E:\ProgramData\browser-analyzer"
echo.
echo ====================================
echo   browser-analyzer API Server
echo   http://localhost:8080
echo   测试面板: /api_test.html
echo ====================================
echo.
echo  提示: 关闭此窗口 = 停止服务
echo.
python server.py
pause
