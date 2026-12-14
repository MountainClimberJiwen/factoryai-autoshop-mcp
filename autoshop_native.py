"""可选的原生无界面编译后端（32 位宿主 + 厂商编译器 DLL）。

为什么需要它：本仓库默认的编译路径是「打开 AutoShop → 真键击 F7」，必须有窗口、必须有人。
这里接一个可选后端：一个 32 位 .NET 宿主进程加载 InterfaceMgr/STCompiler/CH530Compiler，
直接跑完编译并把诊断拿回来——零窗口、零弹窗，可放进 CI。

后端来自 MIT 项目 Ryder109/AutoshopCtrl_MCP 的同源实现（inovance-autoshop-mcp），
本仓库不打包它的二进制；用户自行构建后，用环境变量指向：
  AUTOSHOP_NATIVE_WORKER = <...>\\InovanceAutoshop.Worker.exe

通信协议（实测）：每行一条，Base64(UTF-8 JSON)
  启动就绪  @@AUTOSHOP_READY@@<b64 {"ok":true,...}>
  请求      @@AUTOSHOP_REQ@@<b64 {"action":"compile_project","args":{...}}>
  响应      @@AUTOSHOP_RES@@<b64 {...}>
"""

import base64
import json
import os
import subprocess
import time

REQ = '@@AUTOSHOP_REQ@@'
RES = '@@AUTOSHOP_RES@@'
READY = '@@AUTOSHOP_READY@@'


def worker_path() -> str:
    for k in ('AUTOSHOP_NATIVE_WORKER', 'INOVANCE_AUTOSHOP_WORKER_EXE'):
        p = os.environ.get(k)
        if p and os.path.isfile(p):
            return p
    for p in (r'D:\ref-worker\InovanceAutoshop.Worker.exe',
              os.path.join(os.environ.get('LOCALAPPDATA', ''), 'factoryai', 'worker', 'InovanceAutoshop.Worker.exe')):
        if p and os.path.isfile(p):
            return p
    return ''


class Worker:
    def __init__(self, exe: str = '', autoshop_dir: str = ''):
        self.exe = exe or worker_path()
        if not self.exe:
            raise FileNotFoundError(
                'native worker not found: set AUTOSHOP_NATIVE_WORKER to InovanceAutoshop.Worker.exe')
        self.autoshop_dir = autoshop_dir or os.environ.get('AUTOSHOP_ENGINE_DIR') or os.environ.get('AUTOSHOP_DIR') or ''
        args = [self.exe, '--parent-pid', str(os.getpid())]
        if self.autoshop_dir:
            args += ['--autoshop-dir', self.autoshop_dir]
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding='utf-8',
                                     creationflags=0x08000000 if os.name == 'nt' else 0)
        self.ready = self._read_until(READY, 60)
        if not self.ready.get('ok'):
            self.close()
            raise RuntimeError('worker init failed: %s' % self.ready.get('error'))

    def _read_until(self, marker: str, timeout: float) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            line = self.proc.stdout.readline()
            if not line:
                return {'ok': False, 'error': 'worker exited'}
            i = line.find(marker)
            if i >= 0:
                return json.loads(base64.b64decode(line[i + len(marker):].strip()))
        return {'ok': False, 'error': 'timeout waiting %s' % marker}

    def call(self, action: str, args: dict, timeout: float = 180) -> dict:
        payload = json.dumps({'action': action, 'args': args}, ensure_ascii=False)
        self.proc.stdin.write(REQ + base64.b64encode(payload.encode('utf-8')).decode() + '\n')
        self.proc.stdin.flush()
        return self._read_until(RES, timeout)

    def close(self):
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.terminate()
        except Exception:
            pass
        self.proc = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def doctor(autoshop_dir: str = '') -> dict:
    try:
        w = Worker(autoshop_dir=autoshop_dir)
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e), 'worker': worker_path()}
    try:
        return w.call('doctor', {})
    finally:
        w.close()


def compile_project(project: str, autoshop_dir: str = '', save: bool = True) -> dict:
    """零窗口编译：project 可以是 .hcp / .hcpp / 工程目录。"""
    p = os.path.abspath(os.path.expanduser(project))
    if not os.path.exists(p):
        return {'ok': False, 'error': 'project not found: %s' % p}
    try:
        w = Worker(autoshop_dir=autoshop_dir)
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e), 'worker': worker_path()}
    try:
        r = w.call('compile_project', {'projectPath': p})
        r['backend'] = 'native-worker'
        return r
    finally:
        w.close()


def inspect_project(project: str, autoshop_dir: str = '') -> dict:
    p = os.path.abspath(os.path.expanduser(project))
    if not os.path.exists(p):
        return {'ok': False, 'error': 'project not found: %s' % p}
    try:
        w = Worker(autoshop_dir=autoshop_dir)
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e), 'worker': worker_path()}
    try:
        r = w.call('inspect_project', {'projectPath': p})
        r['backend'] = 'native-worker'
        return r
    finally:
        w.close()


def write_ladder(project: str, block: str, networks, autoshop_dir: str = '',
                 kind: str = '', pack: bool = None) -> dict:
    """用指令表（IL）写一块梯形图，排版交给 AutoShop 内核，零窗口。

    networks: [{"comment": "启动保持", "il": "LD X0\nOR Y0\nAND X1\nOUT Y0"}, ...]
              也可以直接给一段 IL 字符串（整体当一块）。
    """
    p = os.path.abspath(os.path.expanduser(project))
    if not os.path.exists(p):
        return {'ok': False, 'error': 'project not found: %s' % p}
    if isinstance(networks, str):
        args = {'projectPath': p, 'pouName': block, 'ladderIl': networks}
    else:
        args = {'projectPath': p, 'pouName': block, 'networks': networks}
    if kind:
        args['pouKind'] = kind.upper()
    if pack is not None:
        args['packHcpp'] = bool(pack)
    try:
        w = Worker(autoshop_dir=autoshop_dir)
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e), 'worker': worker_path()}
    try:
        r = w.call('write_ladder_il', args)
        r['backend'] = 'native-worker'
        return r
    finally:
        w.close()


def read_pou(project: str, block: str, kind: str = '', autoshop_dir: str = '') -> dict:
    p = os.path.abspath(os.path.expanduser(project))
    if not os.path.exists(p):
        return {'ok': False, 'error': 'project not found: %s' % p}
    args = {'projectPath': p, 'pouName': block}
    if kind:
        args['pouKind'] = kind.upper()
    try:
        w = Worker(autoshop_dir=autoshop_dir)
    except Exception as e:
        return {'ok': False, 'error': '%s: %s' % (type(e).__name__, e), 'worker': worker_path()}
    try:
        r = w.call('read_pou', args)
        r['backend'] = 'native-worker'
        return r
    finally:
        w.close()
