# 可选引擎（third-party engine）

本项目的**核心能力不依赖任何外部二进制**：`.ST` / `.gvt` / `.LD` 读写、开工程、F7 编译、保存
全部由本仓库的 Python 实现完成。

如果你还需要「从零新建工程」「离线生成整块梯形图 / 结构体 / 枚举 / 多张变量表」这类重活，
可以挂一个第三方 MIT 引擎：Ryder109/AutoshopCtrl_MCP。本项目只通过 stdio 进程调用它，
不复制、不改写、不二次分发它的二进制。

## 为什么默认不带

1. 它有自己的二进制与 45 文件工程模板，体积大、按 MIT 需要单独保留许可证；
2. 有人只需要文件级读写，不该被强制装一堆东西；
3. 分开装，出问题能一眼分清是谁的判据。

## 安装

```powershell
# 方式 A：用仓库里的脚本抓取到 ./engine
powershell -ExecutionPolicy Bypass -File scripts\fetch_engine.ps1

# 方式 B：自己解压到任意目录，再指过去
$env:AUTOSHOP_ENGINE_DIR = "D:\tools\AutoshopCtrl_MCP-main"
```

查找顺序：`AUTOSHOP_ENGINE_DIR` → `<repo>/engine` → `<repo>/vendor/AutoshopCtrl_MCP-main`。

## 验证

```python
autoshop_pack_status()      # engine_installed 应为 true
autoshop_knowledge("iron_rules")
```

没装时，调用 `autoshop_new_project` / `autoshop_gen_project` / `autoshop_read_body` 等会返回
`ok=false` 和一句明确的安装提示，**不会静默失败**，也不影响其它工具。

## 许可证

上游为 MIT。分发时请保留其 `LICENSE` 与版权声明；本项目不在本仓库内打包其二进制。
