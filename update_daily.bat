@echo off
REM update_daily.bat — Windows Task Scheduler 入口
REM 每天 15:05 运行，增量更新日线数据
REM
REM 用法: 双击测试，或用 Task Scheduler 调用此文件

set "PYTHON=C:\Python314\python.exe"
set "SCRIPT=D:\claude\yinziwajue\update_data.py"
set "LOG=D:\claude\yinziwajue\reports\update_daily.log"

echo [%DATE% %TIME%] Starting update >> "%LOG%"
"%PYTHON%" "%SCRIPT%" >> "%LOG%" 2>&1
echo [%DATE% %TIME%] Done (exit=%ERRORLEVEL%) >> "%LOG%"
