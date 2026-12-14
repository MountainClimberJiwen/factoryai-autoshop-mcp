"""最小例子：往工程副本里写一块最简单的梯形图，然后无界面编译验证。

X0 常开 -> Y0 线圈（一个网络）。不改动你的原始工程，只动 %TEMP%\\ldhello 下的副本。
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import autoshop_native as N  # noqa: E402

SRC = os.environ.get('AS_LD_SRC', r'C:\Users\zboya\Documents\sa37\ASMCP_P2')
WORK = os.path.join(os.environ.get('TEMP', r'C:\Temp'), 'ldhello')
BLOCK = 'SBR_LD_HELLO'

proj = os.path.join(WORK, os.path.basename(SRC))
if os.path.isdir(proj):
    shutil.rmtree(proj)
os.makedirs(WORK, exist_ok=True)
shutil.copytree(SRC, proj)
print('工程副本:', proj)

r = N.write_ladder(proj, BLOCK, [{'comment': '一个触点到一个线圈', 'il': 'LD X0\nOUT Y0'}], pack=False)
print('写梯形图: ok=%s 文件=%s 字节=%s 回读校验=%s' % (
    r.get('ok'), r.get('fileName'), r.get('sizeBytes'), r.get('roundtripVerified')))
if not r.get('ok'):
    print('失败:', r.get('error'))
    sys.exit(2)
print('内核回读的 IL:')
print(r.get('decompiledIl'))

c = N.compile_project(proj)
print('编译: ok=%s 错误=%s 警告=%s %sms' % (
    c.get('ok'), c.get('errorCount'), c.get('warningCount'), c.get('elapsedMs')))
print('\n下一步：用 AutoShop 打开这个工程副本，工程树里会出现 %s 和「网络1 一个触点到一个线圈」。' % BLOCK)
print('工程目录:', proj)
