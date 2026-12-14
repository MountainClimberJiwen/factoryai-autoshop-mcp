# 工程文件格式速查（反向工程记录）

> 全部来自真机文件比对：解出来 → 原样写回 → 逐字节一致，才记为"已解"。
> 未解的项直接标注，不做推测性描述。

## 1. 加密层（`.hcp` 与 `.ST` 共用）

`.hcp` 不是压缩包，是一份逐字节变换保护的 UTF-16LE XML。密钥 `b"SclSoftware"`（11 字节），
解密按字节流做变换，相位以**该段自身**的第一个字节为 0 起算；奇数/偶数下标处理不同：

```
KEY = b"SclSoftware"
out[i] = (b - KEY[(i+1) % 11]) & 0xFF      # b 已按偶数下标规则先异或
```

解密结果：`<ProjEncoding>UTF-16LE</ProjEncoding>` 的 XML，只登记文件清单（`<file id>`、
`<FileType>`、`<ProgType>`、`<Caption>`、`<FileName>`、`<LastModifyTime>`），**不含变量内容**，
也没有哈希校验。

## 2. `.ST` 子程序

```
[0:217]      公共头（与 .gvt 同款，版本 6.0）
[217:221]    u32 LE = 正文字节长度
[221:...]    加密正文（SclSoftware 变换）
[...]        尾部：交叉引用区（明文，结构未公开）
```

- 写回必须保留 `raw[:221]` 原样，并把长度字段重写：`pack_into("<I", head, 217, len(body))`。
- 尾部区原样保留即可通过编译；改动正文不会影响尾部。
- 判据：写前 `_bak\<block>.ST.orig` 备份；写后回读正文与输入逐字节一致。

## 3. `.gvt` 全局变量表

```
[0:217]      公共头
[217:221]    u32 LE = 记录条数
records...
```

单条记录：

```
类型码 ×2（u16 各一，常见 2 字节重复）
esc(变量名)
esc(初始值)
保持块 4 B
u32 tick
esc(注释)
尾块
[可选描述符（数组/结构体/枚举/FB 实例）]
```

尾块两种形态：

- 无软元件地址：`FF FE FF` + 9×`00`（12 B）
- 有软元件地址：`FF FE FF` + `esc(UTF-16 地址)` + 8×`00` + `01 00 00 00 01 00 00 00`（24 B）

描述符：`00` + u32 `0x80` + u32 elemType + u32 数组长度 + [esc(DUT 名)] + 12 B 尾。

类型码（实测）：

| 类型 | 码 |
|---|---|
| BOOL | 0x0001 |
| INT | 0x0004 |
| DINT | 0x0010 |
| REAL | 0x0020 |
| BYTE | 0x2000 |
| IP | 0x1000 |
| STRING | 0x0800 |
| ARRAY | 0x0080 |
| DUT | 0x0040 |
| ENUM | 0x4000 |
| FB 实例 | 0x0100 |

写入硬约束：第 1 行必须是基本类型，tick 用递增序列（`0x02102000 + 0x10*i`），否则软件把整表读成空。

## 4. `.LD` 梯形图

明文，无加密。

```
[0:217]      公共头（版本 6.0）
u16          元素条数
elements...
u32          连接器条数
connectors...
tail：u16 0 | u32 0xFF | nextConn | netCnt | netRows[] | rungCnt | rungRows[] | elemCnt | (id, 0xFFFFFFFF)[]
```

元素记录字段顺序（实测）：

```
key(=row*100+col), elemType, u16 0, col, row, u16 net, elemId(=key), 0, f28, 0,
connStart, connEnd, u16 span, esc(text), elemType, rowHeight, -1, 0, 9999(0x0F 0x27 0x00 0x00 尾标记)
```

elemType：

| 值 | 含义 |
|---|---|
| 0 | 常开触点 |
| 1 | 常闭触点 |
| 2 / 3 | 上升沿 / 下降沿 |
| 5 | 应用指令 |
| 6 | OUT 线圈 |
| 9 | INV |
| 10 | 触点比较 |
| 11 | 网络注释 |
| 12 / 13 | MEP / MEF |
| 14 | CLDBlock（多引脚块，附加段未解） |
| 17 | EXECUTE（内嵌 ST 代码块，附加段未解） |
| 18 / 19 | 立即 IO |
| 22 | IOUT |

读工具对 14 / 17 的处理是**明确报错**（返回漂移元素编号与类型），不返回猜测数据。

## 5. 编译判据

编译产物：`<工程>\STTemp\*.rst`，首行 `Success!` 即该块通过；失败形如
`行,行,错误：'X'不存在…`。窗口标题形如 `AutoShop V4.12.x  <工程路径> - [MAIN]`。

F7 必须真实键击（`keybd_event`），消息模拟编译器不认。

## 8. `.hcpp` 单文件容器（PPCH）

```
[0x00:0x04]  'PPCH'
[0x04:0x06]  u16 LE 版本号：0x0200 或 0x0300
[0x06:0x0A]  u32 LE 解压后总字节数
[0x0A:0x0E]  u32 LE 压缩体字节数
[0x1D]       0x01（仅 0x0200 会写）
[0x1E]       0x01（仅 0x0200 会写）
[0x20:0x24]  u32 LE 条目数
[0x24:...]   zlib(deflate) 压缩体
[尾部 4 字节] u32 LE CRC32（IEEE，初值 0xFFFFFFFF，多项式 0xEDB88320）—— 仅 0x0300
```

压缩体是条目流，逐条：

```
u32 recLen | u32 nameLen | name(GBK@0x0200 / UTF-8@0x0300) | u32 dataLen | data
```

- 顺序：主 `.hcp` 排第一条，其余按文件名排序；`0x0300` 末尾多写 4 字节 0 填充。
- 解析时按 `recLen` 前进（`recLen` 含填充，不等于 `12+nameLen+dataLen`），否则会错位。
- 名字里的 `/` 统一转 `\`，解包必须做路径越界检查。
- `0x0200` 的 CRC 字段历史上不写入，只按 `0x0300` 校验。

### 8.4 与 AutoShop 真实产物的对照（V4.12.0.2 实测）

以 `Documents\sa37\ASMCP_P2\ASMCP_P2.hcpp`（AutoShop 自己打包，35,055 B）为基准：

| 项 | AutoShop 打的 | 按目录全量排序打的 |
|---|---|---|
| 条目数 | 54 | 76 |
| 首条 | `ASMCP_P2.hcp` | `ASMCP_P2.hcp` |
| 第二~N 条 | `MAIN.ST`、`SBR_001.ST`…（工程登记顺序） | `_SYS_CAN.svt`、`_SYS_COM.svt`…（文件名排序） |
| 多余文件 | 无 | `.svt/.prg/.datBAK/.idx/.csv` 等 22 个非登记文件 |
| 解压后 | 58,964 B | 93,635 B |
| 尾 4 字节 | 非 0（`58 C6 7E 12`），旧样本 `SA29BF.hcpp` 为 0 | 0 |

结论与做法：
- 头部布局、条目记录布局（`u32 recLen / u32 nameLen / name / u32 dataLen / data`）两者完全一致；把真实 `.hcpp` 解出的内容按原条目名与原顺序重新打包，**解压流逐字节等于**真实产物（仅尾 4 字节不同）。这说明容器结构本身没问题，尾 4 字节不是必须校验项。
- 打出来的两个版本（54 条真实顺序 / 76 条目录排序）都通过了 AutoShop 界面"文件→打开"实测，窗口标题变成 `AutoShop V4.12.0.2 <路径> - [MAIN]`，工程树完整。
- 想 1:1 还原 AutoShop 的产物，用 `pack(project_dir, out_hcpp, order_from=<AutoShop 亲生的 .hcpp>)`：只放登记文件、保持登记顺序。

### 8.5 安全打开 .hcpp（自动化验收）

`scripts/hcpp_open.py`：杀残留 AutoShop → 启动 → 等"打开"对话框 → 组合框填入绝对路径 → Enter → 每 0.3 s 扫窗口，命中"打不开/文件名无效/打开失败"即判失败，抓到主窗口标题含工程名即判成功。没有坐标点击，弹窗一律按文本判定。
