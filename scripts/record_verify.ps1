# 录屏 + 跑验收脚本 + 自动停止（ffmpeg gdigrab）
$ErrorActionPreference = 'Continue'
$PY  = 'C:\Users\zboya\AppData\Local\Python\pythoncore-3.15-64\python.exe'
$FF  = 'C:\Users\zboya\AppData\Local\Python\pythoncore-3.15-64\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe'
$OUT = 'C:\Users\zboya\DoubaoWork\chats\2026-12-12\autoshop-verify'
$DEMO= 'C:\Users\zboya\DoubaoWork\chats\2026-12-12\autoshop-mcp-oss\scripts\verify_all.ps1'
$DONE= "$env:TEMP\autoshop_verify\DONE.txt"
if (Test-Path $DONE) { Remove-Item $DONE -Force }
New-Item -ItemType Directory -Force -Path $OUT | Out-Null
$mp4 = Join-Path $OUT ('autoshop-1.0.1-verify_{0}.mp4' -f (Get-Date -Format 'yyyyMMdd_HHmm'))

Add-Type -AssemblyName System.Windows.Forms
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
"screen: $($b.Width)x$($b.Height)"

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $FF
$psi.Arguments = "-y -f gdigrab -framerate 12 -i desktop -vf scale=$($b.Width):-2 -c:v libx264 -preset ultrafast -crf 27 -pix_fmt yuv420p -t 300 `"$mp4`""
$psi.UseShellExecute = $false
$psi.RedirectStandardInput = $true
$psi.CreateNoWindow = $true
$proc = [System.Diagnostics.Process]::Start($psi)
Start-Sleep -Seconds 3
'recording started: ' + $mp4

# 把验收脚本放进一个可见的控制台窗口（录屏里能看到输出）
Start-Process pwsh -ArgumentList '-NoProfile','-NoExit','-File',"`"$DEMO`"" | Out-Null
$t0 = Get-Date
while (-not (Test-Path $DONE)) {
    if (((Get-Date) - $t0).TotalSeconds -gt 240) { 'timeout waiting demo'; break }
    Start-Sleep -Seconds 3
}
'ok = ' + (Test-Path $DONE)
Start-Sleep -Seconds 4
try { $proc.StandardInput.WriteLine('q'); $proc.StandardInput.Flush() } catch {}
if (-not $proc.HasExited) { $proc.WaitForExit(20000) | Out-Null }
if (-not $proc.HasExited) { $proc.Kill() }
'recording stopped'
if (Test-Path $mp4) { $len = [math]::Round((Get-Item $mp4).Length/1MB,1); "file: $mp4  ($len MB)" }
