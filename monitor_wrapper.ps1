# realtime_monitor_wrapper.ps1 - 持续运行的实时监控
# 在交易时段内每分钟执行一次检查

$monitorScript = "D:\claude\yinziwajue\realtime_monitor.py"
$logFile = "D:\claude\yinziwajue\logs\monitor.log"

# 创建日志目录
$logDir = Split-Path $logFile
if (!(Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
}

Write-Output "[$(Get-Date)] 启动实时监控..." | Tee-Object -FilePath $logFile

while ($true) {
    $now = Get-Date
    $hour = $now.Hour
    $minute = $now.Minute
    
    # 检查是否在交易时段 (9:30-11:30, 13:00-15:00)
    $inMorningSession = ($hour -eq 9 -and $minute -ge 30) -or ($hour -eq 10) -or ($hour -eq 11 -and $minute -le 30)
    $inAfternoonSession = ($hour -ge 13 -and $hour -lt 15) -or ($hour -eq 15 -and $minute -eq 0)
    
    if ($inMorningSession -or $inAfternoonSession) {
        Write-Output "[$(Get-Date)] 执行监控检查..." | Tee-Object -FilePath $logFile -Append
        try {
            python $monitorScript --mode alert 2>&1 | Tee-Object -FilePath $logFile -Append
        } catch {
            Write-Output "[$(Get-Date)] 监控错误: $_" | Tee-Object -FilePath $logFile -Append
        }
    } else {
        Write-Output "[$(Get-Date)] 非交易时段，等待中..." | Tee-Object -FilePath $logFile -Append
    }
    
    # 等待1分钟
    Start-Sleep -Seconds 60
}
