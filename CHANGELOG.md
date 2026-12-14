# Changelog

## 1.0.1 (未发布)

- 新增 `autoshop_hcpp.pack(..., order_from=...)`：按 AutoShop 亲生 `.hcpp` 的条目名与顺序、只打包工程登记文件（AutoShop 自己就是这么打包的）；默认行为仍是 `.hcp` 首位 + 文件名排序。
- 新增 `scripts/hcpp_open.py`：无人值守地让 AutoShop 界面打开 `.hcpp` 并按窗口文本判定"工程打不开"，用于回归验收。
- 新增 `scripts/verify_all.ps1` 现场验收脚本（原生体检 / 无界面编译 / `.hcpp` 往返 SHA256 / 指令目录 / AutoShop 打开），实测数据见 `docs/FORMATS.md` 8.4。
- `docs/FORMATS.md` 增补 8.4 真实产物对照表与 8.5 打开判定说明。

## 1.0.0
首个公开版本。

- `.ST` 关态读写（prepend / replace，尾部交叉引用区保留，写前备份 + 写后逐字节校验）
- `.gvt` 全局变量表读写（含软元件地址行、数组/结构体/枚举/FB 实例描述符）
- `.LD` 梯形图读取（元素表 + 网络行号表 + 回写一致性；CLDBlock / 内嵌 ST 明确报错）
- 命令行开工程、真键击 F7 编译、逐块 `.rst` 判错、Ctrl+S 保存
- 可选第三方引擎桥接：新建工程、关态批量生成、离线读正文、编译验收

- 新增**梯形图零界面写入**：`autoshop_native.write_ladder` / `read_pou`，把网络描述成指令表（IL）交给 AutoShop 内核的「IL→LD 存盘」接口完成排版与落盘，不需要打开界面、不需要解析 `.LD` 二进制。
- 新增 MCP 工具 `autoshop_native_write_ld`、`autoshop_native_read_pou`（工具数 40→42）；新增 `scripts/ld_demo.py` 与 `scripts/run_ld_demo.ps1` 演示脚本。
- 实测：`ASMCP_P2` 副本新建 `SBR_LD1` 两块网络，内核回读 IL 一致，编译 0 错误 0 警告（步数 53→91），AutoShop 工程树显示「网络1 起步自保」「网络2 两触点串联」。
- `docs/NATIVE.md` 增补「梯形图（LD）零界面写入」章节（调用方式、支持指令、实测数据）。
