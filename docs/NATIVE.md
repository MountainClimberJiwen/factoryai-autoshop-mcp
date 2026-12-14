# 原生无界面编译后端（可选）

默认编译路径是「开 AutoShop → 真键击 F7」，必须有人、必须有窗口。装上这个后端后，
编译变成一次进程调用：**零窗口、零弹窗、10 秒出结果**，可以放进 CI，也可以在无桌面环境里跑。

本机实测（AutoShop V4.12.0.2，Windows 10 x64）：

```
doctor  : ok=true  processArchitecture=x86  zeroGuiHeadlessReady=true  autoShopVersion=4.12.0.2
compile : ok=true  errorCount=0  warningCount=0  11000ms  "0错误, 53步/200000总容量"
10 个厂商 DLL 全部装载：InterfaceMgr / global / Parser / CrossInfoEntity / ElementEntity /
                      H530SysResMgr / H530Communicate / STCompiler / Converter / H530Converter
LLVM 工具链：StLang.exe ✓  ld.lld.exe ✓  SysDataTypeDef.xml ✓  SysVarDef.xml ✓
```

## 它是什么

一个 32 位 .NET 8 宿主进程，进程内加载 AutoShop 自己的编译器 DLL（`STCompiler.dll`、
`H530Converter.dll`、`CH530Compiler`/`CH123UCompiler` 工厂），再通过 `GetModuleFileNameW` 的 IAT
重定向把「当前 exe」伪装成 `AutoShop.exe`，让厂商代码在无人值守下正确找到 `Bin\STLang\` 与 `xml\`。
编译完成信号是窗口消息 `0x0464`，宿主自己抽消息泵等它。

## 前置条件

- Windows 10/11（x86 宿主，必须 32 位运行时）
- 本机已装 AutoShop V4.10+（实测 4.12.0.2）
- .NET 8 SDK（仅构建时需要）+ **x86** .NET 8 运行时（跑的时候需要）

## 构建（一次性，约 3 分钟）

```powershell
git clone git@github.com:jkdodin2003/inovance-autoshop-mcp.git
cd inovance-autoshop-mcp

# 1) 32 位运行时（如果没装过）
curl.exe -L -o "$env:TEMP\dn8x86.exe" https://builds.dotnet.microsoft.com/dotnet/Runtime/8.0.11/dotnet-runtime-8.0.11-win-x86.exe
Start-Process "$env:TEMP\dn8x86.exe" -ArgumentList '/quiet','/norestart' -Wait

# 2) 只构建宿主（解决方案里的 tests 项目要拉 xUnit，国内网络常失败，跳过它没关系）
dotnet build src\InovanceAutoshop.Worker\InovanceAutoshop.Worker.csproj -c Release --nologo
dotnet publish src\InovanceAutoshop.Worker\InovanceAutoshop.Worker.csproj -c Release -r win-x86 `
  --self-contained false -o D:\ref-worker --nologo
```

产物：`D:\ref-worker\InovanceAutoshop.Worker.exe`（约 110 KB，只是宿主，不含厂商二进制）。

## 接线

```powershell
$env:AUTOSHOP_NATIVE_WORKER = 'D:\ref-worker\InovanceAutoshop.Worker.exe'
$env:AUTOSHOP_ENGINE_DIR   = 'D:\Inovance Control\AutoShop'
```

MCP 侧新增三个工具：

| 工具 | 作用 |
|---|---|
| `autoshop_native_doctor()` | 体检：位数、版本、DLL 装载、LLVM 工具链 |
| `autoshop_native_compile(project)` | 编译 `.hcp` / `.hcpp` / 目录，返回 errorCount + 诊断 |
| `autoshop_native_inspect(project)` | 只读盘点：机型/架构/容量/POU 清单 |

## 分发与许可证

- 后端代码 MIT，来自 [jkdodin2003/inovance-autoshop-mcp](https://github.com/jkdodin2003/inovance-autoshop-mcp)；
  本仓库**不打包它的二进制**，也不打包任何厂商 DLL，用户在自己机器上构建。
- 厂商 DLL 归汇川技术所有，运行时只加载用户本机已安装的那一份。
- 装不上时不必强求：`autoshop_compile`（F7 键击）仍然可用。
