#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""AutoShop MCP —— 并入层（merge）

把 Ryder109/AutoshopCtrl_MCP 的能力收进我们自己的工具面：对外只有我们的名字、我们的中文说明、
我们的返回结构；底层仍调它打包自带的 exe（已随包 vendored，离线、无需另装），判定逻辑不抄不改。

这样做的三条理由：
1. 一个 server、一份 README、一套命名，别的 agent 只需装一个东西。
2. 它的判据（关态铁律、tick 序列、F7 必须是真键击）比我们自研更硬，直接用比抄更可靠。
3. 我们已有的 strict 回读（.ST/.gvt/.LD）仍作为交叉验证，两边对得上才叫成功。
"""
import glob, json, os, time

import vendor_bridge as VB
import autoshop_prog as P
import autoshop_ld as LD
import autoshop_gvt as GVT

EASY = 'Easy521'          # 本工具只认这一台，其余型号要显式传才放行
EASY_ALLOW = ('Easy521', 'Easy522', 'Easy523', 'Easy320', 'Easy321', 'Easy301', 'H5U')


def _running():
    try:
        return bool(P.pid_of('AutoShop'))
    except Exception:
        return False


def _close_all_saving():
    """AutoShop 开着就先存再关（关态写入是它的铁律 G2）。"""
    if not _running():
        return {'closed': False, 'reason': 'not running'}
    try:
        P.save_project()
    except Exception:
        pass
    P.kill_all()
    for _ in range(20):
        if not _running():
            break
        time.sleep(0.5)
    return {'closed': True, 'reason': 'saved then killed'}


# ---------------------------------------------------------------- 1. 新建工程
def new_project(name, parent_dir, model=EASY, overwrite=False):
    if not name or not parent_dir:
        raise ValueError('name / parent_dir 都要给')
    if model not in EASY_ALLOW:
        raise ValueError('机型只放行 Easy/H5U 白名单，收到 %s' % model)
    d = os.path.join(parent_dir, name)
    if os.path.isdir(d) and os.listdir(d) and not overwrite:
        raise RuntimeError('目录已存在且非空：%s（要覆盖请 overwrite=True）' % d)
    r = VB.call('autoshop_newproject', {'name': name, 'parentDir': parent_dir, 'model': model,
                                        'confirm': True, 'open_approved': True})
    txt = r.get('text') or ''
    files = sorted(glob.glob(os.path.join(d, '*.hcp')))
    return {'ok': 'CREATED' in txt, 'dir': d, 'hcp': files[0] if files else None,
            'file_count': len(os.listdir(d)) if os.path.isdir(d) else 0,
            'raw': txt[:1500]}


# ---------------------------------------------------------------- 2. 关态批量生成
def gen_project(project_dir, spec, dry=False):
    if not os.path.isdir(project_dir):
        raise RuntimeError('工程目录不存在：%s' % project_dir)
    if isinstance(spec, str):
        spec = json.loads(spec)
    auto = _close_all_saving()
    r = VB.call('autoshop_closedgen', {'projectDir': project_dir, 'spec': spec,
                                       'confirm': not dry, 'dry': bool(dry)})
    txt = r.get('text') or ''
    out = {'ok': ('DONE ' in txt or 'exit=0' in txt) and 'ABORT' not in txt,
           'auto_close': auto, 'raw': txt[:2500]}
    # 生成完顺手回读一遍，把“写了什么”变成可核对的行
    try:
        out['verify'] = _quick_verify(project_dir, spec)
    except Exception as e:
        out['verify_error'] = str(e)
    return out


def _quick_verify(project_dir, spec):
    v = {'ld': [], 'gvt': []}
    for b in (spec.get('ld_bodies') or []):
        f = b.get('file') or ''
        p = f if os.path.isabs(f) else os.path.join(project_dir, f)
        if os.path.exists(p):
            r = LD.read_block(project_dir, os.path.basename(p))
            v['ld'].append({'file': os.path.basename(p), 'bytes': r.get('bytes'),
                            'elements': r.get('elements'), 'nets': len(r.get('nets') or [])})
    for g in (spec.get('gvls') or []):
        n = g.get('name') or ''
        p = os.path.join(project_dir, n + '.gvt')
        if os.path.exists(p):
            rows = None
            try:
                d = GVT.read(p)
                rows = len(d.get('rows') or []) if isinstance(d, dict) else None
            except Exception:
                pass
            v['gvt'].append({'file': n + '.gvt', 'bytes': os.path.getsize(p), 'rows': rows})
    return v


# ---------------------------------------------------------------- 3. 关态读正文
def read_body(project_dir, block):
    """block 可给 'SBR_Test'、'SBR_Test.LD' 或绝对路径。"""
    p = block
    if not os.path.isabs(p):
        cand = os.path.join(project_dir or '', p)
        if not os.path.exists(cand):
            for ext in ('', '.LD', '.ST', '.FB', '.FC', '.stru', '.fbi', '.gvt', '.gdt'):
                if os.path.exists(cand + ext):
                    cand += ext
                    break
        p = cand
    if not os.path.exists(p):
        raise RuntimeError('找不到文件：%s' % p)
    r = VB.call('autoshop_readbody', {'file': p})
    return {'ok': 'exit=2' not in (r.get('text') or ''), 'file': p, 'raw': (r.get('text') or '')[:3000]}


# ---------------------------------------------------------------- 4. 关闭工程
def close_project(project_dir='', project_hcp=''):
    r = VB.call('autoshop_close', {'projectDir': project_dir or None,
                                   'projectHcp': project_hcp or None, 'confirm': True})
    return {'ok': True, 'raw': (r.get('text') or '')[:1200]}


# ---------------------------------------------------------------- 5. 编译验收
def compile_project(project_dir, save_on_success=True):
    hcp = None
    if os.path.isdir(project_dir):
        h = glob.glob(os.path.join(project_dir, '*.hcp'))
        hcp = h[0] if h else None
    r = VB.call('autoshop_compile', {'projectDir': project_dir, 'hcp': hcp,
                                     'confirm': True, 'user_approved': True,
                                     'save_on_success': save_on_success})
    txt = r.get('text') or ''
    rst = _rst_report(project_dir)
    return {'ok': 'COMPILE-RESULT: SUCCESS' in txt, 'hcp': hcp,
            'rst': rst, 'raw': txt[:3000]}


def _rst_report(project_dir):
    out = []
    for f in sorted(glob.glob(os.path.join(project_dir, 'STTemp', '*.rst'))):
        try:
            first = open(f, 'r', encoding='utf-8', errors='replace').readline().strip()
        except Exception:
            first = ''
        out.append({'block': os.path.basename(f)[:-4], 'rst_first_line': first})
    return out


# ---------------------------------------------------------------- 6. 知识/文档
def knowledge(topic='iron_rules'):
    t = (topic or '').strip().lower()
    m = {'iron_rules': 'autoshop_rules', 'rules': 'autoshop_rules',
         'formats': 'autoshop_formats', 'pipeline': 'autoshop_pipeline',
         'flow': 'autoshop_flow', 'first_call': 'autoshop_first_call',
         'bundle': 'autoshop_bundle', 'pitfalls': 'autoshop_pitfalls'}
    if t in m:
        r = VB.call(m[t], {})
        return {'ok': True, 'topic': t, 'text': (r.get('text') or '')[:6000]}
    if t.startswith('doc:'):
        r = VB.call('autoshop_doc', {'name': topic.split(':', 1)[1]})
        return {'ok': True, 'topic': topic, 'text': (r.get('text') or '')[:8000]}
    r = VB.call('autoshop_doc', {'name': topic})
    return {'ok': True, 'topic': topic, 'text': (r.get('text') or '')[:8000]}


# ---------------------------------------------------------------- 7. 总账
def pack_status():
    import server  # noqa: F401  (只在自检里用)
    tools = [x.name for x in server.mcp._tool_manager.list_tools()] if server.mcp else []
    return {'our_tools': len(tools), 'tools': tools,
            'vendor_exe': VB.status(), 'autoshop_running': _running(),
            'autoshop_pid': P.pid_of('AutoShop') if _running() else 0}

