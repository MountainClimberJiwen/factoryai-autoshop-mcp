#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""AutoShop 全局变量表 .gvt 关态读写（明文，无加密，无 UI）

布局：217 B 头 + u32 LE 变量数 + 记录串
记录：[u32 f1][u32 f2=f1][esc 名][esc 初值][1B 保持:2=保持/1=不保持][1B 1][1B 0][1B 0]
      [u32 tick][esc 注释] + 尾块 + [描述符，仅 STRING/数组/结构体/枚举]
尾块两种（本项目实测，4.12 保存）：
      无软元件地址 = FF FE FF + 9×00
      有软元件地址 = FF FE FF + escUTF16(地址) + 8×00 + 01 00 00 00 01 00 00 00
esc = 1B 长度 + 正文；长度 0xFF 时后跟 2B LE 真实长度。

读写策略：读时把每一行的“尾块+描述符”原样留存（tail），写时原样拼回，
因此 read→build 对原文件必须逐字节一致（roundtrip 自检）。
"""
import struct

HEAD = 217
T_BOOL, T_INT, T_DINT, T_REAL = 0x0001, 0x0004, 0x0010, 0x0020
T_IP, T_BYTE, T_STRING, T_ARRAY, T_STRUCT, T_ENUM, T_FBINST = 0x1000, 0x2000, 0x0800, 0x0080, 0x0040, 0x4000, 0x0100
PAD = b"\xff\xfe\xff" + b"\x00" * 9
TYPES = {T_BOOL: "BOOL", T_INT: "INT", T_DINT: "DINT", T_REAL: "REAL", T_IP: "IP",
         T_BYTE: "BYTE", T_STRING: "STRING", T_ARRAY: "ARRAY", T_STRUCT: "DUT",
         T_ENUM: "ENUM", T_FBINST: "FB"}
BASIC = {"BOOL": T_BOOL, "INT": T_INT, "DINT": T_DINT, "REAL": T_REAL, "IP": T_IP, "BYTE": T_BYTE}


def esc_x(s):
    b = s.encode("utf-8")
    return bytes([len(b)]) + b if len(b) < 0xFF else b"\xff" + struct.pack("<H", len(b)) + b


def esc_r(d, i):
    n = d[i]
    if n == 0xFF:
        ln = struct.unpack("<H", d[i + 1:i + 3])[0]
        return d[i + 3:i + 3 + ln], i + 3 + ln
    return d[i + 1:i + 1 + n], i + 1 + n


def esc_u16(s):
    return bytes([len(s)]) + s.encode("utf-16-le")


def _txt(b, strict=False):
    for enc in ("utf-8", "gbk"):
        try:
            s = b.decode(enc)
        except UnicodeDecodeError:
            continue
        if strict and ("\x00" in s or any(ord(c) < 0x20 and c not in "\t\r\n" for c in s)):
            raise ValueError("字符串含控制字符")
        return s
    if strict:
        raise ValueError("字符串非 utf-8/gbk")
    return b.decode("utf-8", "replace")


def _fields(d, i):
    """严格解析到注释结尾，返回 (dict, 结束位置)；不合法抛 ValueError。"""
    f1, f2 = struct.unpack("<II", d[i:i + 8])
    if f1 != f2 or f1 not in TYPES:
        raise ValueError("类型码不合法 %r" % (d[i:i + 8]))
    i += 8
    nb, i = esc_r(d, i)
    ib, i = esc_r(d, i)
    if d[i + 1] != 1 or d[i + 2] != 0 or d[i + 3] != 0:
        raise ValueError("保持块不合法 %r" % d[i:i + 4])
    keep = 2 if d[i] == 2 else 1
    i += 4
    tick = struct.unpack("<I", d[i:i + 4])[0]
    i += 4
    cb, i = esc_r(d, i)
    if d[i:i + 3] != b"\xff\xfe\xff":
        raise ValueError("尾块头不合法 @%d %r" % (i, d[i:i + 6]))
    return {"f1": f1, "type": TYPES[f1], "name": _txt(nb, True), "init": _txt(ib),
            "keep": "保持" if keep == 2 else "不保持", "tick": tick, "comment": _txt(cb)}, i


def _addr_of(tail):
    if len(tail) > 3 and tail[0:3] == b"\xff\xfe\xff" and tail[3] != 0:
        n = tail[3]
        return tail[4:4 + 2 * n].decode("utf-16-le", "replace")
    return ""


def _scan(d, i):
    """从 i 起找上一条记录之后的下一条记录起点；找不到返回 len(d)。"""
    for p in range(i, len(d) - 12):
        if d[p:p + 3] != b"\xff\xfe\xff":
            continue
        # 尾块之后紧跟的全部候选起点
        for q in range(p + 3, min(p + 400, len(d) - 8)):
            try:
                _fields(d, q)
                return q
            except Exception:
                continue
    return len(d)


def read(path):
    d = open(path, "rb").read()
    n = struct.unpack("<I", d[HEAD:HEAD + 4])[0]
    i = HEAD + 4
    rows, err = [], None
    for _ in range(n):
        if i >= len(d):
            break
        try:
            r, e = _fields(d, i)
        except Exception as ex:
            err = "%s @%d" % (ex, i)
            break
        nxt = _scan(d, e)
        r["tail"] = d[e:nxt]
        r["addr"] = _addr_of(r["tail"])
        rows.append(r)
        i = nxt
    return {"path": path, "count_declared": n, "count_read": len(rows), "rows": rows,
            "error": err, "trailing_bytes": len(d) - i, "file_bytes": len(d)}


def build(rows, base=None):
    out = bytearray(base[:HEAD] if base else SKEL[:HEAD])
    body = bytearray()
    for idx, r in enumerate(rows):
        f1 = r.get("f1") or BASIC[r.get("type", "BOOL")]
        body += struct.pack("<II", f1, f1)
        body += esc_x(r["name"]) + esc_x(str(r.get("init", "")))
        body += bytes([2 if r.get("keep") == "保持" else 1, 1, 0, 0])
        body += struct.pack("<I", r["tick"] if "tick" in r else (0x02102000 + 0x10 * idx))
        body += esc_x(r.get("comment", ""))
        if r.get("tail"):
            body += r["tail"]
        elif r.get("addr"):
            body += b"\xff\xfe\xff" + esc_u16(r["addr"]) + b"\x00" * 8 + b"\x01\x00\x00\x00\x01\x00\x00\x00"
        else:
            body += PAD
    out += struct.pack("<I", len(rows)) + body
    return bytes(out)


def roundtrip_ok(path):
    r = read(path)
    if r["error"] or r["trailing_bytes"]:
        return False
    return build(r["rows"], open(path, "rb").read()) == open(path, "rb").read()


SKEL = b"\x00" * HEAD


def load_skeleton(path):
    global SKEL
    SKEL = open(path, "rb").read()[:HEAD]


# ---------------- MCP 用的高层接口 ----------------

def _tbl_path(project, table):
    import os
    p = os.path.join(project, table if table.lower().endswith(".gvt") else table + ".gvt")
    return p


def list_tables(project):
    import glob, os
    out = []
    for p in sorted(glob.glob(os.path.join(project, "*.gvt"))):
        try:
            r = read(p)
            out.append({"file": os.path.basename(p), "vars": r["count_read"], "bytes": r["file_bytes"],
                        "ok": not r["error"]})
        except Exception as e:
            out.append({"file": os.path.basename(p), "vars": 0, "bytes": 0, "ok": False, "error": str(e)})
    return {"ok": True, "project": project, "tables": out, "count": len(out)}


def read_tables(project, table=""):
    import glob, os
    paths = [_tbl_path(project, table)] if table else sorted(glob.glob(os.path.join(project, "*.gvt")))
    res = []
    for p in paths:
        if not os.path.exists(p):
            return {"ok": False, "error": "找不到 %s" % p}
        r = read(p)
        rows = [{k: x.get(k) for k in ("name", "type", "init", "keep", "addr", "comment", "tick", "desc", "array_len")}
                for x in r["rows"]]
        res.append({"file": os.path.basename(p), "count": r["count_read"], "declared": r["count_declared"],
                    "bytes": r["file_bytes"], "vars": rows, "error": r["error"]})
    return {"ok": all(not x["error"] for x in res), "project": project, "tables": res}


def write_table(project, table, vars, mode="merge"):
    import hashlib, os, shutil, time
    p = _tbl_path(project, table)
    if not os.path.exists(p):
        return {"ok": False, "error": "找不到 %s" % p}
    d0 = open(p, "rb").read()
    r = read(p)
    if r["error"] or r["trailing_bytes"]:
        return {"ok": False, "error": "原表解析失败，拒绝写入：%s" % r["error"]}
    rows = r["rows"]
    # 新行尾块模板：按有无软元件地址取同族
    tmpl_addr = next((x["tail"] for x in rows if x.get("addr")), None)
    tmpl_plain = next((x["tail"] for x in rows if not x.get("addr")), None) or PAD
    max_tick = max([x["tick"] for x in rows] or [0x02102000 - 0x10])
    new_names = []
    for v in vars or []:
        name = (v.get("name") or "").strip()
        if not name:
            continue
        new_names.append(name)
        tgt = next((x for x in rows if x["name"] == name), None) if mode == "merge" else None
        if tgt is None:
            max_tick += 0x10
            row = {"type": v.get("type", "BOOL"), "name": name, "init": v.get("init", ""),
                   "keep": v.get("keep", "不保持"), "comment": v.get("comment", ""), "tick": max_tick,
                   "addr": v.get("addr", "")}
            if row["addr"] and tmpl_addr:
                row["tail"] = tmpl_addr
            elif row["addr"]:
                row["tail"] = b"\xff\xfe\xff" + esc_u16(row["addr"]) + b"\x00" * 8 + b"\x01\x00\x00\x00\x01\x00\x00\x00"
            else:
                row["tail"] = tmpl_plain
            rows.append(row)
        else:
            for k in ("type", "init", "keep", "comment"):
                if k in v:
                    tgt[k] = v[k]
            if "addr" in v:
                tgt["addr"] = v["addr"]
    data = build(rows, d0)
    if not os.path.isdir(os.path.join(project, "_bak")):
        os.makedirs(os.path.join(project, "_bak"))
    bak = os.path.join(project, "_bak", os.path.basename(p) + ".orig")
    shutil.copy2(p, bak)
    open(p, "wb").write(data)
    chk = read(p)
    return {"ok": bool(chk["count_read"] == len(rows) and not chk["error"]),
            "file": os.path.basename(p), "mode": mode, "before_bytes": len(d0), "after_bytes": len(data),
            "rows_before": r["count_read"], "rows_after": chk["count_read"],
            "names": new_names,
            "present": all(any(x["name"] == n for x in chk["rows"]) for n in new_names),
            "backup": bak, "sha256": hashlib.sha256(data).hexdigest(),
            "changed_bytes": sum(1 for a, b in zip(d0, data) if a != b) if len(d0) == len(data) else -1,
            "mtime": time.strftime("%Y-%m-%d %H:%M:%S")}


if __name__ == "__main__":
    import json, sys
    r = read(sys.argv[1])
    print(json.dumps({k: v for k, v in r.items() if k != "rows"}, ensure_ascii=False))
    for x in r["rows"]:
        print("  %-6s %-26s %-6s %-4s %-8s %s" % (x["type"], x["name"], x["init"], x["keep"], x["addr"], x["comment"]))
    print("roundtrip:", roundtrip_ok(sys.argv[1]))
