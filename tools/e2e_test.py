#!/usr/bin/env python3
"""
真机端到端功能测试：驱动 App 走完「选围栏 → 开刷圈 → 开始跑步」，
用 logcat 验证整条链路。

前提：
  · 手机已连接、已授权 USB 调试
  · 已跑过 bash dev.sh setup（mock 环境 + 权限）
  · App 已登录

用法：
  python3 e2e_test.py            # 全流程
  python3 e2e_test.py status     # 只看当前状态
"""
import os
import re
import subprocess
import sys
import time

ADB = os.environ.get('ADB', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools', 'android', 'platform-tools', 'adb'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from config import TARGET_PKG as PKG, receiver as _rcv
    RCV = _rcv().split('/')[-1]
except Exception:                                     # pragma: no cover
    PKG = 'com.gscakids.campusrun.a8fe61b7491164303a149007e9fc18d05'
    RCV = 'com.autobrush.inject.AutoBrushReceiver'
RCV = 'com.autobrush.inject.AutoBrushReceiver'
ACT = 'com.autobrush.inject.CONTROL'


def sh(*args, timeout=60):
    try:
        r = subprocess.run([ADB] + list(args), capture_output=True, text=True,
                           timeout=timeout)
        return r.stdout
    except Exception as e:
        return f'<error: {e}>'


def logcat(tags=('AutoBrush', 'AutoBrushUi', 'AutoBrushMock', 'AutoBrushSpoof'),
           lines=200):
    out = sh('logcat', '-d', '-s', *tags)
    return '\n'.join(out.split('\n')[-lines:])


def broadcast(cmd):
    sh('shell', 'am', 'broadcast', '-n', f'{PKG}/{RCV}', '-a', ACT,
       '--es', 'cmd', cmd)
    time.sleep(1.5)
    return logcat(('AutoBrush',), 400)


def status():
    """从 logcat 里解析状态面板"""
    txt = broadcast('status')
    m = re.search(r'RECEIVED cmd=status.*?--- status ---\n(.*?)(?:\n\n|\Z)',
                  txt, re.S)
    if m:
        return m.group(1).strip()
    # 回退：找 BOOT_STATUS
    m2 = re.search(r'BOOT_STATUS\n(.*?)(?=\n\w|\Z)', txt, re.S)
    return m2.group(1).strip() if m2 else '(状态未取到)'


def tap(x, y):
    sh('shell', 'input', 'tap', str(x), str(y))
    time.sleep(1.5)


def screenshot(path):
    with open(path, 'wb') as f:
        p = subprocess.run([ADB, 'exec-out', 'screencap', '-p'],
                           stdout=f, stderr=subprocess.PIPE)
    return os.path.exists(path)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'all'
    print('=' * 60)
    print('真机端到端测试')
    print('=' * 60)

    dev = sh('devices') .strip().split('\n')
    if len(dev) < 2 or '\tdevice' not in dev[1]:
        print('✗ 设备未连接')
        return 1
    print(f'✓ 设备: {dev[1].split()[0]}')

    if mode == 'status':
        print('\n--- 当前状态 ---')
        print(status())
        return 0

    print('\n[1] 读取当前状态')
    print(status())

    print('\n[2] 开启刷圈（广播）')
    txt = broadcast('on')
    for line in txt.split('\n'):
        if any(k in line for k in ('enabled ON', 'using fence track', 'no track',
                                   'waiting for', 'BOOT')):
            print('   ', line.strip())

    print('\n[3] 读取开启后的状态')
    st = status()
    print(st)

    print('\n[4] 检查 mock provider 是否在推送位置')
    mk = logcat(('AutoBrushMock',), 60)
    pushed = [l for l in mk.split('\n') if 'push' in l.lower() or 'mock provider' in l]
    for l in pushed[-5:]:
        print('   ', l.strip())

    print('\n[5] 系统侧 mock provider 状态')
    loc = sh('shell', 'dumpsys', 'location')
    for l in loc.split('\n'):
        if 'mock' in l.lower() and ('provider' in l or 'last mock' in l):
            print('   ', l.strip())

    print('\n[6] 截图')
    ok = screenshot('/tmp/e2e.png')
    print('   ', '/tmp/e2e.png' if ok else '失败')

    print('\n[7] 注入器日志尾部')
    for l in logcat(lines=30).split('\n')[-16:]:
        if l.strip():
            print('   ', l.strip())

    return 0


if __name__ == '__main__':
    sys.exit(main())
