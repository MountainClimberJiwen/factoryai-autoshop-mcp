# 录屏用：跑一次「IL 写梯形图 → 无界面编译 → AutoShop 看排版」
$ErrorActionPreference = 'Continue'
$env:AUTOSHOP_NATIVE_WORKER = 'D:\ref-worker\InovanceAutoshop.Worker.exe'
$env:AUTOSHOP_ENGINE_DIR   = 'D:\Inovance Control\AutoShop'
$env:AUTOSHOP_EXE          = 'D:\Inovance Control\AutoShop\AutoShop.exe'
$PY = 'C:\Users\zboya\AppData\Local\Python\pythoncore-3.15-64\python.exe'
$REPO = 'C:\Users\zboya\DoubaoWork\chats\2026-12-12\autoshop-mcp-oss'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Clear-Host
Write-Host "预置厂房 MCP：梯形图零界面写入 演示" -ForegroundColor Cyan
Write-Host "机器: $env:COMPUTERNAME   时间: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
& $PY -X utf8 "$REPO\scripts\ld_demo.py"
Write-Host "`n=== 演示结束 === $(Get-Date -Format 'HH:mm:ss')" -ForegroundColor Green
Start-Sleep -Seconds 8
