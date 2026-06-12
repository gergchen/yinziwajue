# realtime_monitor_wrapper.ps1 - Trading hours monitor with off-hours sleep
# Runs during market hours (9:30-11:30, 13:00-15:00), sleeps otherwise

$monitorScript = "D:\claude\yinziwajue\realtime_monitor.py"
$logFile = "D:\claude\yinziwajue\logs\monitor.log"

$logDir = Split-Path $logFile
if (!(Test-Path $logDir)) {
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
}

function Get-NextTradingStart {
    param([DateTime]$from)
    $today = $from.Date
    $morningStart   = $today.AddHours(9).AddMinutes(30)
    $morningEnd     = $today.AddHours(11).AddMinutes(30)
    $afternoonStart = $today.AddHours(13)
    $afternoonEnd   = $today.AddHours(15)

    if ($from -lt $morningStart) {
        $target = $morningStart
    }
    elseif ($from -ge $morningStart -and $from -lt $morningEnd) {
        $target = $from.AddMinutes(1)
    }
    elseif ($from -ge $morningEnd -and $from -lt $afternoonStart) {
        $target = $afternoonStart
    }
    elseif ($from -ge $afternoonStart -and $from -lt $afternoonEnd) {
        $target = $from.AddMinutes(1)
    }
    else {
        $target = $today.AddDays(1).AddHours(9).AddMinutes(30)
    }
    while ($target.DayOfWeek -eq 'Saturday' -or $target.DayOfWeek -eq 'Sunday') {
        $target = $target.Date.AddDays(1).AddHours(9).AddMinutes(30)
    }
    return $target
}

function Test-InTradingHours {
    param([DateTime]$t)
    $h = $t.Hour
    $m = $t.Minute
    $morning  = ($h -eq 9 -and $m -ge 30) -or ($h -eq 10) -or ($h -eq 11 -and $m -le 30)
    $afternoon = ($h -ge 13 -and $h -lt 15) -or ($h -eq 15 -and $m -eq 0)
    return ($morning -or $afternoon)
}

$msg = "[" + (Get-Date).ToString("yyyy-MM-dd HH:mm:ss") + "] Monitor started"
Write-Output $msg
Add-Content -Path $logFile -Value $msg -Encoding UTF8

while ($true) {
    $now = Get-Date

    if (Test-InTradingHours $now) {
        $ts = $now.ToString("yyyy-MM-dd HH:mm:ss")
        $msg = "[$ts] Running monitor check..."
        Write-Output $msg
        Add-Content -Path $logFile -Value $msg -Encoding UTF8
        try {
            python $monitorScript --mode alert 2>&1 | ForEach-Object {
                Write-Output $_
                Add-Content -Path $logFile -Value $_ -Encoding UTF8
            }
        } catch {
            $errMsg = "[$ts] Error: $_"
            Write-Output $errMsg
            Add-Content -Path $logFile -Value $errMsg -Encoding UTF8
        }
        Start-Sleep -Seconds 60
    }
    else {
        $nextStart = Get-NextTradingStart $now
        $sleepSecs = [int]($nextStart - $now).TotalSeconds
        $wakeStr = $nextStart.ToString("MM-dd HH:mm")
        $ts = $now.ToString("yyyy-MM-dd HH:mm:ss")
        $msg = "[$ts] Off-hours, sleeping until $wakeStr ($sleepSecs sec)"
        Write-Output $msg
        Add-Content -Path $logFile -Value $msg -Encoding UTF8
        Start-Sleep -Seconds $sleepSecs
        $wakeMsg = "[" + (Get-Date).ToString("yyyy-MM-dd HH:mm:ss") + "] Woke up, resuming monitor"
        Write-Output $wakeMsg
        Add-Content -Path $logFile -Value $wakeMsg -Encoding UTF8
    }
}