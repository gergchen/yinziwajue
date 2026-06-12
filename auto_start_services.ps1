<#
.SYNOPSIS
    auto_start_services.ps1 - 统一启动 & 守护所有服务 v2
.DESCRIPTION
    开机自启：股票API、实时监控、飞书Bot、仪表盘
    崩溃自动重启（带冷却期防循环），日志写入 logs/service_watchdog.log
    增强：目录检查、业务健康检查、崩溃计数、日志轮转
#>

$ErrorActionPreference = "Continue"
$ProjectRoot = "D:\claude\yinziwajue"
$LogFile = "$ProjectRoot\logs\service_watchdog.log"
$Python = "C:\Python314\python.exe"

# ── Crash cooldown config ──
$MAX_CRASH_BEFORE_COOLDOWN = 5
$COOLDOWN_SECONDS = 600  # 10 minutes

# ── Log rotation (keep max 2MB) ──
if (Test-Path $LogFile) {
    $logSize = (Get-Item $LogFile).Length
    if ($logSize -gt 2MB) {
        $rotated = $LogFile -replace '\.log$', "_$(Get-Date -Format 'yyyyMMdd_HHmmss').log"
        Move-Item $LogFile $rotated -Force
        "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] Log rotated: old log -> $rotated" | Add-Content -Path $LogFile -Encoding UTF8
    }
}

# Ensure log dir
if (!(Test-Path "$ProjectRoot\logs")) {
    New-Item -ItemType Directory -Path "$ProjectRoot\logs" -Force | Out-Null
}

function Log($msg) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $line = "[$ts] $msg"
    Write-Output $line
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

function Test-PortOpen($port) {
    try {
        $conn = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
        return ($null -ne $conn)
    } catch {
        return $false
    }
}

function Test-HttpHealth($url) {
    try {
        $resp = Invoke-WebRequest -Uri $url -TimeoutSec 5 -UseBasicParsing -ErrorAction Stop
        return $resp.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Start-ServiceMonitored($Name, $FilePath, $Arguments, $WorkDir, $CheckPort = 0) {
    # ── Directory check ──
    if ($FilePath -ne "streamlit" -and !(Test-Path $WorkDir)) {
        Log "$Name ABORT: working directory does not exist: $WorkDir"
        return $null
    }
    if ($FilePath -ne "streamlit" -and $FilePath -ne $Python -and !(Test-Path $FilePath)) {
        Log "$Name ABORT: executable not found: $FilePath"
        return $null
    }

    Log "Starting $Name ..."
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FilePath
    $psi.Arguments = $Arguments
    $psi.WorkingDirectory = $WorkDir
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8

    try {
        $proc = [System.Diagnostics.Process]::Start($psi)
        Log "$Name started (PID: $($proc.Id))"
        if ($CheckPort -gt 0) {
            $waited = 0
            while ($waited -lt 15) {
                Start-Sleep -Seconds 1
                $waited++
                if (Test-PortOpen $CheckPort) {
                    Log "$Name port $CheckPort is open (${waited}s)"
                    return $proc
                }
            }
            Log "$Name WARNING: port $CheckPort not open after ${waited}s"
        }
        return $proc
    } catch {
        Log "$Name FAILED to start: $_"
        return $null
    }
}

# ============================================================
# Main: start all services
# ============================================================
Log "=== Service Watchdog v2 Starting ==="
Log "Project: $ProjectRoot"

$services = @(
    @{
        Name = "StockAPI"
        File = $Python
        Args = "-m uvicorn backend.main:app --host 0.0.0.0 --port 8005"
        Dir  = "D:\c盘文件\市场认知引擎"
        Port = 8005
        HealthUrl = "http://localhost:8005/health"
        Proc = $null
        CrashCount = 0
        LastCrashTime = $null
    },
    @{
        Name = "RealtimeMonitor"
        File = $Python
        Args = "$ProjectRoot\realtime_monitor.py --mode watch --interval 60"
        Dir  = $ProjectRoot
        Port = 0
        HealthUrl = ""
        Proc = $null
        CrashCount = 0
        LastCrashTime = $null
    },
    # FeishuBot moved to feishu_poll.py (polling mode) - managed by FeishuPollBot task
    # @{
    #     Name = "FeishuBot"
    #     ...
    # },
    @{
        Name = "Dashboard"
        File = "streamlit"
        Args = "run $ProjectRoot\system_dashboard.py --server.port 8502 --server.headless true --server.address 0.0.0.0"
        Dir  = $ProjectRoot
        Port = 8502
        HealthUrl = "http://localhost:8502"
        Proc = $null
        CrashCount = 0
        LastCrashTime = $null
    }
)

foreach ($svc in $services) {
    if ($svc.Port -gt 0 -and (Test-PortOpen $svc.Port)) {
        Log "$($svc.Name) already running on port $($svc.Port), skipping start"
        $svc.Proc = $null
        continue
    }
    $proc = Start-ServiceMonitored $svc.Name $svc.File $svc.Args $svc.Dir $svc.Port
    $svc.Proc = $proc
    Start-Sleep -Seconds 3
}

Log "All services launched. Entering watchdog loop..."

# ============================================================
# Watchdog loop (60s interval)
# ============================================================
while ($true) {
    Start-Sleep -Seconds 60

    foreach ($svc in $services) {
        $proc = $svc.Proc
        $isAlive = $false

        # ── Check process alive ──
        if ($null -ne $proc) {
            try { $isAlive = !$proc.HasExited } catch { $isAlive = $false }
        }

        # ── Check port ──
        if ($svc.Port -gt 0 -and !(Test-PortOpen $svc.Port)) {
            $isAlive = $false
        }

        # ── Check HTTP health ──
        if ($isAlive -and $svc.HealthUrl -ne "") {
            if (!(Test-HttpHealth $svc.HealthUrl)) {
                Log "WATCHDOG: $($svc.Name) port open but health check FAILED"
                # Don't restart just for health failure, but log it
            }
        }

        # ── Restart if down ──
        if (!$isAlive) {
            $svc.CrashCount++
            $now = Get-Date

            # ── Crash cooldown ──
            if ($svc.CrashCount -ge $MAX_CRASH_BEFORE_COOLDOWN) {
                Log "WATCHDOG: $($svc.Name) crashed $($svc.CrashCount)x, cooling down ${COOLDOWN_SECONDS}s..."
                Start-Sleep -Seconds $COOLDOWN_SECONDS
                $svc.CrashCount = 0
            }

            Log "WATCHDOG: $($svc.Name) is DOWN (crash #$($svc.CrashCount)), restarting..."
            $proc = Start-ServiceMonitored $svc.Name $svc.File $svc.Args $svc.Dir $svc.Port
            $svc.Proc = $proc
            $svc.LastCrashTime = $now

            if ($null -eq $proc) {
                Log "WATCHDOG: $($svc.Name) restart FAILED, will retry next cycle"
            }
        }
    }
}

