# 评测报告 · factoryai-autoshop 1.0.0

测试日期：2026-12-13
环境：Windows 11，AutoShop V4.12.0.2（`D:\Inovance Control\AutoShop\AutoShop.exe`），Python 3.13.16，示例工程 `ASMCP_P2`（Easy521，45 文件）

## 1. 环境自检

命令：`autoshop doctor`

结果：`ok:true`，检出 `autoshop_exe`、`autoshop_installed:true`；无引擎时 `engine.engine_installed:false` 并给出安装指引，文件类命令不受影响。

## 2. 读工程结构

| 命令 | 结果 |
| --- | --- |
| `autoshop st-list --project ASMCP_P2` | 4 个 ST 块：INT_001.ST、MAIN.ST、SBR_001.ST、SBR_Calc.ST |
| `autoshop gvt-list --project ASMCP_P2` | 2 张变量表：GVL_Run.gvt（2 个变量，308 字节）、变量表.gvt（221 字节） |
| `autoshop ld-list --project ASMCP_P2` | 1 个梯形图块 SBR_Run.LD，17 个元素，parsable:true |

## 3. 写读回环（关键验证）

在工程副本上执行：

1. `autoshop st-write --project <副本> --block MAIN --text-file body.st --mode replace`
2. `autoshop st-read --project <副本> --block MAIN`

结果：写入返回 `roundtrip_ok:true`、`tail_preserved:true`，原文件备份至 `_bak\MAIN.ST.orig`；回读得到与写入完全一致的正文，SHA256 前后一致（`d9726706…96b6`）。写后文件 280 字节，明文 51 字符，说明二进制头尾完整保留。

## 4. 已知边界

- 无 AutoShop 时 `doctor` 返回 `ok:false` 并提示安装或设置 `AUTOSHOP_EXE`。
- 无 Python 时 Node 外壳报 `未找到 Python`，退出码 2。
- `new` / `gen` / `read-body` / `knowledge` 需可选引擎，缺失时明确报错，不静默失败。
- 仅 Windows；Linux/macOS 不支持。

## 5. 结论

文件级读写、结构枚举与写读回环均通过；GUI 依赖项（F7 编译）已在历史版本中单独验证（`COMPILE-RESULT: SUCCESS`，逐块 rst Success）。
