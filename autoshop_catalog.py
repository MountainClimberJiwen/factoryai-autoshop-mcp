"""AutoShop 本机资源目录（零幻觉）：机型清单 / 指令库 / 软元件范围 / 系统数据类型 / GL20 模块。

数据全部来自用户本机安装的 AutoShop，不联网、不内置副本：
  device\\<机型>.dll   内嵌 <HARDWAREDEF> 与 <INSTRUCTION_DESC> 两段 XML（GB18030）
  xml\\SysDataTypeDef.xml   标准类型 + 系统数据类型成员
  xml\\SysVarDef.xml        系统变量结构（_SYS_*）
  sys\\localModule.xml      GL20 扩展模块目录
"""

import os
import re
import xml.etree.ElementTree as ET

DEFAULT_ENGINE_DIRS = [
    r'D:\Inovance Control\AutoShop',
    r'C:\Inovance Control\AutoShop',
]
_CACHE = {}


def engine_dir() -> str:
    for p in (os.environ.get('AUTOSHOP_ENGINE_DIR'), os.environ.get('AUTOSHOP_DIR')):
        if p and os.path.isdir(p):
            return p
    exe = os.environ.get('AUTOSHOP_EXE')
    if exe and os.path.isdir(os.path.dirname(exe)):
        return os.path.dirname(exe)
    for p in DEFAULT_ENGINE_DIRS:
        if os.path.isdir(p):
            return p
    # 兜底：扫盘符根目录下常见路径
    for drive in 'CDEFG':
        p = drive + r':\Inovance Control\AutoShop'
        if os.path.isdir(p):
            return p
    return ''


def _gb(data: bytes) -> str:
    return data.decode('gb18030', errors='replace')


def _device_dir(base: str) -> str:
    return os.path.join(base, 'device')


def _embedded_xml(raw: bytes, tag: str):
    start = raw.find(b'<' + tag.encode())
    if start < 0:
        return None
    end = raw.find(b'</' + tag.encode() + b'>', start)
    if end < 0:
        return None
    return _gb(raw[start:end + len(tag) + 3])


_ENT = re.compile(r'&(?:[A-Za-z][A-Za-z0-9]*|#\d+|#x[0-9A-Fa-f]+);')


def _parse_xml(text: str, wrap_tag: str = 'ROOT'):
    """厂商 XML 常有非法实体/裸 & /未闭合节，先清洗再 ElementTree；失败返回 None。"""
    s = re.sub(r'^.*?<', '<', text.lstrip('\ufeff\xef\xbb\xbf').strip(), count=1, flags=re.S)
    s = re.sub(r'<\?xml[^>]*\?>', '', s)
    s = _ENT.sub(' ', s).replace('&', ' and ')
    try:
        return ET.fromstring(s)
    except ET.ParseError:
        pass
    try:
        return ET.fromstring('<%s>%s</%s>' % (wrap_tag, s, wrap_tag))
    except ET.ParseError:
        return None


def models(base: str = None) -> dict:
    base = base or engine_dir()
    if not base:
        return {'ok': False, 'error': 'AutoShop engine dir not found (set AUTOSHOP_ENGINE_DIR)'}
    d = _device_dir(base)
    if not os.path.isdir(d):
        return {'ok': False, 'error': 'device dir missing: %s' % d}
    out = []
    for f in sorted(os.listdir(d)):
        if not f.lower().endswith('.dll'):
            continue
        p = os.path.join(d, f)
        stem = f[:-4]
        raw = open(p, 'rb').read(40000)
        m = re.search(rb'<ModuleName>(.*?)</ModuleName>', raw)
        out.append({'file': f, 'model': _gb(m.group(1)).strip() if m else stem,
                    'bytes': os.path.getsize(p)})
    return {'ok': True, 'count': len(out), 'models': out, 'engine_dir': base}


def _instruction_block(base: str, model: str) -> str:
    d = _device_dir(base)
    p = os.path.join(d, model if model.lower().endswith('.dll') else model + '.dll')
    if not os.path.isfile(p):
        cands = [f for f in os.listdir(d) if f.lower().startswith(model.lower())]
        if not cands:
            raise FileNotFoundError('model dll not found: %s in %s' % (model, d))
        p = os.path.join(d, cands[0])
    key = ('ins', p, os.path.getmtime(p))
    if key not in _CACHE:
        raw = open(p, 'rb').read()
        _CACHE[key] = (_embedded_xml(raw, 'INSTRUCTION_DESC'), _embedded_xml(raw, 'HARDWAREDEF'), raw)
    return _CACHE[key]


def instructions(model: str, query: str = '', limit: int = 30, base: str = None) -> dict:
    base = base or engine_dir()
    if not base:
        return {'ok': False, 'error': 'AutoShop engine dir not found'}
    try:
        ins_xml, hw_xml, raw = _instruction_block(base, model)
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}
    if not ins_xml:
        return {'ok': False, 'error': 'INSTRUCTION_DESC block not found in model dll'}

    items = []
    root = _parse_xml(ins_xml)
    if root is not None:
        holders = list(root.iter('INSTRUCTION')) or [root]
        for h in holders:
            for el in h:
                ops = []
                for op in el.findall('operand'):
                    ops.append({'name': (op.findtext('name') or '').strip(),
                                'desc': (op.findtext('desc') or '').strip(),
                                'data_type': (op.findtext('data_type') or '').strip(),
                                'io_type': (op.findtext('io_type') or '').strip()})
                items.append({'mnemonic': el.tag, 'desc': (el.findtext('desc') or '').strip(),
                              'operands': ops})
    if not items:  # 兜底：逐节正则
        for m in re.finditer(r'<([A-Za-z_][A-Za-z0-9_]*)\s*>(.*?)</\1>', ins_xml, re.S):
            body = m.group(2)
            d = re.search(r'<desc>(.*?)</desc>', body, re.S)
            items.append({'mnemonic': m.group(1),
                          'desc': (d.group(1).strip() if d else ''),
                          'operands': [{'name': x} for x in re.findall(r'<operand[^>]*>\s*<name>(.*?)</name>', body, re.S)]})

    # 运动控制指令：厂商把 MC_* 放在独立资源段，按名字直接扫二进制
    mc = sorted({m.upper() for m in re.findall(r'MC_[A-Za-z]+', _gb(raw))})

    q = (query or '').strip().upper()
    if q:
        hit = [i for i in items if q in i['mnemonic'].upper() or q in i['desc'].upper()]
        mc_hit = [m for m in mc if q in m.upper()]
    else:
        hit, mc_hit = items, mc

    return {'ok': True, 'model': model, 'total': len(items),
            'matched': len(hit), 'instructions': hit[:limit],
            'motion_matched': len(mc_hit), 'motion_instructions': mc_hit[:limit],
            'note': 'mnemonic/desc/operands 均来自本机机型 DLL 内嵌 XML'}


def hardware(model: str, base: str = None) -> dict:
    base = base or engine_dir()
    try:
        _, hw_xml, _ = _instruction_block(base, model)
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)}
    if not hw_xml:
        return {'ok': False, 'error': 'HARDWAREDEF block not found'}
    flat = {}
    root = _parse_xml(hw_xml)
    if root is not None:
        for el in root.iter():
            txt = (el.text or '').strip()
            if el.tag not in flat and txt and len(el) == 0:
                flat[el.tag] = txt
    return {'ok': True, 'model': model, 'fields': flat,
            'field_count': len(flat), 'source': 'HARDWAREDEF@model dll'}


def types(base: str = None) -> dict:
    base = base or engine_dir()
    p = os.path.join(base, 'xml', 'SysDataTypeDef.xml')
    if not os.path.isfile(p):
        return {'ok': False, 'error': 'SysDataTypeDef.xml missing: %s' % p}
    root = _parse_xml(_gb(open(p, 'rb').read()), 'ROOT')
    if root is None:
        return {'ok': False, 'error': 'SysDataTypeDef.xml unparsable'}
    module = (root.findtext('.//ModuleName') or '').strip()
    std = []
    std_node = root.find('.//StdDataType')
    if std_node is not None:
        for t in std_node:
            std.append({'type': t.tag, 'type_code': (t.findtext('TypeCode') or '').strip(),
                        'bits': (t.findtext('TypeBit') or '').strip()})
    sys_types = []
    sys_node = root.find('.//SysDataType')
    if sys_node is not None:
        for t in sys_node:
            members = [c.tag for c in t]
            sys_types.append({'type': t.tag, 'member_count': len(members), 'members': members[:40],
                              'desc': (t.findtext('desc') or '').strip()})
    return {'ok': True, 'module': module, 'std_types': std,
            'sys_types': sys_types, 'sys_type_count': len(sys_types)}


def sysvars(base: str = None) -> dict:
    base = base or engine_dir()
    p = os.path.join(base, 'xml', 'SysVarDef.xml')
    if not os.path.isfile(p):
        return {'ok': False, 'error': 'SysVarDef.xml missing: %s' % p}
    root = _parse_xml(_gb(open(p, 'rb').read()), 'ROOT')
    if root is None:
        return {'ok': False, 'error': 'SysVarDef.xml unparsable'}
    groups = []
    container = root.find('.//SysVarDef')
    if container is None:
        container = root
    for g in container:
        if g.tag == 'ModuleName':
            continue
        fields = []
        for f in g.findall('_DevInfo') + [c for c in g if c.tag not in ('_DevInfo',)]:
            dt = (f.findtext('DataType') or '').strip()
            off = (f.findtext('Offset') or '').strip()
            if dt or off:
                fields.append({'tag': f.tag, 'type': dt, 'offset': off})
        groups.append({'group': g.tag, 'field_count': len(fields), 'fields': fields[:30]})
    return {'ok': True, 'module': (container.findtext('.//ModuleName') or (root.findtext('.//ModuleName') or '')).strip(),
            'groups': groups, 'group_count': len(groups)}


def modules(base: str = None) -> dict:
    base = base or engine_dir()
    p = os.path.join(base, 'sys', 'localModule.xml')
    if not os.path.isfile(p):
        return {'ok': False, 'error': 'localModule.xml missing: %s' % p}
    root = _parse_xml(_gb(open(p, 'rb').read()), 'ROOT')
    if root is None:
        return {'ok': False, 'error': 'localModule.xml unparsable'}
    out = []
    for item in root.iter('Item'):
        out.append({'name': item.get('name', ''), 'id': item.get('id', ''),
                    'power': item.get('power', ''),
                    'channel_count': item.get('ChannelCount', ''),
                    'module_base_type': item.get('ModuleBaseType', ''),
                    'eds': item.get('eds', '')})
    return {'ok': True, 'count': len(out), 'modules': out}


if __name__ == '__main__':
    import json
    b = engine_dir()
    print(json.dumps({'engine_dir': b, 'models': len(models(b).get('models', []))}, ensure_ascii=False))
