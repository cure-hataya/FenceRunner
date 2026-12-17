#!/usr/bin/env python3
"""
校园跑一键开跑状态机。

不靠坐标猜，每一步都先读当前页面的文本，再决定点哪个控件。
App 的按钮文案会随状态变化（如「确认计划，选择围栏」/「确认切换」），
坐标也会随分辨率变化 —— 读文本最稳。

用法：
  python3 run_flow.py            # 走到「开始」为止
  python3 run_flow.py --shot     # 每步截图存 /tmp/flow_N.png
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
ADB = os.environ.get(
    'ADB', os.path.join(ROOT, 'tools', 'android', 'platform-tools', 'adb'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
try:
    from config import TARGET_PKG as PKG, TARGET_ACTIVITY as ACT
except Exception:                                     # pragma: no cover
    PKG = os.environ.get(
        'FR_TARGET_PKG', 'com.gscakids.campusrun.a8fe61b7491164303a149007e9fc18d05')
    ACT = PKG + '.com.campus.run.MainActivity'
REMOTE = '/sdcard/_flow_ui.xml'
SHOT = '--shot' in sys.argv

# 页面特征（按出现顺序）→ 动作
#   ('特征文本', '动作', '参数')
# 动作：tap=点文本, tapxy=点坐标, sleep=等待
STEPS = [
    # 1. 版本更新提示（重打包后 versionCode 与官方不同，每次启动都有）
    ('版本更新提示',      'tap',    '知道了'),
    ('请前往应用商店更新', 'tap',    '知道了'),

    # 2. 登录页
    ('使用手机号或学号登录', 'tap',  '登录'),

    # 3. 首页 → 阳光跑（圆圈是 Canvas 绘制的，无文本，只能按坐标）
    ('运动跑',            'tapxy', '540 736'),   # 首页大圆圈
    ('公告通知',          'tapxy', '540 736'),

    # 4. 阳光跑页 → 点页内圆圈
    ('本学期目标进度',    'tapxy', '540 468'),

    # 5. 选择跑步计划
    ('选择跑步计划',      'tapany', '确认计划，选择围栏|确认切换'),

    # 6. 选择跑步围栏
    ('选择跑步围栏',      'tapany', '选择此围栏并继续|确认'),

    # 7. 户外跑步 → 选跑量
    ('户外跑步',          'tapany', '以 2 公里 开始|以 1 公里 开始'),

    # 8. 人脸核验授权
    ('人脸核验授权',      'tapxy', '150 2088'),   # 勾选框
    ('人脸核验授权',      'tapany', '同意并开始核验|同意并开始'),

    # 9. 跑步页的围栏提醒 / 开跑提示
    ('围栏提醒',          'tap',    '知道了'),
    ('开跑提示',          'tap',    '知道了'),
    ('不在所选计划的开放时段', 'tap', '知道了'),
    ('今天已达到跑步次数上限', 'tap', '知道了'),

    # 10. 正式开始
    ('开始',              'tap',    '开始'),
]


def sh(*args, timeout=90):
    try:
        r = subprocess.run([ADB] + list(args), capture_output=True, text=True,
                           timeout=timeout)
        return r.stdout
    except Exception as e:
        return ''


def dump():
    """返回 [(text, bounds)]"""
    sh('shell', 'uiautomator', 'dump', REMOTE)
    xml = sh('shell', 'cat', REMOTE)
    import re
    out = []
    for m in re.finditer(r'<node[^>]*>', xml):
        tag = m.group(0)
        t = re.search(r'text="([^"]*)"', tag)
        b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
        if not b:
            continue
        x1, y1, x2, y2 = (int(b.group(i)) for i in (1, 2, 3, 4))
        out.append((t.group(1) if t else '', (x1, y1, x2, y2)))
    return out


def has(nodes, text):
    return any(n[0] == text for n in nodes)


def find(nodes, text):
    for t, b in nodes:
        if t == text:
            return b
    for t, b in nodes:
        if text and text in t:
            return b
    return None


def do_tap(b):
    x = (b[0] + b[2]) // 2
    y = (b[1] + b[3]) // 2
    sh('shell', 'input', 'tap', str(x), str(y))
    return x, y


def shot(n):
    if not SHOT:
        return
    with open(f'/tmp/flow_{n}.png', 'wb') as f:
        subprocess.run([ADB, 'exec-out', 'screencap', '-p'], stdout=f)


def main():
    print('════ 校园跑一键开跑 ════')
    last = None
    for rnd in range(14):
        nodes = dump()
        shot(rnd)
        texts = [t for t, b in nodes if t.strip()]

        # 已经到达跑步页（有「开始」按钮）→ 完成
        if has(nodes, '开始') and any('暂停' in t or '结束' in t for t in texts):
            print('✓ 已进入跑步页并开始')
            return 0

        # 终止条件：出现这些就停下来（继续点只会循环）
        for term in ('今天已达到跑步次数上限', '不在所选计划的开放时段',
                     '版本更新提示'):
            if find(nodes, term):        # 子串匹配：提示是完整句子
                print(f'  ⛔ 页面提示「{term}」，停止（不是流程问题）')
                for t in texts[:6]:
                    print(f'      {t!r}')
                return 2

        acted = False
        for feat, act, arg in STEPS:
            if not has(nodes, feat):
                continue
            if act == 'tap':
                b = find(nodes, arg)
                if b:
                    x, y = do_tap(b)
                    print(f'  点 {arg!r} @ ({x},{y})   ← 特征「{feat}」')
                    acted = True
                    break
            elif act == 'tapany':
                for cand in arg.split('|'):
                    b = find(nodes, cand)
                    if b:
                        x, y = do_tap(b)
                        print(f'  点 {cand!r} @ ({x},{y})   ← 特征「{feat}」')
                        acted = True
                        break
                if acted:
                    break
            elif act == 'tapxy':
                a = arg.split()
                sh('shell', 'input', 'tap', a[0], a[1])
                print(f'  点坐标 ({a[0]},{a[1]})   ← 特征「{feat}」')
                acted = True
                break
        if acted:
            time.sleep(4)
            last = texts
            continue

        # 没匹配到任何步骤 → 打印当前页面帮助诊断
        print('  ⚠ 当前页面文本：')
        for t in texts[:12]:
            print(f'      {t!r}')
        if last == texts:
            print('  页面无变化，停止')
            return 1
        last = texts
        time.sleep(3)
    print('  达到最大轮次仍未到达跑步页')
    return 1


if __name__ == '__main__':
    sys.exit(main())
