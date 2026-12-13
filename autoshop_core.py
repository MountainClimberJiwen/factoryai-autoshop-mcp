"""AutoShop (Inovance Easy521) UI automation core — 全部为真机实测过的原语。

约束（实测结论，勿改）：
- 只能走 UI：AutoShop 无编程 API，.hcp 加密，Converter/Parser 导出表为空，插件框架挂不进梯形图。
- 写新指令：点空网格 → Enter → 指令框 → 粘贴整串 → Enter。指令文本必须走剪贴板，
  直接 send_keys 会把空格吞成 "LDM8000"。
- 改已有元件：双击 → 内联条只有操作数（"M8000"），改完 Enter 原地替换；用 Enter 会插入并右移。
- 插网络：先点网络左轨道选中（否则 编辑→插入网络 是灰的）→ Shift+N → 网络注释框 → 批量添加 → 确定。
- 子程序调用：空格 Ctrl+9 → "调用子程序" 对话框 → ComboBox 选名 → 确定。
- 定时器：Easy521 只有 TACR/TOFR/TONR/TPR 功能块，没有 OUT T0 K50；块能插，参数位需另填（未闭环）。
"""

import ctypes
import os
import time
import warnings

warnings.filterwarnings('ignore')

import win32clipboard  # noqa: E402
import win32con  # noqa: E402
import pywinauto  # noqa: E402
import pywinauto.controls.hwndwrapper as hw  # noqa: E402
from pywinauto import mouse  # noqa: E402
from pywinauto.keyboard import send_keys  # noqa: E402

# AutoShop 安装位置：优先读环境变量 AUTOSHOP_EXE，否则在常见安装目录里找一遍
_CANDIDATES = [
    r'D:\Inovance Control\AutoShop\AutoShop.exe',
    r'C:\Program Files\Inovance Control\AutoShop\AutoShop.exe',
    r'C:\Program Files (x86)\Inovance Control\AutoShop\AutoShop.exe',
    r'C:\Inovance Control\AutoShop\AutoShop.exe',
]


def _find_exe():
    env = os.environ.get('AUTOSHOP_EXE', '').strip()
    if env and os.path.exists(env):
        return env
    for p in _CANDIDATES:
        if os.path.exists(p):
            return p
    raise RuntimeError('没找到 AutoShop.exe，请设置环境变量 AUTOSHOP_EXE 指向它')


EXE = _find_exe()

# 1920x1080、窗口最大化时的实测网格几何（不同分辨率/窗口尺寸必须重新标定）
GEOM = {
    'rail_x': 402,     # 网络左轨道（点它=选中网络）
    'col0_x': 470,     # 第 1 列单元中心
    'col_dx': 120,     # 列间距
    'row_dy': 47,      # 网络内行距
}


# ---------------- 进程/窗口 ----------------

_APP = None


def connect():
    """连接到已运行的 AutoShop，返回 (app, pid, main_hwnd)。"""
    global _APP
    连接 = pywinauto.Application(backend='win32').connect(path=EXE)
    _APP = 连接
    proc = 连接.process
    hwnd = main_hwnd(proc)
    return 连接, proc, hwnd


def _pid_of(h):
    pid = ctypes.c_ulong(0)
    ctypes.windll.user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return pid.value


def main_hwnd(pid):
    """按类名前缀 Afx: + 标题含 AutoShop 找主窗。"""
    found = []

    def cb(h, _):
        try:
            if _pid_of(h) != pid:
                return True
            title, cls = get_title(h)
            if cls.startswith('Afx:') and 'AutoShop' in title:
                found.append(h)
        except Exception:
            pass
        return True

    ctypes.windll.user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    if not found:
        raise RuntimeError('AutoShop 主窗口未找到（程序是否已启动？）')
    return found[0]


def get_title(hwnd):
    buf = ctypes.create_unicode_buffer(512)
    ctypes.windll.user32.GetWindowTextW(hwnd, buf, 512)
    cbuf = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetClassNameW(hwnd, cbuf, 256)
    return buf.value, cbuf.value


def foreground(pid):
    """抢前台：ShowWindow(9)+BringWindowToTop+Alt+SetForegroundWindow，失败则 TOPMOST 兜底。"""
    u = ctypes.windll.user32
    h = main_hwnd(pid)
    u.ShowWindow(h, 9)
    time.sleep(0.4)
    u.BringWindowToTop(h)
    u.keybd_event(0x12, 0, 0, 0)
    u.SetForegroundWindow(h)
    u.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.6)
    if u.GetForegroundWindow() != h:
        u.SetWindowPos(h, -1, 0, 0, 0, 0, 0x0001 | 0x0002)
        time.sleep(0.3)
        u.SetWindowPos(h, -2, 0, 0, 0, 0, 0x0001 | 0x0002)
        u.SetForegroundWindow(h)
        time.sleep(0.4)
    return u.GetForegroundWindow() == h


def maximize(pid):
    ctypes.windll.user32.ShowWindow(main_hwnd(pid), 3)
    time.sleep(1.2)


def tops(pid):
    """返回该进程所有顶层窗口 [(hwnd, class_name)]。"""
    out = []

    def cb(h, _):
        try:
            if _pid_of(h) == pid:
                out.append((h, get_title(h)[1]))
        except Exception:
            pass
        return True

    ctypes.windll.user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    return out


def find_dialog(pid, title=None, has_edit=False):
    for h, cls in tops(pid):
        if cls != '#32770':
            continue
        try:
            d = hw.HwndWrapper(h)
            if title is not None and d.window_text() != title:
                continue
            if has_edit and not any(c.class_name() == 'Edit' for c in d.children()):
                continue
            return d
        except Exception:
            continue
    return None


def click_dialog_button(dlg, text):
    """对话框按钮：不点坐标，改为置前 + 回车/ESC（确定/是 → Enter，取消/否 → ESC）"""
    try:
        dlg.set_focus()
    except Exception:
        pass
    time.sleep(0.3)
    if text in ('取消', '否', '否(N)', '取消(C)'):
        send_keys('{ESC}')
    else:
        send_keys('{ENTER}')
    time.sleep(0.8)
    return True

def setclip(text):
    for _ in range(5):
        try:
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
            win32clipboard.CloseClipboard()
            return True
        except Exception:
            time.sleep(0.1)
    return False


def click(x, y):
    mouse.click(coords=(int(x), int(y)))


def dblclick(x, y):
    mouse.double_click(coords=(int(x), int(y)))


def right_click(x, y):
    mouse.right_click(coords=(int(x), int(y)))


def press(keys):
    send_keys(keys)


# ---------------- 元件 / 指令 ----------------

def _box_with_edit(pid, exclude=('网络注释', '调用子程序', '应用指令', 'AutoShop')):
    """找“指令输入框”或“元件内联编辑条”：#32770 + Edit + 确定。"""
    for h, cls in tops(pid):
        if cls != '#32770':
            continue
        try:
            d = hw.HwndWrapper(h)
            if d.window_text() in exclude:
                continue
            ch = d.children()
            if any(c.class_name() == 'Edit' for c in ch) and \
               any(c.class_name() == 'Button' and c.window_text() == '确定' for c in ch):
                return d
        except Exception:
            continue
    return None


def _fill_edit(d, text):
    """优先 set_edit_text；读回不一致再退回剪贴板粘贴。"""
    ed = [c for c in d.children() if c.class_name() == 'Edit'][0]
    try:
        ed.set_focus()
        ed.set_edit_text(text)
        time.sleep(0.2)
        if ed.window_text() == text:
            return True
    except Exception:
        pass
    setclip(text)
    ed.set_focus()
    send_keys('^a')
    time.sleep(0.15)
    send_keys('^v')
    time.sleep(0.3)
    return ed.window_text() == text


def put_instruction(pid, text, x=None, y=None):
    """在（当前或指定）空格写一条指令，如 'LD M8000' / 'AND M1' / 'OUT M100'。
    返回 (ok, detail)。"""
    if x is not None:
        click(x, y)
        time.sleep(0.4)
    send_keys('{ENTER}')
    time.sleep(1.0)
    d = _box_with_edit(pid)
    if d is None:
        return False, 'no instruction box'
    if not _fill_edit(d, text):
        return False, 'edit not filled'
    send_keys('{ENTER}')
    time.sleep(0.7)
    err = _last_error(pid)
    return (err is None), (err or 'ok')


def edit_operand(pid, text, x=None, y=None):
    """双击已有元件，改操作数（不含 LD/OUT 前缀）。原地替换，不右移。"""
    if x is not None:
        click(x, y)
        time.sleep(0.3)
        dblclick(x, y)
    else:
        send_keys('{ENTER}')
    time.sleep(1.0)
    d = _box_with_edit(pid)
    if d is None:
        return False, 'no inline editor'
    if not _fill_edit(d, text):
        return False, 'edit not filled'
    send_keys('{ENTER}')
    time.sleep(0.7)
    err = _last_error(pid)
    return (err is None), (err or 'ok')


def _last_error(pid):
    """若弹出 'AutoShop' 消息框（指令错误），返回其文本并关掉。"""
    d = find_dialog(pid, title='AutoShop', has_edit=False)
    if d is None:
        return None
    try:
        st = [c.window_text() for c in d.children() if c.class_name() == 'Static']
        msg = ' '.join(t for t in st if t)
    except Exception:
        msg = 'error dialog'
    click_dialog_button(d, '确定')
    time.sleep(0.4)
    return msg


def call_sub(pid, name):
    """空格上 Ctrl+9 生成 CALL 网络元素。"""
    send_keys('^9')
    time.sleep(1.4)
    d = find_dialog(pid, title='调用子程序')
    if d is None:
        return False, 'no 调用子程序 dialog'
    cbs = [c for c in d.children() if c.class_name() == 'ComboBox']
    if not cbs:
        return False, 'no combo'
    try:
        cbs[0].select(name)
    except Exception as e:
        return False, 'select failed: %s' % e
    time.sleep(0.5)
    click_dialog_button(d, '确定')
    time.sleep(1.2)
    return True, 'ok'


def insert_network(pid, comment, count=1, rail_x=None, y=None):
    """选中网络（点左轨道）→ Shift+N → 网络注释框 → 批量添加 → 确定。"""
    rail_x = GEOM['rail_x'] if rail_x is None else rail_x
    if y is None:
        return False, 'need y (该网络首行的屏幕 y)'
    click(rail_x, y)
    time.sleep(0.5)
    send_keys('+n')
    time.sleep(1.6)
    d = find_dialog(pid, title='网络注释')
    if d is None:
        return False, 'no 网络注释 dialog（网络未被选中？）'
    eds = [c for c in d.children() if c.class_name() == 'Edit']
    if not eds:
        return False, 'no edit'
    eds[0].set_edit_text(comment)
    if len(eds) > 1:
        eds[1].set_edit_text(str(int(count)))
    time.sleep(0.4)
    click_dialog_button(d, '确定')
    time.sleep(1.8)
    return True, 'ok'


def compile_check(pid, wait=8.0):
    """F7 编译；返回错误框文本（None 表示无错误弹窗）。"""
    send_keys('{F7}')
    time.sleep(wait)
    return _last_error(pid)


def save(pid, wait=3.0):
    send_keys('^s')
    time.sleep(wait)
    return True


def export_il(pid, wait=6.0):
    """文件 → 导出程序文件指令列表（Alt+F, 12×DOWN, Enter, 浏览文件夹→确定）。"""
    send_keys('%f')
    time.sleep(1.0)
    for _ in range(12):
        send_keys('{DOWN}')
        time.sleep(0.12)
    send_keys('{ENTER}')
    time.sleep(2.5)
    d = find_dialog(pid, title='浏览文件夹')
    if d is None:
        return False, 'no 浏览文件夹 dialog'
    click_dialog_button(d, '确定')
    time.sleep(wait)
    return True, 'ok'


def open_block(pid, block):
    """按工程树路径打开块：\\<工程名> [Easy521]\\编程\\功能块(FB)\\FB_CylinderCtrl
    注意：更稳的是截图取屏幕坐标后双击；select() 不会移动树的高亮。"""
    app = _APP if _APP else connect()[0]
    tree = app.top_window().descendants(class_name='SysTreeView32')[0]
    item = tree.get_item(block)
    item.ensure_visible()
    item.click_input(double=True)
    time.sleep(2.5)
    return True


def screenshot(path=None):
    from PIL import ImageGrab
    path = path or os.path.join(os.environ.get('TEMP') or os.getcwd(), 'autoshop_shot.png')
    ImageGrab.grab().save(path)
    return path


def cell_xy(col, row, anchor_x=None, anchor_y=None):
    """把（列, 行）换算成屏幕坐标；anchor 是该网络第 1 行第 1 列的实测坐标。"""
    ax = GEOM['col0_x'] if anchor_x is None else anchor_x
    ay = anchor_y
    if ay is None:
        raise ValueError('need anchor_y（该网络首行的屏幕 y）')
    return ax + (col - 1) * GEOM['col_dx'], ay + (row - 1) * GEOM['row_dy']


def status(pid=None):
    if pid is None:
        pid = connect()[1]
    h = main_hwnd(pid)
    u = ctypes.windll.user32
    return {
        'pid': pid,
        'hwnd': h,
        'title': get_title(h)[0],
        'foreground': u.GetForegroundWindow() == h,
        'dialogs': [get_title(x)[0] for x, c in tops(pid) if c == '#32770'],
    }
