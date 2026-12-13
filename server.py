"""AutoShop MCP Server（stdio）· 汇川 AutoShop 工程文件直改。

能力边界 = autoshop_core.py 里实测通过的原语；未闭环的（TONR 参数位、参数化 FB 调用）不提供工具。
启动：python server.py
自检：python server.py --selftest
"""

import re
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import autoshop_core as C

try:
    from mcp.server.fastmcp import FastMCP
except Exception as e:  # pragma: no cover
    FastMCP = None
    _IMPORT_ERR = e
else:
    _IMPORT_ERR = None

mcp = FastMCP('autoshop') if FastMCP else None


def _pid():
    return C.connect()[1]


def _wrap(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}


if mcp:

    @mcp.tool()
    def autoshop_status() -> str:
        """检查 AutoShop 进程/窗口状态（不修改任何东西）。"""
        return json.dumps(_wrap(C.status), ensure_ascii=False)

    @mcp.tool()
    def autoshop_focus() -> str:
        """把 AutoShop 抢到前台。被 WorkBuddy/豆包窗口遮挡导致按键丢时要先调它。"""
        return json.dumps(_wrap(lambda: {'ok': C.foreground(_pid())}), ensure_ascii=False)

    @mcp.tool()
    def autoshop_maximize() -> str:
        """最大化主窗口（必须用 ShowWindow(3)，w.maximize() 会报 InvalidWindowHandle）。"""
        return json.dumps(_wrap(lambda: (C.maximize(_pid()), {'ok': True})[1]), ensure_ascii=False)

    @mcp.tool()
    def autoshop_screenshot(path: str = '') -> str:
        """截全屏存 PNG，返回路径。取网格坐标、验收渲染效果时用。"""
        return json.dumps(_wrap(lambda: {'ok': True, 'path': C.screenshot(path or None)}), ensure_ascii=False)

    @mcp.tool()
    def autoshop_call_sub(name: str = '') -> str:
        """在空格生成子程序调用（Ctrl+9）。name 留空则用下拉里当前项。"""
        pid = _pid()
        if name:
            return json.dumps(dict(zip(('ok', 'detail'), C.call_sub(pid, name))), ensure_ascii=False)
        C.press('^9'); C.time.sleep(1.4)
        d = C.find_dialog(pid, title='调用子程序')
        if d is None:
            return json.dumps({'ok': False, 'detail': 'no 调用子程序 dialog'}, ensure_ascii=False)
        C.click_dialog_button(d, '确定'); C.time.sleep(1.2)
        return json.dumps({'ok': True, 'detail': 'ok'}, ensure_ascii=False)

    @mcp.tool()
    def autoshop_compile() -> str:
        """F7 编译，返回错误框文本（无错误则 detail 为 ok）。"""
        err = _wrap(C.compile_check, _pid())
        return json.dumps({'ok': err is None, 'detail': err if err else 'ok'}, ensure_ascii=False)

    @mcp.tool()
    def autoshop_save() -> str:
        """Ctrl+S 保存到磁盘。"""
        return json.dumps(_wrap(lambda: {'ok': C.save(_pid())}), ensure_ascii=False)

    @mcp.tool()
    def autoshop_export_il() -> str:
        """文件→导出程序文件指令列表（产物落在「浏览文件夹」当前节点，默认 桌面\\<工程>_export）。"""
        pid = _pid()
        ok, detail = C.export_il(pid)
        return json.dumps({'ok': ok, 'detail': detail}, ensure_ascii=False)

    @mcp.tool()
    def autoshop_read_il(path: str) -> str:
        """解析导出的 IL txt（按 //网络注释 切网络），返回 JSON。"""
        def _read():
            raw = open(path, 'rb').read()
            try:
                txt = raw.decode('utf-8')
            except UnicodeDecodeError:
                txt = raw.decode('utf-16')
            nets, cur = [], None
            for line in txt.splitlines():
                m = re.match(r'\s*//\s*网络注释\s*(.*)', line)
                if m:
                    if cur is not None:
                        nets.append(cur)
                    cur = {'comment': m.group(1).strip(), 'lines': []}
                elif cur is None:
                    cur = {'comment': '', 'lines': []}
                    cur['lines'].append(line.rstrip())
                else:
                    cur['lines'].append(line.rstrip())
            if cur is not None:
                nets.append(cur)
            return {'ok': True, 'networks': nets, 'count': len(nets), 'bytes': len(raw)}
        return json.dumps(_wrap(_read), ensure_ascii=False)

    # ---------- 程序级：开工程 / ST 读写（零坐标，走命令行与文件层） ----------

    @mcp.tool()
    def autoshop_open_project(hcp: str, kill_existing: bool = True) -> str:
        """用命令行参数直接打开工程：AutoShop.exe "<xxx.hcp>"。
        不新建工程、不走 Ctrl+O/打开对话框，因此不依赖任何屏幕坐标。
        kill_existing=True 会先关掉已开的 AutoShop（未保存改动会按软件默认提示）。"""
        import autoshop_prog as P
        return json.dumps(_wrap(P.open_project, hcp, kill_existing), ensure_ascii=False)

    @mcp.tool()
    def autoshop_st_list(project: str) -> str:
        """列出工程目录里的 ST 块文件名。"""
        import autoshop_prog as P
        return json.dumps({'ok': True, 'blocks': P.st_list(project)}, ensure_ascii=False)

    @mcp.tool()
    def autoshop_st_read(project: str, block: str) -> str:
        """读 ST 块明文：解密 <project>\\<block>.ST，返回正文（UTF-8）+ 文件 SHA256。
        project 传工程目录绝对路径；block 可写 SBR_ST02 或 SBR_ST02.ST。
        ⚠ 读之前 AutoShop 必须处于关闭状态，否则可能读到半写状态。"""
        import autoshop_prog as P
        return json.dumps(_wrap(P.st_read, project, block), ensure_ascii=False)

    @mcp.tool()
    def autoshop_st_write(project: str, block: str, text: str, mode: str = 'prepend') -> str:
        """写 ST 块：把 text 重新加密写回 <project>\\<block>.ST。
        mode=prepend 插到正文最前（加注释/头），mode=replace 整段替换。
        尾部交叉引用区原样保留，写前自动备份到 <project>\\_bak\\<block>.ST.orig，
        写完立刻回读校验（tail_preserved / roundtrip_ok）。
        ⚠ 必须在 AutoShop 关闭状态下写；写完后用 autoshop_open_project + autoshop_compile 验收。"""
        import autoshop_prog as P
        return json.dumps(_wrap(P.st_write, project, block, text, mode), ensure_ascii=False)

    # ---------- 并入层：开源包 Ryder109/AutoshopCtrl_MCP 的能力已收编为我们的工具 ----------

    @mcp.tool()
    def autoshop_new_project(name: str, parent_dir: str, model: str = 'Easy521',
                             overwrite: bool = False) -> str:
        """从零建一个空工程（离线落盘，全程不启动 AutoShop）。默认机型 Easy521。
        返回工程目录、.hcp 路径、文件个数（正常 45 个）。"""
        import autoshop_merge as M
        return json.dumps(_wrap(M.new_project, name, parent_dir, model, overwrite), ensure_ascii=False)

    @mcp.tool()
    def autoshop_gen_project(project_dir: str, spec: str = '{}', dry: bool = False) -> str:
        """关态一次性生成程序内容：梯形图整块（触点/线圈/并支/应用指令/注释/调 SBR·FB）、
        结构体·枚举·多张变量表(.gvt)·功能块实例·软元件表。spec 是同它文档一致的 JSON 字符串。
        会先自动"存盘并关闭"AutoShop（铁律：关态才能改盘），写完立刻回读核对每个文件的字节数与网络数。"""
        import autoshop_merge as M
        return json.dumps(_wrap(M.gen_project, project_dir, spec, dry), ensure_ascii=False)

    @mcp.tool()
    def autoshop_read_body(project_dir: str, block: str) -> str:
        """离线读任意块的正文（.LD/.ST/.FB/.FC/.stru/.fbi/.gvt…），不需要开软件。
        block 可写 'SBR_Test' / 'SBR_Test.LD' / 绝对路径。"""
        import autoshop_merge as M
        return json.dumps(_wrap(M.read_body, project_dir, block), ensure_ascii=False)

    @mcp.tool()
    def autoshop_close_project(project_dir: str = '', project_hcp: str = '') -> str:
        """先保存再关闭工程（绝不直接杀进程丢改动），用于进入关态写入。"""
        import autoshop_merge as M
        return json.dumps(_wrap(M.close_project, project_dir, project_hcp), ensure_ascii=False)

    @mcp.tool()
    def autoshop_compile_project(project_dir: str, save_on_success: bool = True) -> str:
        """打开工程 → 真键击 F7 → 回读编译消息 → 成功则存盘；同时把每个块的 .rst 首行并进结果
        （这是"编译器认了"的硬证据，不看工具自己怎么说）。"""
        import autoshop_merge as M
        return json.dumps(_wrap(M.compile_project, project_dir, save_on_success), ensure_ascii=False)

    @mcp.tool()
    def autoshop_knowledge(topic: str = 'iron_rules') -> str:
        """查内建手册：iron_rules(19条铁律) / formats(.hcp/.gvt/.LD 格式与类型码) / pipeline(标准流程) /
        naming 或 doc:<文件名>(命名规范等原文) / pitfalls(雷点) / first_call。"""
        import autoshop_merge as M
        return json.dumps(_wrap(M.knowledge, topic), ensure_ascii=False)

    @mcp.tool()
    def autoshop_pack_status() -> str:
        """体检：本 MCP 现有工具清单、内置引擎是否在位、AutoShop 是否在跑。"""
        import autoshop_merge as M
        return json.dumps(_wrap(M.pack_status), ensure_ascii=False)

    @mcp.tool()
    def autoshop_vendor_call(tool: str, args: str = '{}') -> str:
        """底层兜底：直接调内置引擎的某个工具（如 autoshop_exec / autoshop_scripts），参数 JSON 原样传。
        日常不用它，上面的具名工具已覆盖。"""
        import vendor_bridge as V
        return json.dumps(_wrap(V.call, tool, args), ensure_ascii=False)

    # ---------- 变量表（软元件表 / 全局变量） ----------

    @mcp.tool()
    def autoshop_vars_read(csv_path: str) -> str:
        """解析变量 CSV（导出产物或待检查的 CSV），返回 [{变量名,数据类型,初始值,掉电保持,网络公开,注释,软元件地址}]。"""
        import autoshop_vars as V
        try:
            rows = V.vars_read_csv(csv_path)
            return json.dumps({'ok': True, 'count': len(rows), 'rows': rows}, ensure_ascii=False)
        except Exception as e:
            return json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False)

    # ---------- 全局变量表 .gvt：关态直读直写（文件层，零坐标、零对话��） ----------

    @mcp.tool()
    def autoshop_gvt_list(project: str) -> str:
        """列出工程下所有全局变量表 *.gvt 及其变量数量（关态文件层解析，不需要开 AutoShop）。"""
        import autoshop_gvt as G
        return json.dumps(_wrap(G.list_tables, project), ensure_ascii=False)

    @mcp.tool()
    def autoshop_gvt_read(project: str, table: str = '') -> str:
        """读全局变量表：table 留空则读全部 .gvt；传 HMI 或 HMI.gvt 只读一张。
        返回每张表的 [{name,type,init,keep,addr,comment}] 与行数、文件字节、解析校验结果。"""
        import autoshop_gvt as G
        return json.dumps(_wrap(G.read_tables, project, table), ensure_ascii=False)

    @mcp.tool()
    def autoshop_gvt_write(project: str, table: str, vars: list, mode: str = 'merge') -> str:
        """关态写全局变量表：把 vars（[{name,type,init,keep,addr,comment}]）写入 <project>\\<table>.gvt。
        type 支持 BOOL/INT/DINT/REAL/IP/BYTE；keep 写“保持/不保持”；addr 可写软元件如 M100（可空）。
        mode=merge 同名覆盖、其余保留；mode=replace 整表覆写。
        每行尾块原样留存，未改动行逐字节不变；写前自动备份 .gvt.orig，写完回读校验。
        ⚠ 需 AutoShop 关闭；写入后用 autoshop_open_project + autoshop_compile 验收（编译 0 错即真生效）。"""
        import autoshop_gvt as G
        return json.dumps(_wrap(G.write_table, project, table, vars, mode), ensure_ascii=False)

    # ---------- 梯形图 .LD：关态读（只读，写未开放） ----------

    @mcp.tool()
    def autoshop_ld_list(project: str) -> str:
        """列出工程下所有梯形图块 *.LD，标注元素数与当前能否解析。"""
        import autoshop_ld as L
        return json.dumps(_wrap(L.list_blocks, project), ensure_ascii=False)

    @mcp.tool()
    def autoshop_ld_read(project: str, block: str) -> str:
        """关态读梯形图块：返回每个元素 {net,row,col,kind,text}（kind 为 LD/LDI/OUT/应用/注释…），
        以及网络行号表、连接器数、回写一致性。
        ⚠ 只支持由触点/线圈/应用指令/网络注释组成的网络；含 CLDBlock(14) 或 EXECUTE(17)
        （内嵌 ST 代码）的块会明确返回 ok=false 与漂移位置，不猜测。"""
        import autoshop_ld as L
        return json.dumps(_wrap(L.read_block, project, block), ensure_ascii=False)


def selftest():
    print('[1] status:', json.dumps(_wrap(C.status), ensure_ascii=False))
    pid = _pid()
    print('[2] focus :', C.foreground(pid))
    print('[3] shot  :', C.screenshot(os.path.join(os.environ.get('TEMP') or os.getcwd(), 'autoshop_selftest.png')))
    print('[4] tools :', 'mcp ok' if mcp else 'mcp import failed: %s' % _IMPORT_ERR)


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        selftest()
    elif mcp:
        mcp.run()
    else:
        print('缺少 mcp 依赖：pip install "mcp>=1.2"', file=sys.stderr)
        sys.exit(2)


