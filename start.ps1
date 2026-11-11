# ========================================================
# SAS-QA 前后端一键并发启动脚本 (PowerShell)
# ========================================================

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "  SAS-QA 智能 Word 问卷结构化解析系统 - 一键启动器" -ForegroundColor Green
Write-Host "========================================================" -ForegroundColor Cyan

# 端口占用检测与自增函数
function Get-AvailablePort([int]$startPort, [string]$serviceName) {
    $port = $startPort
    while ($port -lt 65535) {
        $occupied = $false
        try {
            $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $port)
            $listener.Start()
            $listener.Stop()
        } catch {
            $occupied = $true
        }

        if (-not $occupied) {
            Write-Host "  [$serviceName] 端口可用: $port" -ForegroundColor Green
            return $port
        } else {
            Write-Host "  [$serviceName] 端口 $port 已被占用，自动尝试端口 $($port + 1)..." -ForegroundColor Yellow
            $port++
        }
    }
    return $startPort
}

Write-Host "`n[*] 正在检测端口可用性..." -ForegroundColor Cyan
$backendPort = Get-AvailablePort 8000 "后端服务"
$frontendPort = Get-AvailablePort 5173 "前端服务"

Write-Host "`n[1/3] 正在启动后端服务 (FastAPI: 端口 $backendPort)..." -ForegroundColor Yellow
Start-Process cmd.exe -ArgumentList "/k", "cd /d `"$root`" && python backend/run.py --port $backendPort"

Write-Host "[2/3] 正在启动前端开发服务器 (Vite + Vue 3: 端口 $frontendPort)..." -ForegroundColor Yellow
Start-Process cmd.exe -ArgumentList "/k", "cd /d `"$root`" && set `"VITE_BACKEND_PORT=$backendPort`" && pnpm dev --port $frontendPort"

Write-Host "[3/3] 正在等待服务并打开浏览器..." -ForegroundColor Yellow
Start-Sleep -Seconds 3
Start-Process "http://localhost:$frontendPort/"

Write-Host "`n========================================================" -ForegroundColor Cyan
Write-Host "  服务已在独立窗口中并发启动成功！" -ForegroundColor Green
Write-Host "  - 前端门户入口: http://localhost:$frontendPort/" -ForegroundColor White
Write-Host "  - 智能工作台:   http://localhost:$frontendPort/workbench" -ForegroundColor White
Write-Host "  - 后端接口文档: http://localhost:$backendPort/api/v1/docs" -ForegroundColor White
Write-Host "========================================================`n" -ForegroundColor Cyan
