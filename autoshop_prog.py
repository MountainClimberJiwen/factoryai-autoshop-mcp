#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""AutoShop 程序级原语：命令行开工程 / ST 读写（关态磁盘改文件）/ 编译 / 保存
全部零坐标：开工程走命令行参数，ST 读写走文件层，编译保存走真实键击（前台即可，不点坐标）。
"""
import ctypes, hashlib, os, struct, subprocess, sys, time, glob
from ctypes import wintypes as w

KEY = b"SclSoftware"
ST_HEAD = 217              # .ST 公共头长度


def _find_exe():
    env = os.environ.get("AUTOSHOP_EXE", "").strip()
    if env:
        return env
    for p in (r"D:\Inovance Control\AutoShop\AutoShop.exe",
              r"C:\Program Files\Inovance Control\AutoShop\AutoShop.exe",
              r"C:\Program Files (x86)\Inovance Control\AutoShop\AutoShop.exe",
              r"C:\Inovance Control\AutoShop\AutoShop.exe"):
        if os.path.exists(p):
            return p
    return r"D:\Inovance Control\AutoShop\AutoShop.exe"


EXE = _find_exe()
u = ctypes.windll.user32
CB = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


# ---------------- 加密层（与 .hcp 同套 SclSoftware 变换） ----------------
def dec(d):
    out = bytearray(len(d))
    for i, b in enumerate(d):
        if i % 2 == 0:
            b ^= (i & 0xFF)
        out[i] = (b - KEY[(i + 1) % 11]) & 0xFF
    return bytes(out)


def enc(d):
    out = bytearray(len(d))
    for i, b in enumerate(d):
        v = (b + KEY[(i + 1) % 11]) & 0xFF
        if i % 2 == 0:
            v ^= (i & 0xFF)
        out[i] = v
    return bytes(out)


def st_path(project, block):
    if not block.upper().endswith(".ST"):
        block += ".ST"
    p = os.path.join(project, block)
    if not os.path.exists(p):
        p = os.path.join(project, "ST", block)   # 兼容 ST 子目录布局
    return p


def st_list(project):
    return sorted(os.path.basename(p) for p in glob.glob(os.path.join(project, "*.ST")))


def st_read(project, block):
    p = st_path(project, block)
    raw = open(p, "rb").read()
    ln = struct.unpack("<I", raw[ST_HEAD:ST_HEAD + 4])[0]
    plain = dec(raw[ST_HEAD + 4:ST_HEAD + 4 + ln]).decode("utf-8", "replace")
    return {"ok": True, "path": p, "block": os.path.basename(p), "plain_chars": len(plain),
            "plain_bytes": ln, "file_bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(), "plain": plain}


def st_write(project, block, text, mode="prepend"):
    """mode=prepend 把 text 插到正文最前（加注释/头部）；replace 则整段替换正文。
    尾部交叉引用区原样保留；写前自动备份到 <project>\\_bak\\<block>.orig"""
    p = st_path(project, block)
    raw = open(p, "rb").read()
    ln = struct.unpack("<I", raw[ST_HEAD:ST_HEAD + 4])[0]
    body_old = raw[ST_HEAD + 4:ST_HEAD + 4 + ln]
    tail = raw[ST_HEAD + 4 + ln:]
    plain_old = dec(body_old).decode("utf-8", "replace")
    new_plain = text + plain_old if mode == "prepend" else text
    if not new_plain.endswith("\n"):
        new_plain += "\n"
    bak_dir = os.path.join(project, "_bak")
    os.makedirs(bak_dir, exist_ok=True)
    bak = os.path.join(bak_dir, os.path.basename(p) + ".orig")
    if not os.path.exists(bak):
        open(bak, "wb").write(raw)
    nb = new_plain.encode("utf-8")
    head = bytearray(raw[:ST_HEAD + 4])
    struct.pack_into("<I", head, ST_HEAD, len(nb))
    body_new = enc(nb)
    out = bytes(head) + body_new + tail
    open(p, "wb").write(out)
    # 回读校验
    raw2 = open(p, "rb").read()
    ln2 = struct.unpack("<I", raw2[ST_HEAD:ST_HEAD + 4])[0]
    t2 = dec(raw2[ST_HEAD + 4:ST_HEAD + 4 + ln2]).decode("utf-8", "replace")
    return {"ok": t2.startswith(text[:40]) and raw2[ST_HEAD + 4 + ln2:] == tail,
            "path": p, "block": os.path.basename(p),
            "old_bytes": len(raw), "new_bytes": len(raw2),
            "plain_chars": len(new_plain), "tail_preserved": raw2[ST_HEAD + 4 + ln2:] == tail,
            "roundtrip_ok": enc(dec(body_new)) == body_new,
            "backup": bak, "sha256": hashlib.sha256(raw2).hexdigest(),
            "head": t2[:200]}


# ---------------- 进程 / 窗口 ----------------
def pid_of(name="AutoShop"):
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq %s.exe" % name, "/NH"],
                         capture_output=True, text=True).stdout
    for ln in out.splitlines():
        f = ln.split()
        if len(f) > 2 and f[0].lower() == name.lower() + ".exe":
            return int(f[1].replace(",", ""))
    return 0


def windows_of(pid):
    res = []

    def cb(hwnd, _):
        p = w.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(hwnd):
            t = ctypes.create_unicode_buffer(512)
            u.GetWindowTextW(hwnd, t, 512)
            c = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(hwnd, c, 256)
            res.append((hwnd, t.value, c.value))
        return True

    u.EnumWindows(CB(cb), 0)
    return res


def main_window(pid):
    for h, t, c in windows_of(pid):
        if c.startswith("Afx:") and "[" in t:
            return h, t
    return 0, ""


def kill_all(wait=3.0):
    for _ in range(3):
        pid = pid_of()
        if not pid:
            return True
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        time.sleep(wait)
    return pid_of() == 0


def foreground(hwnd):
    u.ShowWindow(hwnd, 3)
    u.SetForegroundWindow(hwnd)
    time.sleep(1.0)


def close_window(hwnd):
    u.PostMessageW(hwnd, 0x0010, 0, 0)   # WM_CLOSE


# ---------------- 三个对外原语 ----------------
def open_project(hcp, kill_existing=True, wait=90):
    if not os.path.exists(hcp):
        return {"ok": False, "error": "hcp 不存在: " + hcp}
    project = os.path.splitext(os.path.basename(hcp))[0]
    if pid_of():
        if kill_existing:
            kill_all()
        else:
            h, t = main_window(pid_of())
            if project in t:
                return {"ok": True, "already_open": True, "pid": pid_of(),
                        "title": t, "hcp": hcp}
            return {"ok": False, "error": "另一个工程已打开，需先关闭: " + t}
    subprocess.Popen([EXE, hcp], cwd=os.path.dirname(EXE))
    t0 = time.time()
    while time.time() - t0 < wait:
        time.sleep(1.0)
        pid = pid_of()
        if not pid:
            continue
        h, t = main_window(pid)
        if h and project in t:
            return {"ok": True, "already_open": False, "pid": pid, "hwnd": h, "title": t,
                    "hcp": hcp, "seconds": round(time.time() - t0, 1)}
    pid = pid_of()
    return {"ok": False, "error": "%.0fs 内窗口没起来" % wait, "pid": pid,
            "windows": [t for _, t, _ in windows_of(pid)]}


def compile_and_rst(project, wait=45):
    """F7 编译（真实键击，需窗口在前台），返回每个块的 rst 首行。"""
    pid = pid_of()
    if not pid:
        return {"ok": False, "error": "AutoShop 没在运行"}
    h, t = main_window(pid)
    if not h:
        return {"ok": False, "error": "找不到主窗口"}
    foreground(h)
    t0 = time.time()
    for _ in range(3):
        for vk, up in ((0x76, False), (0x76, True)):   # F7
            u.keybd_event(vk, 0, 0x0002 if up else 0, 0)
            time.sleep(0.12)
        time.sleep(3)
    rst = []
    for _ in range(int(wait / 2)):
        time.sleep(2)
        rst = glob.glob(os.path.join(project, "STTemp", "*.rst"))
        if rst and os.path.getmtime(max(rst, key=os.path.getmtime)) > t0 - 1:
            break
    rows = []
    for f in sorted(rst):
        txt = open(f, "rb").read().decode("utf-8", "replace").strip()
        rows.append({"block": os.path.basename(f)[:-4],
                     "line1": txt.splitlines()[0] if txt else ""})
    bad = [r for r in rows if r["line1"] and not r["line1"].startswith("Success")]
    return {"ok": len(rows) > 0 and not bad, "count": len(rows), "rows": rows,
            "failed": bad, "seconds": round(time.time() - t0, 1)}


def save_project(project, block="", wait=4):
    """Ctrl+S 保存，并用文件 SHA 是否变化判定软件有没有把我们的正文吃进去。"""
    pid = pid_of()
    if not pid:
        return {"ok": False, "error": "AutoShop 没在运行"}
    h, _ = main_window(pid)
    foreground(h)
    target = st_path(project, block) if block else None
    sha0 = hashlib.sha256(open(target, "rb").read()).hexdigest() if target else ""
    mtime0 = os.path.getmtime(target) if target else 0
    u.keybd_event(0x11, 0, 0, 0)   # Ctrl down
    time.sleep(0.05)
    u.keybd_event(0x53, 0, 0, 0)   # S
    time.sleep(0.05)
    u.keybd_event(0x53, 0, 0x0002, 0)
    u.keybd_event(0x11, 0, 0x0002, 0)
    time.sleep(wait)
    if not target:
        return {"ok": True, "note": "已发 Ctrl+S"}
    sha1 = hashlib.sha256(open(target, "rb").read()).hexdigest()
    return {"ok": True, "path": target, "sha_before": sha0[:16], "sha_after": sha1[:16],
            "content_unchanged": sha0 == sha1,
            "mtime_changed": os.path.getmtime(target) != mtime0}
