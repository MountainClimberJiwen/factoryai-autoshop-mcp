"""AutoShop 打开 .hcpp 的自动判定（无需人工）。

流程：杀残留 → 启动 → 等"打开"对话框 → 组合框填路径 → 点"打开" →
每 0.3s 扫窗口 25s，抓到含"打不开/无效/失败"的对话框即判失败，并截图留证。
"""
import argparse, json, os, subprocess, sys, time

EXE = os.environ.get('AUTOSHOP_EXE', r'D:\Inovance Control\AutoShop\AutoShop.exe')
BAD = ('打不开', '文件名无效', '打开失败', '文件不存在', '不是有效的')


def texts(win, depth=0):
    out = []
    try:
        for c in win.children():
            t = (c.window_text() or '').strip()
            if t:
                out.append(t)
            if depth < 4:
                out += texts(c, depth + 1)
    except Exception:
        pass
    return out


def main(path, wait, shot):
    path = os.path.abspath(path)
    subprocess.run(['taskkill', '/IM', 'AutoShop.exe', '/T', '/F'], capture_output=True)
    time.sleep(3)
    p = subprocess.Popen([EXE])
    from pywinauto import Desktop, keyboard as kb
    d = Desktop(backend='win32')
    time.sleep(10)
    dlg, edit_ok = None, False
    for i in range(120):
        try:
            d.window(title_re='AutoShop V4').set_focus()
        except Exception:
            pass
        try:
            dlg = d.window(title='打开', class_name='#32770')
            if dlg.exists():
                dlg.child_window(class_name='ComboBoxEx32', found_index=0)\
                   .child_window(class_name='Edit', found_index=0)\
                   .set_edit_text(path)
                edit_ok = True
                break
        except Exception:
            pass
        if i % 10 == 9:
            try:
                kb.send_keys('^o')
            except Exception:
                pass
        time.sleep(1)
    if not edit_ok:
        print(json.dumps({'verdict': 'setup_failed', 'hcpp': path}, ensure_ascii=False))
        return 3
    time.sleep(1)
    dlg.set_focus()
    kb.send_keys('{ENTER}')

    stem = os.path.splitext(os.path.basename(path))[0]
    t0 = time.time(); hits = []; title_ok = None; imgs = []
    while time.time() - t0 < wait:
        for w in d.windows():
            try:
                if w.process_id() != p.pid:
                    continue
                tt = (w.window_text() or '').strip()
                body = texts(w)
                joined = tt + ' ' + ' '.join(body)
                if any(k in joined for k in BAD):
                    hits.append({'title': tt, 'class': w.class_name(), 'texts': body[:12]})
                if stem in tt and 'AutoShop' in tt:
                    title_ok = tt
            except Exception:
                continue
        if hits or title_ok:
            break
        time.sleep(0.3)
    if shot:
        try:
            from PIL import ImageGrab
            ImageGrab.grab().save(shot)
            imgs.append(shot)
        except Exception:
            pass
    res = {'hcpp': path, 'pid': p.pid, 'verdict': 'open_failed' if hits else (
        'opened' if title_ok else 'no_error'), 'main_window': title_ok,
           'errors': hits, 'shot': imgs, 'elapsed_s': round(time.time() - t0, 1)}
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 2 if hits else (0 if title_ok else 3)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('hcpp'); ap.add_argument('--wait', type=float, default=25)
    ap.add_argument('--shot', default=None)
    a = ap.parse_args()
    sys.exit(main(a.hcpp, a.wait, a.shot))
