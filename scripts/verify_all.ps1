# 一次跑完三项新能力的现场验收（录屏用，全程控制台输出）
$ErrorActionPreference = 'Continue'
$env:AUTOSHOP_NATIVE_WORKER = 'D:\ref-worker\InovanceAutoshop.Worker.exe'
$env:AUTOSHOP_ENGINE_DIR   = 'D:\Inovance Control\AutoShop'
$env:AUTOSHOP_EXE          = 'D:\Inovance Control\AutoShop\AutoShop.exe'
$PY   = 'C:\Users\zboya\AppData\Local\Python\pythoncore-3.15-64\python.exe'
$REPO = 'C:\Users\zboya\DoubaoWork\chats\2026-12-12\autoshop-mcp-oss'
$WORK = "$env:TEMP\autoshop_verify"
$SHOT = "$WORK\shots"
New-Item -ItemType Directory -Force -Path $SHOT | Out-Null
[Console]::OutputEncoding = [Text.Encoding]::UTF8

function Line($t) { "`n=== $t ===" }
Clear-Host
Write-Host "FactoryAI AutoShop MCP 1.0.1 现场验收" -ForegroundColor Cyan
Write-Host "机器: $env:COMPUTERNAME   时间: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"

Write-Host (Line '0) 打一个 .hcpp（工程目录 -> 单文件容器）')
& $PY -X utf8 -c @"
import sys; sys.path.insert(0, r'$REPO')
import autoshop_hcpp as H
r = H.pack(r'C:\Users\zboya\Documents\sa37\ASMCP_P2', r'$WORK\ASMCP_P2.hcpp')
print('pack  : ok=%s entries=%d bytes=%d ver=%s crc=%s' % (r['ok'], r['entry_count'], r['bytes'], r['version'], r['crc32']))
"@
$hcpp = "$WORK\ASMCP_P2.hcpp"

Write-Host (Line '1) 原生无界面编译后端：体检')
& $PY -X utf8 -c @"
import sys; sys.path.insert(0, r'$REPO')
import autoshop_native as N
d = N.doctor()
print('ok=', d.get('ok'), '| arch=', d.get('processArchitecture'), '| zeroGui=', d.get('zeroGuiHeadlessReady'))
print('AutoShop 版本=', d.get('autoShopVersion'))
for k, v in (d.get('loadedDlls') or {}).items(): print('  ', k, '->', 'loaded' if v else 'MISSING')
"@

Write-Host (Line '2) 原生无界面编译：把这个 .hcpp 编译一次（不弹界面）')
& $PY -X utf8 -c @"
import sys; sys.path.insert(0, r'$REPO')
import autoshop_native as N
r = N.compile_project(r'$hcpp')
print('ok=', r.get('ok'), '| errors=', r.get('errorCount'), '| warnings=', r.get('warningCount'), '| 耗时(ms)=', r.get('elapsedMs'))
print('统计:', r.get('summary'))
"@

Write-Host (Line '3) .hcpp 往返：解包 -> 再打包 -> 再解包，逐文件 SHA256 比对')
& $PY -X utf8 -c @"
import sys, os, hashlib; sys.path.insert(0, r'$REPO')
import autoshop_hcpp as H
arc = r'$hcpp'; out1 = r'$WORK\r1'; out2 = r'$WORK\r2'
u1 = H.unpack(arc, out1)
print('unpack1: ok=%s entries=%d crc_verified=%s -> %s' % (u1['ok'], u1['entry_count'], u1['crc_verified'], out1))
h2 = H.pack(out1, r'$WORK\roundtrip2.hcpp')
u2 = H.unpack(r'$WORK\roundtrip2.hcpp', out2)
bad = [e['path'] for e in u2['entries']
       if hashlib.sha256(open(os.path.join(out1, e['path']),'rb').read()).hexdigest()
       != hashlib.sha256(open(os.path.join(out2, e['path']),'rb').read()).hexdigest()]
print('roundtrip2: entries=%d bytes=%d crc=%s' % (h2['entry_count'], h2['bytes'], h2['crc32']))
print('SHA256 不一致文件数:', len(bad), bad[:5])
"@

Write-Host (Line '4) 本机指令目录：指令 / 类型 / 系统变量 / GL20 模块')
& $PY -X utf8 -c @"
import sys; sys.path.insert(0, r'$REPO')
import autoshop_catalog as K
i = K.instructions('H5U', '', 6); print('H5U 指令总数:', i['total'], ' MC_* 数量:', i['motion_matched'])
print('前 6 条:', [x['mnemonic'] for x in i['instructions']])
t = K.types(); print('标准类型:', [x['type'] for x in t['std_types']], '| 系统数据类型:', t['sys_type_count'])
s = K.sysvars(); print('系统变量组:', s['group_count'], [g['group'] for g in s['groups']][:5])
m = K.modules(); print('GL20 模块:', m['count'], '个，例如:', [x['name'] for x in m['modules']][:3])
"@

Write-Host (Line '5) 让 AutoShop 界面真的打开这个单文件 .hcpp')
Write-Host "目标: $hcpp ($([math]::Round((Get-Item $hcpp).Length/1KB,1)) KB)"
& $PY -X utf8 "$REPO\scripts\hcpp_open.py" $hcpp --shot "$SHOT\autoshop_open_hcpp.png"

Write-Host (Line '6) 收尾：关闭 AutoShop')
Stop-Process -Name AutoShop -Force -ErrorAction SilentlyContinue
Write-Host 'AutoShop 已关闭（本次只读打开，未保存任何修改）'

Write-Host "`n=== 全部完成 === $(Get-Date -Format 'HH:mm:ss')" -ForegroundColor Green
Set-Content -LiteralPath "$WORK\DONE.txt" -Value (Get-Date -Format 'HH:mm:ss') -Encoding utf8
Start-Sleep -Seconds 6
