"""AutoShop .hcpp 单文件工程容器：打包 / 解包 / 工作区解析。

格式（实测 AutoShop V4.12）：
  header 0x24: 'PPCH' | u16 ver | u32 uncompSize | u32 compSize | ... | u32 fileCount @0x20
  body  : zlib 压缩的条目流，条目 = u32 recLen | u32 nameLen | name(GBK/UTF8) | u32 dataLen | data
  tail  : u32 crc32(压缩体) —— 仅 ver>=0x0300

ver 0x0200 名字按 GBK 编码、无尾 CRC；ver 0x0300 名字 UTF-8、带尾 CRC 与 1 个 4 字节尾部 0。

本模块只用 Python 标准库，不依赖厂商二进制。
"""

import os
import struct
import zlib

MAGIC = b'PPCH'
VER_200 = 0x0200
VER_300 = 0x0300
HDR_LEN = 0x24


def crc32_ieee(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def _name_enc(version: int) -> str:
    return 'utf-8' if version >= VER_300 else 'gbk'


def info(hcpp_path: str) -> dict:
    """只读容器头，不落盘。"""
    raw = open(hcpp_path, 'rb').read()
    if len(raw) < HDR_LEN or raw[:4] != MAGIC:
        return {'ok': False, 'error': 'not a PPCH container (magic mismatch)'}
    version, uncomp_sz, comp_sz = struct.unpack_from('<HII', raw, 4)
    file_count = struct.unpack_from('<I', raw, 0x20)[0]
    comp = raw[HDR_LEN:HDR_LEN + comp_sz]
    crc_calc = crc32_ieee(comp)
    crc_stored = None
    if HDR_LEN + comp_sz + 4 <= len(raw):
        crc_stored = struct.unpack_from('<I', raw, HDR_LEN + comp_sz)[0]
    return {'ok': True, 'hcpp': os.path.abspath(hcpp_path), 'file_bytes': len(raw),
            'version': '0x%04X' % version, 'declared_entries': file_count,
            'uncompressed_bytes': uncomp_sz, 'compressed_bytes': comp_sz,
            'crc32': '0x%08X' % crc_calc,
            'crc_stored': '0x%08X' % crc_stored if crc_stored is not None else None,
            'crc_match': (crc_stored == crc_calc) if crc_stored is not None else None,
            'trailing_bytes': len(raw) - HDR_LEN - comp_sz}


def entry_order(hcpp_path: str) -> list:
    """按容器内记录顺序返回条目名（AutoShop 打包时用的就是工程登记顺序）。"""
    raw = open(hcpp_path, 'rb').read()
    if len(raw) < HDR_LEN or raw[:4] != MAGIC:
        return []
    version, _uncomp, comp_sz = struct.unpack_from('<HII', raw, 4)
    file_count = struct.unpack_from('<I', raw, 0x20)[0]
    dec = zlib.decompress(raw[HDR_LEN:HDR_LEN + comp_sz])
    enc = _name_enc(version)
    names, pos = [], 0
    for _ in range(file_count):
        rec_len, name_len = struct.unpack_from('<II', dec, pos)
        nm = _decode(dec[pos + 8:pos + 8 + name_len], enc).replace('/', '\\').lstrip('\\')
        names.append(nm)
        pos += rec_len
    return names


def _decode(data: bytes, enc: str) -> str:
    try:
        return data.decode(enc)
    except UnicodeDecodeError:
        return data.decode('gb18030', errors='replace')


def unpack(hcpp_path: str, out_dir: str) -> dict:
    """解包 .hcpp 到 out_dir，返回条目清单与主 .hcp 路径。"""
    raw = open(hcpp_path, 'rb').read()
    if len(raw) < HDR_LEN or raw[:4] != MAGIC:
        return {'ok': False, 'error': 'not a PPCH container (magic mismatch)'}
    version, uncomp_sz, comp_sz = struct.unpack_from('<HII', raw, 4)
    file_count = struct.unpack_from('<I', raw, 0x20)[0]
    if HDR_LEN + comp_sz > len(raw):
        return {'ok': False, 'error': 'truncated container'}

    comp = raw[HDR_LEN:HDR_LEN + comp_sz]
    crc_calc = crc32_ieee(comp)
    crc_ok = None
    if version >= VER_300 and HDR_LEN + comp_sz + 4 <= len(raw):
        crc_expect = struct.unpack_from('<I', raw, HDR_LEN + comp_sz)[0]
        crc_ok = (crc_expect == crc_calc)
        if not crc_ok:
            return {'ok': False,
                    'error': 'CRC32 mismatch: expect 0x%08X got 0x%08X' % (crc_expect, crc_calc)}
    try:
        dec = zlib.decompress(comp)
    except zlib.error as e:
        return {'ok': False, 'error': 'zlib: %s' % e}

    enc = _name_enc(version)
    os.makedirs(out_dir, exist_ok=True)
    root = os.path.abspath(out_dir)
    entries, pos, main_hcp, skipped = [], 0, None, []

    for i in range(file_count):
        if pos + 8 > len(dec):
            skipped.append('entry#%d out of range' % i)
            break
        rec_len, name_len = struct.unpack_from('<II', dec, pos)
        if pos + 12 + name_len > len(dec):
            skipped.append('entry#%d name truncated' % i)
            break
        name = _decode(dec[pos + 8:pos + 8 + name_len], enc).replace('/', '\\').lstrip('\\')
        data_off = pos + 8 + name_len
        if data_off + 4 > len(dec):
            skipped.append('entry#%d dataLen truncated' % i)
            break
        data_len = struct.unpack_from('<I', dec, data_off)[0]
        body_off = data_off + 4
        if body_off + data_len > len(dec):
            skipped.append('entry#%d payload truncated' % i)
            break
        target = os.path.abspath(os.path.join(root, name))
        if not target.startswith(root + os.sep):
            return {'ok': False, 'error': 'unsafe path in archive: %s' % name}
        os.makedirs(os.path.dirname(target), exist_ok=True)
        open(target, 'wb').write(dec[body_off:body_off + data_len])
        if main_hcp is None and name.lower().endswith('.hcp'):
            main_hcp = target
        entries.append({'path': name, 'size': data_len})
        natural = 12 + name_len + data_len
        pos += rec_len if (rec_len >= natural and pos + rec_len <= len(dec)) else natural

    return {'ok': True, 'version': '0x%04X' % version, 'entries': entries,
            'entry_count': len(entries), 'declared_count': file_count,
            'crc32': '0x%08X' % crc_calc, 'crc_verified': crc_ok,
            'main_hcp': main_hcp, 'out_dir': root,
            'skipped': skipped}


_PACK_SKIP_EXT = ('.hcpp', '.hcp.xml', '.boot.xml', '.tmp')


def pack(project_dir: str, out_hcpp: str, version: int = VER_300,
         order_from: str = None) -> dict:
    """把工程目录打成 .hcpp。

    AutoShop 自己打包时只放「工程登记的文件」，并严格按主 .hcp 里 <file> 登记的顺序写条目
    （实测 ASMCP_P2：54 条目、首条 .hcp 后紧跟 MAIN.ST）。按目录全量打包会被 AutoShop
    拒绝打开（"工程打不开"）。因此 order_from 传一个 AutoShop 亲生的 .hcpp 时，按它的
    条目名与顺序打包；未传时退回「.hcp 首位 + 文件名排序」的兼容行为。
    """
    root = os.path.abspath(project_dir)
    if not os.path.isdir(root):
        return {'ok': False, 'error': 'project dir not found: %s' % root}
    files = [f for f in os.listdir(root)
             if os.path.isfile(os.path.join(root, f))
             and not f.lower().endswith(_PACK_SKIP_EXT)]
    if order_from:
        names = entry_order(order_from)
        ordered = [n for n in names if os.path.isfile(os.path.join(root, n))]
        missing = [n for n in names if n not in ordered]
        if ordered:
            files = ordered  # 严格照 AutoShop：只放登记文件，多余文件不入包
    else:
        missing = []
        files.sort(key=lambda f: (0 if f.lower().endswith('.hcp') else 1, f.lower()))
    if not files:
        return {'ok': False, 'error': 'no files to pack'}

    enc = _name_enc(version)
    buf = bytearray()
    for f in files:
        name = f.replace('/', '\\').encode(enc)
        data = open(os.path.join(root, f), 'rb').read()
        buf += struct.pack('<II', 12 + len(name) + len(data), len(name))
        buf += name
        buf += struct.pack('<I', len(data)) + data
    if version >= VER_300:
        buf += b'\x00\x00\x00\x00'

    comp = zlib.compress(bytes(buf), 6)
    crc = crc32_ieee(comp)
    out = bytearray(HDR_LEN + len(comp) + (4 if version >= VER_300 else 0))
    out[0:4] = MAGIC
    struct.pack_into('<HII', out, 4, version, len(buf), len(comp))
    if version == VER_200:
        out[0x1D] = 1
        out[0x1E] = 1
    struct.pack_into('<I', out, 0x20, len(files))
    out[HDR_LEN:HDR_LEN + len(comp)] = comp
    if version >= VER_300:
        struct.pack_into('<I', out, HDR_LEN + len(comp), crc)

    parent = os.path.dirname(os.path.abspath(out_hcpp))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = out_hcpp + '.tmp'
    open(tmp, 'wb').write(bytes(out))
    os.replace(tmp, out_hcpp)

    return {'ok': True, 'hcpp': os.path.abspath(out_hcpp), 'bytes': len(out),
            'entry_count': len(files), 'version': '0x%04X' % version,
            'crc32': '0x%08X' % crc, 'entries': files,
            'order_from': order_from, 'missing': missing}


def resolve_workspace(path: str, create: bool = False, auto_pack: bool = False) -> dict:
    """给定 .hcpp / .hcp / 目录，返回可编辑工作区（.hcpp 自动解到 <stem>_project）。"""
    full = os.path.abspath(os.path.expanduser(path))
    ext = os.path.splitext(full)[1].lower()

    if ext == '.hcpp':
        parent = os.path.dirname(full)
        stem = os.path.splitext(os.path.basename(full))[0]
        work = os.path.join(parent, stem + '_project')
        if create:
            if os.path.isdir(work):
                import shutil
                shutil.rmtree(work)
            os.makedirs(work, exist_ok=True)
            return {'ok': True, 'hcp_path': os.path.join(work, stem + '.hcp'),
                    'project_dir': work, 'project_name': stem,
                    'source_hcpp': full, 'auto_pack': auto_pack}
        hcp = None
        if os.path.isdir(work):
            for f in os.listdir(work):
                if f.lower().endswith('.hcp'):
                    hcp = os.path.join(work, f)
                    break
        need = hcp is None
        if not need and os.path.exists(full):
            need = os.path.getmtime(full) > os.path.getmtime(hcp) + 1
        if need:
            if not os.path.exists(full):
                return {'ok': False, 'error': 'file not found: %s' % full}
            import shutil
            if os.path.isdir(work):
                shutil.rmtree(work)
            r = unpack(full, work)
            if not r.get('ok'):
                return r
            hcp = r.get('main_hcp') or os.path.join(work, stem + '.hcp')
        return {'ok': True, 'hcp_path': hcp, 'project_dir': os.path.dirname(hcp),
                'project_name': os.path.splitext(os.path.basename(hcp))[0],
                'source_hcpp': full, 'auto_pack': auto_pack}

    if ext == '.hcp':
        d = os.path.dirname(full)
        stem = os.path.splitext(os.path.basename(full))[0]
        if create:
            os.makedirs(d, exist_ok=True)
        elif not os.path.exists(full):
            return {'ok': False, 'error': 'hcp not found: %s' % full}
        return {'ok': True, 'hcp_path': full, 'project_dir': d, 'project_name': stem,
                'source_hcpp': os.path.join(os.path.dirname(d), stem + '.hcpp') if auto_pack else None,
                'auto_pack': auto_pack}

    if os.path.isdir(full) and not create:
        for f in os.listdir(full):
            if f.lower().endswith('.hcp'):
                p = os.path.join(full, f)
                stem = os.path.splitext(f)[0]
                return {'ok': True, 'hcp_path': p, 'project_dir': full, 'project_name': stem,
                        'source_hcpp': os.path.join(os.path.dirname(full), stem + '.hcpp') if auto_pack else None,
                        'auto_pack': auto_pack}

    os.makedirs(full, exist_ok=True)
    name = os.path.basename(full.rstrip('\\/'))
    return {'ok': True, 'hcp_path': os.path.join(full, name + '.hcp'), 'project_dir': full,
            'project_name': name,
            'source_hcpp': os.path.join(os.path.dirname(full), name + '.hcpp') if auto_pack else None,
            'auto_pack': auto_pack}
