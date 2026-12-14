# AutoShop MCP

> **FactoryAI** · 下一代电气自动化设备开发平台 ｜ <https://factoryai.ltd/> ｜ ljwscu@gmail.com
>

让 AI 直改汇川 AutoShop（Inovance AutoShop）工程文件的一个 MCP 服务器，而不是替你在界面上点鼠标。

打个电气上的比方：平时在 AutoShop 里点来点去，等于在触摸屏上按按钮；这套工具是**绕过按钮，直接改柜子里那份"接线图文件"**，改完再让 AutoShop 自己按 **F7 编译**——编译 0 错才算数，不是"看起来进去了"，是编译器认了。

- 传输：stdio
- 平台：Windows（AutoShop 本身只有 Windows 版）
- 实测环境：AutoShop V4.12.x + Easy521（其他 Easy 系列未逐一实测）
- 许可证：MIT

---

## 能力总览

| 你在界面里怎么干 | 它替你干什么 | 怎么算成功 |
|---|---|---|
| 打开变量表，一行行加变量、改注释、改掉电保持 | 直接改工程目录里的全局变量表（`*.gvt`），不用先导出 CSV 再导入 | F7 编译 0 错，且关掉重开工程变量还在 |
| 在子程序里写 ST 语句，或者整段替换 | 整段替换，或从头插入一段 | 全块 `Success!`，Ctrl+S 后文件哈希不变 |
| 看梯形图里串了哪些触点、哪些 `CALL` | 把 `.LD` 拆成 {网络, 行, 列, 指令, 操作数} 清单 | 读出来原样写回，文件一字节不差 |
| 打开工程、F7、看哪块报错 | 命令行直开工程（不用点"打开"对话框）；F7 后读回每块 `.rst` | 返回块名 + 结果，失败块列得出来 |
| 从零建工程、画整块梯形图 | （可选引擎）用模板落盘空工程；离线生成整块 `.LD`、ST 正文、变量表 | 生成后 F7 编译 0 错 |

**它不做的四件事**

1. **不认屏幕坐标**。所有动作要么是命令行参数、要么是改文件、要么是给窗口发键盘消息。换分辨率、换电脑、窗口被挡，都不会点错地方。
2. **不往 PLC 下载**。只做离线工程文件与编译，不碰在线值、强制、下载按钮。
3. **不硬造没解透的元件**。触点／线圈／并支／应用指令／网络注释／`CALL` 能整块生成；未解完的多引脚功能块、内嵌 ST 块不猜。
4. **不承诺全机型**。主测 Easy521；H3U/H2U 等不在支持范围。

**怎么保证没把工程改坏**

- 写前备份到 `_bak\`
- 写完立刻回读，跟改前逐字节对比；没动过的字节必须一字节不差
- "整张表"类改动回报行数、字节数、变量名，错一项即 `ok=false`
- 所有"成功"以 AutoShop 自己的 F7 结果为准

---

## 安装

```powershell
git clone <repo>
cd <repo>
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

依赖：`mcp>=1.2,<2`、`pywin32`、`pywinauto`、`Pillow`（见 `requirements.txt`）。

**环境变量**

| 变量 | 说明 |
|---|---|
| `AUTOSHOP_EXE` | AutoShop.exe 的绝对路径。不设时会去常见安装目录里找 |
| `AUTOSHOP_DEVICE` | 可选，工程树节点上的机型后缀，默认 `Easy521` |
| `AUTOSHOP_ENGINE_DIR` | 可选，指向可选引擎包（见 `docs/ENGINE.md`）。不装也能用文件级工具 |

自检：

```powershell
python server.py --selftest
```

---

## 客户端配置

```json
{
  "mcpServers": {
    "autoshop": {
      "command": "<python 绝对路径>",
      "args": ["<repo>/server.py"],
      "env": { "AUTOSHOP_EXE": "<AutoShop.exe 绝对路径>" }
    }
  }
}
```

仓库根目录的 `mcp.json` 是一份可复制的样例（把两个尖括号替换掉即可）。

---

## 工具清单（以 `server.py` 为准）

### 文件级（关态读写，最稳，推荐先用这些）

| 工具 | 作用 |
|---|---|
| `autoshop_st_list(project)` | 列工程目录下的 `.ST` |
| `autoshop_st_read(project, block)` | 解 `.ST`（加密层 → 明文正文 + 尾部交叉引用区） |
| `autoshop_st_write(project, block, text, mode)` | 写 `.ST`（`prepend` / `replace`），写前备份、写后校验 |
| `autoshop_gvt_list(project)` | 列全局变量表 |
| `autoshop_gvt_read(project, table)` | 解 `.gvt`（含软元件地址行、数组/结构体描述符） |
| `autoshop_gvt_write(project, table, vars, mode)` | 写 `.gvt`（`merge` / `overwrite`） |
| `autoshop_ld_list(project)` | 列 `.LD` |
| `autoshop_ld_read(project, block)` | 拆梯形图元素表 + 网络行号表 + 回写一致性 |

### 原生无界面编译（可选，需自建后端，见 `docs/NATIVE.md`）

| 工具 | 作用 |
|---|---|
| `autoshop_native_doctor()` | 体检：32 位宿主、AutoShop 版本、10 个厂商 DLL、LLVM 工具链 |
| `autoshop_native_compile(project)` | 零窗口编译 `.hcp/.hcpp/目录`，返回 errorCount + 逐条诊断 |
| `autoshop_native_write_ld(project, block, networks)` | 用指令表（IL）写/重画一块梯形图，排版交给 AutoShop 内核，零界面 |
| `autoshop_native_read_pou(project, block)` | 反编 `.LD` 成指令表、读 `.ST` 源码（零界面） |
| `autoshop_native_inspect(project)` | 只读盘点：机型/架构/容量/POU 清单 |

本机实测：`errorCount=0`、`53 步 / 200000 容量`、约 10 秒，全程无窗口无按键。没装后端时这几个工具返回明确提示，不影响 F7 路径。

### 单文件容器 `.hcpp`（纯文件格式，不需要 AutoShop 在跑）

| 工具 | 作用 |
|---|---|
| `autoshop_hcpp_info(hcpp)` | 只读容器头：magic/版本/条目数/压缩尺寸/尾 CRC 是否匹配 |
| `autoshop_hcpp_unpack(hcpp, out_dir)` | 解包（`PPCH v0x0200` 与 `v0x0300`），校验 CRC32，返回主 `.hcp` |
| `autoshop_hcpp_pack(project_dir, out_hcpp, version, order_from)` | 打包；`order_from` 传 AutoShop 亲生的 `.hcpp` 时按它的条目与顺序、只放登记文件（AutoShop 的原始做法） |

格式细节见 [`docs/FORMATS.md`](docs/FORMATS.md#hcpp)。实测：本机 `ASMCP_P2` 打包后解回逐文件 SHA256 全等、尾 CRC 校验通过；生成的 `.hcpp` 在 AutoShop V4.12.0.2 里用「文件→打开」能正常打开工程树（54 条真实顺序与 76 条目录顺序两版都过，对照表见 `docs/FORMATS.md` 8.4）。

### 本机资源目录（零幻觉，读用户自己装的 AutoShop）

| 工具 | 作用 | 数据来源 |
|---|---|---|
| `autoshop_models()` | 50 个机型清单 | `device\*.dll` |
| `autoshop_instructions(model, query, limit)` | 该 CPU 真实指令：助记符/中文说明/操作数，另含全部 `MC_*` 运动指令名 | 机型 DLL 内嵌 `<INSTRUCTION_DESC>` |
| `autoshop_types()` | 标准 IEC 类型 + 124 个系统数据类型成员 | `xml\SysDataTypeDef.xml` |
| `autoshop_sysvars()` | 系统变量结构（`_SYS_INFO/_SYS_COM/_SYS_ETHERNET`…） | `xml\SysVarDef.xml` |
| `autoshop_modules()` | 79 个 GL20 扩展模块（功率/通道/EDS） | `sys\localModule.xml` |

实测 `autoshop_instructions("H5U")` 返回 802 条指令、101 个 `MC_*` 名字——**指令怎么写，问本机，不问模型**。

### 程序级（开窗/编译/保存，零坐标）

| 工具 | 作用 |
|---|---|
| `autoshop_open_project(hcp)` | `AutoShop.exe "<hcp>"` 命令行直开 |
| `autoshop_compile()` | 真键击 F7，然后逐块读 `.rst` 判错 |
| `autoshop_save()` | Ctrl+S（无脏标记时不会改文件） |
| `autoshop_status()` / `autoshop_focus()` / `autoshop_maximize()` / `autoshop_screenshot()` | 进程、窗口、截图 |

### 可选引擎（没装就返回明确提示，不影响上面两节）

| 工具 | 作用 |
|---|---|
| `autoshop_new_project(name, parent_dir, model)` | 用模板落盘一个空工程（离线，不启动软件） |
| `autoshop_gen_project(project_dir, spec, dry)` | 关态批量写：整块梯形图、ST 正文、结构体、枚举、多张变量表 |
| `autoshop_read_body(project_dir, block)` | 离线读任意块正文 |
| `autoshop_close_project(project_dir, project_hcp)` | 先存再关 |
| `autoshop_compile_project(project_dir)` | 开工程 + F7 + 编译消息 + `.rst` 一并返回 |
| `autoshop_knowledge(topic)` | 内建手册：铁律／格式／流程／命名／雷点 |
| `autoshop_pack_status()` | 体检：工具数、引擎是否在位、软件是否在跑 |
| `autoshop_vendor_call(tool, args)` | 底层兜底 |

安装方式见 [`docs/ENGINE.md`](docs/ENGINE.md)。该引擎为第三方 MIT 项目，单独分发，本仓库不打包它的二进制。

---

## 典型调用序列

```
# 1) 改变量表（关态）
autoshop_gvt_read(project, "HMI")            -> 先看清现有行
autoshop_gvt_write(project, "HMI", vars, "merge")

# 2) 改 ST
autoshop_st_write(project, "SBR_Main", code, "replace")

# 3) 验收
autoshop_open_project(hcp)
autoshop_compile()                            -> 每块 Success! 才算过
autoshop_save()
```

顺序铁律：**先关软件 → 再改盘 → 再开软件编译 → 再存**。软件开着改文件会读到半写状态或写不进去。

---

## 必须知道的坑（都实测过）

1. **指令文本要走剪贴板**：直接 `send_keys` 会把空格吞成 `LDM8000`。
2. **F7 必须是真实键击**：SendMessage 模拟不算，编译器不认。
3. **`.hcp` 只登记文件清单**，不含变量内容；改 `.gvt` 内容不会被校验，但新增 `.gvt` 要补 `<file>` 节点。
4. **`.gvt` 第 1 行必须是基本类型**（BOOL/INT/DINT/REAL/IP/BYTE），否则整表读成空。
5. **多操作数指令不要硬贴**：`OUT T0 K50` 会报「OUT:操作数目错误」，定时器要用功能块（TACR/TOFR/TONR/TPR）。
6. **ST 在 FB/SBR 里引用全局变量要加 `::`**，否则编译报「全局变量使用需加::符号」。
7. **SBR 节点名以 `SBR_` 开头，INT 节点名以 `INT_` 开头**（可选引擎会直接拦）。

---

## 格式参考

`.hcp` / `.ST` / `.gvt` / `.LD` 的字节结构、加密变换（`SclSoftware` 密钥相位）、类型码表写在
[`docs/FORMATS.md`](docs/FORMATS.md)，是这些实现的反向工程记录，可独立参考。

---

## 许可与致谢

本项目 MIT。可选引擎来自 [Ryder109/AutoshopCtrl_MCP](https://github.com/Ryder109/AutoshopCtrl_MCP)（MIT），
仅通过进程调用，不复制其代码；其许可证与版权声明见上游仓库。

原生编译后端的思路与协议参考 [jkdodin2003/inovance-autoshop-mcp](https://github.com/jkdodin2003/inovance-autoshop-mcp)（MIT），
本仓库不打包其二进制；`.hcpp` 容器格式与机型指令库解析为独立实现。

AutoShop、Inovance、Easy521 等名称归汇川技术所有；本项目与汇川无隶属关系，仅做离线文件与自动化研究。


