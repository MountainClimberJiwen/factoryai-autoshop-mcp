"""演示：用 IL 写一块梯形图 → 无界面编译 → AutoShop 打开看排版 → 截图。

只用窗口文本与树节点操作，不做坐标盲点。
"""
import json
import os
import shutil
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import autoshop_native as N  # noqa: E402
import autoshop_hcpp as H  # noqa: E402

PY = sys.executable
SRC = os.environ.get('AS_LD_SRC', r'C:\Users\zboya\Documents\sa37\ASMCP_P2')
WORK = os.path.join(os.environ.get('TEMP', r'C:\Temp'), 'lddemo')


def main():
    os.makedirs(WORK, exist_ok=True)
    proj = os.path.join(WORK, os.path.basename(SRC))
    if os.path.isdir(proj):
        shutil.rmtree(proj)
    shutil.copytree(SRC, proj)
    print('工程副本:', proj)

    nets = [
        {'comment': '起步自保', 'il': 'LD X0\nOR Y0\nAND X1\nOUT Y0'},
        {'comment': '两触点串联', 'il': 'LD X2\nAND X3\nOUT Y1'},
    ]
    w = N.write_ladder(proj, 'SBR_LD1', nets, pack=False)
    print('写梯形图: ok=%s block=%s file=%s bytes=%s roundtrip=%s' % (
        w.get('ok'), w.get('pouName'), w.get('fileName'), w.get('sizeBytes'),
        w.get('roundtripVerified')))
    if not w.get('ok'):
        print('失败:', w.get('error'))
        return 2
    print('内核回读 IL:\n' + (w.get('decompiledIl') or ''))

    c = N.compile_project(proj)
    print('编译: ok=%s errors=%s warnings=%s %sms | %s' % (
        c.get('ok'), c.get('errorCount'), c.get('warningCount'),
        c.get('elapsedMs'), c.get('summary')))

    hcpp = os.path.join(WORK, 'ASMCP_P2_ld.hcpp')
    h = H.pack(proj, hcpp)
    print('打包: %s bytes=%s entries=%s' % (hcpp, h.get('bytes'), h.get('entry_count')))

    # 打开 AutoShop 并看梯形图
    r = subprocess.run([PY, '-X', 'utf8', os.path.join(REPO, 'scripts', 'hcpp_open.py'),
                        hcpp, '--shot', os.path.join(WORK, 'shot_open.png')],
                       capture_output=True, text=True, encoding='utf-8')
    print(r.stdout.strip().splitlines()[-1] if r.stdout else r.stderr[-300:])

    from pywinauto import Desktop
    app = Desktop(backend='win32').window(title_re='AutoShop V4')
    print('AutoShop 窗口:', app.window_text())
    tree = app.descendants(class_name='SysTreeView32')[0]
    labels = [t for t in tree.texts() if 'SBR_LD1' in t or '网络' in t]
    print('工程树里看到的块与网络:', labels)

    item = tree.get_item(r'\ASMCP_P2 [Easy521]\编程\程序块\SBR_LD1')
    try:
        item.ensure_visible()
        item.click_input(double=True)
        time.sleep(6)
    except Exception as e:
        print('（打开块视图这一步跳过：%s）' % e)
    from PIL import ImageGrab
    shot = os.path.join(WORK, 'shot_ladder.png')
    ImageGrab.grab().save(shot)
    print('梯形图截图:', shot)


if __name__ == '__main__':
    sys.exit(main())
