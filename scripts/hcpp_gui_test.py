"""用 AutoShop 本体打开一个 .hcpp，判定是"工程打开成功"还是"工程打不开"。

只用窗口标题/对话框文本判定，不做坐标模拟、不改工程内容。
退出码：0 = 打开成功；2 = 打不开；3 = 无法判定/超时。
"""
import argparse
import json
import subprocess
import sys
import time
import os

EXE = os.environ.get('AUTOSHOP_EXE', r'D:\Inovance Control\AutoShop\AutoShop.exe')


def children_text(win, depth=0):
    out = []
    try:
        for c in win.children():
            t = (c.window_text() or '').strip()
            if t:
                out.append(t)
            if depth < 3:
                out += children_text(c, depth + 1)
    except Exception:
        pass
    return out


def run(path, wait, keep_open=False):
    p = subprocess.Popen([EXE, os.path.abspath(path)])
    time.sleep(wait)
    result = {'hcpp': os.path.abspath(path), 'pid': p.pid, 'windows': [],
              'error_dialog': None}
    stem = os.path.splitext(os.path.basename(path))[0]
    try:
        from pywinauto import Desktop
        d = Desktop(backend='win32')
        for w in d.windows():
            try:
                if w.process_id() != p.pid:
                    continue
                title = (w.window_text() or '').strip()
                texts = children_text(w)
                joined = ' '.join([title] + texts)
                rec = {'title': title, 'class': w.class_name(), 'texts': texts[:12]}
                result['windows'].append(rec)
                if '打不开' in joined:
                    result['error_dialog'] = rec
                if stem in joined:
                    result['matches_stem'] = True
            except Exception:
                continue
    except Exception as e:
        result['error'] = 'pywinauto: %s' % e
    err = result['error_dialog'] is not None
    result['verdict'] = 'open_failed' if err else (
        'opened' if result.get('matches_stem') else 'unknown')
    if not keep_open:
        subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'],
                       capture_output=True)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if err else (0 if result['verdict'] == 'opened' else 3)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('hcpp')
    ap.add_argument('--wait', type=float, default=45)
    ap.add_argument('--keep-open', action='store_true')
    a = ap.parse_args()
    sys.exit(run(a.hcpp, a.wait, a.keep_open))
