"""AutoShop 变量表（软元件表 / 全局变量表）读写原语 —— 全部真机实测过。

实测结论（勿重复验证）：
1. 工程目录里的 <表名>.csv 只是缓存：AutoShop 打开工程会重写它。
   手改变量名无效（UI 仍显示 .gvt 里的旧名）；手加新行会被直接丢弃。
   => 文件级改 CSV 无效。
2. 权威存储：<表名>.gvt（MFC CLVTItem 二进制，变量名以 UTF-8 明文存在）+ .hcp（加密）。
   UI 改单元格 + Ctrl+S 会写进 .gvt（实测 Input.gvt 2401B→2459B，内含新名），重启重开仍在。
3. 变量表右键菜单（VSFlexGrid8N 上的自绘弹出菜单）：全选/删除/插入行/删除行/添加行/
   批量添加/导出(X)/导入(M)/导出HMI/同步到/保存配方/加载配方/读取内存/写入内存/清空列。
   批量读写走「导出 CSV → 改 → 导入」，导入会先清空当前表（有二次确认）。
4. 导出 CSV 列（GBK）：序号,变量名,数据类型,隐藏初始值,初始值,掉电保持,网络公开,注释,软元件地址
   —— 注释/数据类型/掉电保持只有这条通路能拿到（.gvt 不含注释）。
5. 交互坑：
   - 该弹出菜单是 MFC 自绘窗口，键盘 END/UP 不会移高亮（键落到网格里），
     必须用鼠标点菜单项；菜单在网格 (600,460) 处右键时布局固定，菜单项绝对坐标见 MENU_XY。
   - 截图坐标 → 真实落点差 +29px（点树节点/菜单项都要 +29）。
   - 确认框/成功提示框点按钮无效，要先 SetForegroundWindow 再按 Enter。
"""

import ctypes
import os
import time
import warnings

warnings.filterwarnings('ignore')

import autoshop_core as C  # noqa: E402
from pywinauto.controls.hwndwrapper import HwndWrapper  # noqa: E402
from pywinauto.controls.common_controls import TreeViewWrapper  # noqa: E402

u = ctypes.windll.user32
CLICK_DY = 29

# 在网格 ANCHOR 处右键后，各菜单项的屏幕绝对坐标（1920x1080、窗口最大化实测）
ANCHOR = (600, 460)
MENU_XY = {
    '显示格式': (650, 19),
    '剪切': (650, 67),
    '复制': (650, 96),
    '粘贴': (650, 125),
    '全选': (650, 295),
    '删除': (650, 331),
    '插入行': (650, 399),
    '删除行': (650, 428),
    '添加行': (650, 466),
    '批量添加': (650, 495),
    '导出': (650, 579),
    '导入': (650, 607),
    '导出HMI监控变量表': (650, 636),
    '同步到': (650, 667),
    '保存配方': (650, 695),
}

VAR_COLS = ['序号', '变量名', '数据类型', '隐藏初始值', '初始值',
            '掉电保持', '网络公开', '注释', '软元件地址']


# ---------------- 工程树 / 打开变量表 ----------------

def _child_trees(main):
    kids = []
    u.EnumChildWindows(main, ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
                       (lambda hh, lp: kids.append(hh) or True), 0)
    out = []
    for hh in kids:
        try:
            w = HwndWrapper(hh)
            if w.class_name() == 'SysTreeView32':
                out.append((hh, w.rectangle()))
        except Exception:
            pass
    return out


def _proj_root_name(pid):
    t = C.get_title(C.main_hwnd(pid))[0]
    if '  ' in t and ' - [' in t:
        path = t.split('  ')[1].split(' - [')[0]
        device = os.environ.get('AUTOSHOP_DEVICE', 'Easy521')
        return os.path.basename(path.rstrip('\\/')) + ' [' + device + ']'
    return None


def open_var_table(pid, name, x=None, y=None, dy_list=(0, CLICK_DY, -CLICK_DY, 2 * CLICK_DY, -2 * CLICK_DY)):
    """双击工程树里的变量表节点打开（标题变 [name] 视为成功）。坐标可外部给。"""
    main = C.main_hwnd(pid)
    C.foreground(pid)
    if x is not None:
        cands = [(x, y)]
    else:
        left = None
        for hh, r in _child_trees(main):
            if r.left < 450:
                left = (hh, r)
                break
        if left is None:
            return False, 'project tree not found'
        th, trect = left
        root = _proj_root_name(pid)
        if not root:
            return False, 'cannot infer project root name'
        try:
            t = TreeViewWrapper(th)
            it = t.get_item((root, '全局变量', name))
            it.ensure_visible()
            time.sleep(0.4)
            cr = it.client_rect()
        except Exception as e:
            return False, 'tree item %s: %s' % (name, e)
        base = (trect.left + cr.left + 30, trect.top + cr.top + 12)
        cands = [(base[0], base[1] + d) for d in dy_list]

    for cx, cy in cands:
        u.SetCursorPos(int(cx), int(cy))
        time.sleep(0.15)
        for _ in range(2):
            u.mouse_event(2, 0, 0, 0, 0)
            u.mouse_event(4, 0, 0, 0, 0)
            time.sleep(0.15)
        time.sleep(2.2)
        if '[%s]' % name in C.get_title(main)[0]:
            return True, 'opened %s at (%d,%d)' % (name, cx, cy)
    return False, 'open_var_table failed for %s' % name


def var_menu(item, anchor=ANCHOR):
    """在变量表弹右键菜单并用鼠标点中 item（键盘无效，必须鼠标点）。"""
    if item not in MENU_XY:
        return False, 'unknown menu item %s' % item
    mx, my = MENU_XY[item]
    u.SetCursorPos(anchor[0], anchor[1])
    time.sleep(0.25)
    u.mouse_event(8, 0, 0, 0, 0)
    u.mouse_event(16, 0, 0, 0, 0)
    time.sleep(1.2)
    u.SetCursorPos(mx, my)
    time.sleep(0.3)
    u.mouse_event(2, 0, 0, 0, 0)
    u.mouse_event(4, 0, 0, 0, 0)
    time.sleep(2.2)
    return True, 'menu %s clicked at (%d,%d)' % (item, mx, my)


# ---------------- 对话框 ----------------

def _dismiss_message(pid):
    """关掉 AutoShop 消息框：点按钮无效，置前后按 Enter。"""
    for hh, cls in C.tops(pid):
        if cls != '#32770':
            continue
        w = HwndWrapper(hh)
        if w.window_text() == 'AutoShop':
            u.SetForegroundWindow(hh)
            time.sleep(0.4)
            C.press('{ENTER}')
            time.sleep(1.2)
            return True
    return False


def _set_dialog_path(pid, title, path):
    d = C.find_dialog(pid, title=title, has_edit=True)
    if d is None:
        return False
    eds = [c for c in d.children() if c.class_name() == 'Edit']
    if not eds:
        return False
    eds[0].set_edit_text(path)
    time.sleep(0.3)
    C.press('{ENTER}')
    time.sleep(1.8)
    _dismiss_message(pid)
    return True


# ---------------- 导出 / 导入 ----------------

def vars_export(pid, out_path, anchor=ANCHOR, tries=2):
    d = None
    for i in range(tries):
        ok, detail = var_menu('导出', anchor)
        if not ok:
            return False, detail
        d = _set_dialog_path(pid, '另存为', out_path)
        if d:
            break
        time.sleep(1.0)
    if not d:
        return False, 'no 另存为 dialog（菜单是否点错？先点一下网格/截图核对 ANCHOR）'
    _dismiss_message(pid)
    time.sleep(0.6)
    return (os.path.exists(out_path), 'exported %s' % out_path if os.path.exists(out_path) else 'file missing')


def vars_import(pid, csv_path, anchor=ANCHOR):
    ok, detail = var_menu('导入', anchor)
    if not ok:
        return False, detail
    if not _set_dialog_path(pid, '打开', csv_path):
        return False, 'no 打开 dialog（菜单是否点错？）'
    time.sleep(1.2)
    _dismiss_message(pid)   # 「当前表格将被清空…是否继续」确认框
    time.sleep(2.0)
    _dismiss_message(pid)   # 收尾的「导入数据成功」
    time.sleep(0.8)
    return True, 'imported %s' % csv_path


# ---------------- CSV 结构 ----------------

def _decode(raw):
    for enc in ('gbk', 'utf-16', 'utf-8-sig', 'utf-8'):
        try:
            return raw.decode(enc), enc
        except Exception:
            continue
    return raw.decode('gbk', 'ignore'), 'gbk?'


def vars_read_csv(path):
    raw = open(path, 'rb').read()
    txt, enc = _decode(raw)
    lines = [l for l in txt.splitlines() if l.strip()]
    if not lines:
        return []
    rows = []
    for line in lines[1:]:
        cells = [c.strip() for c in line.split(',')]
        cells += [''] * (len(VAR_COLS) - len(cells))
        d = dict(zip(VAR_COLS, cells[:len(VAR_COLS)]))
        if d['变量名']:
            rows.append(d)
    return rows


def vars_write_csv(path, rows):
    """按 AutoShop 导出格式写 GBK CSV，可直接喂给导入。"""
    out = [','.join(VAR_COLS) + ',']
    for i, r in enumerate(rows, 1):
        cells = [r.get(c, '') for c in VAR_COLS]
        cells[0] = str(i)
        out.append(','.join(cells) + ',')
    with open(path, 'wb') as f:
        f.write('\n'.join(out).encode('gbk', 'ignore') + b'\n')
    return path


def vars_add(pid, work_csv, name, dtype='BOOL', init='OFF', retain='不保持',
             public='私有', comment='', addr='', anchor=ANCHOR):
    """新增一条变量：导出当前表 → 追加 → 导入。返回 (ok, detail, rows)。"""
    cur = os.path.splitext(work_csv)[0] + '_cur.csv'
    ok, d = vars_export(pid, cur, anchor)
    if not ok:
        return False, 'export failed: %s' % d, []
    rows = vars_read_csv(cur)
    if name in [r['变量名'] for r in rows]:
        return False, 'variable exists: %s' % name, rows
    rows.append({'变量名': name, '数据类型': dtype, '隐藏初始值': '', '初始值': init,
                 '掉电保持': retain, '网络公开': public, '注释': comment, '软元件地址': addr})
    vars_write_csv(cur, rows)
    ok, d2 = vars_import(pid, cur, anchor)
    return ok, d2, rows

