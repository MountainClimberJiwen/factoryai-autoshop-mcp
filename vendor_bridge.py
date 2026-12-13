#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""可选引擎桥：如果本地装好了上游引擎包（Ryder109/AutoshopCtrl_MCP，MIT），
就把它当作一个 stdio 子服务来调用，用于“新建工程 / 关态批量生成 / 离线读正文 / 编译”这类重活。

引擎不是本项目的依赖：没装的时候所有依赖它的工具都会返回明确的「未安装」提示，
其余工具（.ST/.gvt/.LD 读写、F7 编译、开工程等）照常可用。

引擎目录查找顺序：
1. 环境变量 AUTOSHOP_ENGINE_DIR
2. <repo>/engine
3. <repo>/vendor/AutoshopCtrl_MCP-main
"""
import asyncio, json, os, sys

_HINT = ('未检测到可选引擎包。把上游 Ryder109/AutoshopCtrl_MCP（MIT）解压到 ./engine 目录，'
         '或设置环境变量 AUTOSHOP_ENGINE_DIR 指向它，然后重试。安装脚本见 scripts/fetch_engine.ps1。')


def _engine_dir():
    env = os.environ.get('AUTOSHOP_ENGINE_DIR', '').strip()
    if env and os.path.isdir(env):
        return env
    here = os.path.dirname(os.path.abspath(__file__))
    for rel in ('engine', os.path.join('vendor', 'AutoshopCtrl_MCP-main')):
        p = os.path.join(here, rel)
        if os.path.isdir(p):
            return p
    return ''


VENDOR = _engine_dir()
EXE = os.path.join(VENDOR, 'bin', 'autoshop-mcp.exe') if VENDOR else ''
PY = sys.executable


async def _run(tool, args, timeout=180):
    if not EXE or not os.path.exists(EXE):
        raise RuntimeError(_HINT)
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=EXE, args=[], cwd=VENDOR, env=dict(os.environ))
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            if tool == '__list__':
                tl = await s.list_tools()
                return {'ok': True, 'engine': VENDOR,
                        'tools': [{'name': t.name, 'desc': (t.description or '')[:160]} for t in tl.tools]}
            res = await asyncio.wait_for(s.call_tool(tool, args or {}), timeout=timeout)
            txt = '\n'.join([getattr(c, 'text', None) or str(c) for c in res.content])
            try:
                return {'ok': True, 'tool': tool, 'result': json.loads(txt)}
            except Exception:
                return {'ok': True, 'tool': tool, 'text': txt[:8000]}


def list_tools():
    return asyncio.run(_run('__list__', {}))


def call(tool, args=None):
    if isinstance(args, str):
        args = json.loads(args) if args.strip() else {}
    return asyncio.run(_run(tool, args or {}))


def status():
    exists = bool(EXE) and os.path.exists(EXE)
    return {'engine_installed': exists, 'engine_dir': VENDOR or None,
            'hint': None if exists else _HINT}
