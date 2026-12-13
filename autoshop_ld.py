#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""AutoShop 梯形图 .LD 关态读写（明文二进制，无加密）

结构：217 B 公共头 + u16 元素数 + 元素记录… + u32 连接器数 + 连接器… + 尾部
元素记录（实测）：
 u32 key(row*100+col), u32 elemType, u16 0, u32 col, u32 row, u16 netNo,
 u32 elemId, u32 0, u32 f28(NC=1), u32 0, u32 connStart, u32 connEnd,
 u16 span, esc(text), u32 elemType, u32 rowHeight, i32 -1, u32 0, u32 9999
 [elemType==14 CLDBlock 追加] esc("0.02"), esc(block), u16 nIn, u16 nOut,
     u16 nStr(=1+2*(nIn+nOut)), 然后 nStr 条 esc（1 块名 + 实参 + 引脚标签）
连接器：u32 id, u32 headCnt, u32[] heads, u32 tailCnt, u32[] tails, u16 0
尾部：u16 0, u32 0xFF, u32 nextConn, u32 netCnt, u16[] netRows,
      u32 rungCnt, u16[] rungRows, u32 elemCnt, (u32 id, u32 0xFFFFFFFF)[]

策略：每条记录只解析到边界并保留原始字节切片，read→build 必逐字节一致。
"""
import struct

HEAD = 217


def _esc(d, i):
    n = d[i]
    if n == 0xFF:
        ln = struct.unpack("<H", d[i + 1:i + 3])[0]
        return d[i + 3:i + 3 + ln], i + 3 + ln
    return d[i + 1:i + 1 + n], i + 1 + n


def _txt(b):
    for enc in ("utf-8", "gbk"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("utf-8", "replace")


def read(path):
    d = open(path, "rb").read()
    i = HEAD
    try:
        n_el = struct.unpack("<H", d[i:i + 2])[0]
        i += 2
        els, err = [], None
        for _ in range(n_el):
            st = i
            key, et = struct.unpack("<II", d[i:i + 8])
            i += 8
            i += 2                                    # u16
            col, row = struct.unpack("<II", d[i:i + 8])
            i += 8
            net = struct.unpack("<H", d[i:i + 2])[0]
            i += 2
            eid = struct.unpack("<I", d[i:i + 4])[0]
            i += 4
            i += 4                                    # u32 0
            f28 = struct.unpack("<I", d[i:i + 4])[0]
            i += 4
            i += 4                                    # u32 0
            cstart, cend = struct.unpack("<II", d[i:i + 8])
            i += 8
            span = struct.unpack("<H", d[i:i + 2])[0]
            i += 2
            t, i = _esc(d, i)
            i += 4 + 4 + 4 + 4 + 4                    # elemType,rowH,-1,0,9999
            block = None
            if et == 14:
                ver, i = _esc(d, i)
                blk, i = _esc(d, i)
                n_in, n_out, n_str = struct.unpack("<HHH", d[i:i + 6])
                i += 6
                params = []
                for _k in range(n_str):
                    s, i = _esc(d, i)
                    params.append(_txt(s))
                block = {"name": _txt(blk), "ver": _txt(ver), "nIn": n_in, "nOut": n_out,
                         "params": params[:1 + n_in + n_out], "pins": params[1 + n_in + n_out:]}
            els.append({"key": key, "elemType": et, "col": col, "row": row, "net": net,
                        "elemId": eid, "f28": f28, "connStart": cstart, "connEnd": cend,
                        "span": span, "text": _txt(t), "block": block, "raw": d[st:i]})
        n_conn = struct.unpack("<I", d[i:i + 4])[0]
        i += 4
        conns = []
        for _ in range(n_conn):
            st = i
            cid, hn = struct.unpack("<II", d[i:i + 8])
            i += 8
            heads = list(struct.unpack("<%dI" % hn, d[i:i + 4 * hn])) if hn else []
            i += 4 * hn
            tn = struct.unpack("<I", d[i:i + 4])[0]
            i += 4
            tails = list(struct.unpack("<%dI" % tn, d[i:i + 4 * tn])) if tn else []
            i += 4 * tn
            i += 2
            conns.append({"id": cid, "heads": heads, "tails": tails, "raw": d[st:i]})
    except Exception as ex:
        return {"path": path, "error": "%s @%d" % (ex, i), "elements": [], "conns": []}
    try:
        tail_start = i
        i += 2
        magic = struct.unpack("<I", d[i:i + 4])[0]
        i += 4
        next_conn = struct.unpack("<I", d[i:i + 4])[0]
        i += 4
        net_cnt = struct.unpack("<I", d[i:i + 4])[0]
        i += 4
        net_rows = list(struct.unpack("<%dH" % net_cnt, d[i:i + 2 * net_cnt])) if net_cnt else []
        i += 2 * net_cnt
        rung_cnt = struct.unpack("<I", d[i:i + 4])[0]
        i += 4
        rung_rows = list(struct.unpack("<%dH" % rung_cnt, d[i:i + 2 * rung_cnt])) if rung_cnt else []
        i += 2 * rung_cnt
        el_cnt2 = struct.unpack("<I", d[i:i + 4])[0]
        i += 4
        ids = list(struct.unpack("<%dI" % el_cnt2, d[i:i + 4 * el_cnt2])) if el_cnt2 else []
        i += 4 * el_cnt2
        rest = list(struct.unpack("<%dI" % el_cnt2, d[i:i + 4 * el_cnt2])) if el_cnt2 else []
        i += 4 * el_cnt2
        tail = {"magic": magic, "nextConn": next_conn, "netRows": net_rows, "rungRows": rung_rows,
                "elemCnt": el_cnt2, "ids": ids, "tail_bytes": d[tail_start:]}
    except Exception as ex:
        return {"path": path, "error": "尾部 %s @%d" % (ex, i), "elements": els, "conns": conns}
    return {"path": path, "bytes": len(d), "header": d[:HEAD], "n_el": n_el, "elements": els,
            "n_conn": n_conn, "conns": conns, "tail": tail, "error": None,
            "trailing": len(d) - len(tail["tail_bytes"]) - 0 and len(d) - i}


def build(r):
    out = bytearray(r["header"])
    out += struct.pack("<H", len(r["elements"]))
    for e in r["elements"]:
        out += e["raw"]
    out += struct.pack("<I", len(r["conns"]))
    for c in r["conns"]:
        out += c["raw"]
    out += r["tail"]["tail_bytes"]
    return bytes(out)


def _sane(r):
    """校验解析是否可信：元素数等于头部声明数，且每条记录末尾带 9999 标记。"""
    if r.get("error") or not r["elements"]:
        return False
    if len(r["elements"]) != r["n_el"]:
        return False
    for e in r["elements"]:
        if b"\x0f\x27\x00\x00" not in e["raw"][-40:]:
            return False
    return True


def list_blocks(project):
    import glob, os
    out = []
    for p in sorted(glob.glob(os.path.join(project, "*.LD"))):
        r = read(p)
        out.append({"file": os.path.basename(p), "elements": len(r["elements"]),
                    "parsable": _sane(r), "notes": []})
    return {"ok": True, "project": project, "blocks": out, "count": len(out)}


def read_block(project, block):
    import os
    p = os.path.join(project, block if block.lower().endswith(".ld") else block + ".LD")
    if not os.path.exists(p):
        return {"ok": False, "error": "找不到 %s" % p}
    r = read(p)
    if not _sane(r):
        bad = next((k for k, e in enumerate(r["elements"]) if b"\x0f\x27\x00\x00" not in e["raw"][-40:]), None)
        typ = r["elements"][bad]["elemType"] if bad is not None and bad < len(r["elements"]) else "?"
        return {"ok": False, "file": os.path.basename(p),
                "error": "解析在元素 #%s（elemType=%s）处漂移：该类型带附加段，当前只覆盖 0/1/2/3/5/6/9/10/11/12/13 这几种"
                         % (bad, typ),
                "partial": [{"net": e["net"], "row": e["row"], "col": e["col"],
                             "type": e["elemType"], "text": e["text"][:60]} for e in r["elements"][:40]]}
    rows = []
    for e in r["elements"]:
        t = {0: "LD", 1: "LDI", 2: "LDP", 3: "LDF", 5: "应用", 6: "OUT", 9: "INV", 10: "比较",
             11: "//", 12: "MEP", 13: "MEF", 14: "块", 17: "EXECUTE", 18: "ILD", 19: "ILDI",
             22: "IOUT"}.get(e["elemType"], str(e["elemType"]))
        rows.append({"net": e["net"], "row": e["row"], "col": e["col"], "kind": t,
                     "text": e["text"], "block": (e["block"] or {}).get("name", "")})
    return {"ok": True, "file": os.path.basename(p), "bytes": r["bytes"],
            "elements": len(r["elements"]), "connectors": len(r["conns"]),
            "nets": r["tail"]["netRows"], "rows": rows,
            "roundtrip_ok": build(r) == open(p, "rb").read()}

    import json, sys
    r = read(sys.argv[1])
    print(json.dumps({k: v for k, v in r.items() if k not in ("elements", "header", "conns", "tail")},
                     ensure_ascii=False))
    for e in r["elements"]:
        print("  net%-2d r%-2d c%-2d t%-2d %-14s %s" % (e["net"], e["row"], e["col"], e["elemType"],
                                                       e["text"][:14], (e["block"] or {}).get("name", "")))
    print("conns", [(c["id"], c["heads"], c["tails"]) for c in r["conns"]][:6], "…共", len(r["conns"]))
    print("tail", {k: v for k, v in r["tail"].items() if k != "tail_bytes"})
    print("roundtrip", build(r) == open(sys.argv[1], "rb").read())
