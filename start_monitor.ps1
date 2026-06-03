# start_monitor.ps1 - 启动监控系统
Write-Output "启动A股实时监控系统..."

# 启动监控仪表板 (端口8502)
Write-Output "启动监控仪表板 (端口8502)..."
Start-Process -FilePath "streamlit" -ArgumentList "run D:\claude\yinziwajue\monitor_dashboard.py --server.port 8502 --server.headless true" -WindowStyle Hidden

# 启动实时监控
Write-Output "启动实时监控..."
Start-Process -FilePath "powershell" -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File D:\claude\yinziwajue\monitor_wrapper.ps1" -WindowStyle Hidden

Write-Output "监控系统已启动！"
Write-Output "仪表板地址: http://localhost:8502"
Write-Output "按任意键退出..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
