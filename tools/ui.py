#!/usr/bin/env python3
"""
用 uiautomator dump 精确定位 UI 控件并点击。

比按缩略图换算坐标可靠得多 —— 今晚多次因换算失误点空。

用法：
  python3 ui.py dump                 # 打印当前页面所有文本 + bounds
  python3 ui.py find <文本>          # 查找文本，打印 bounds 与中心点
  python3 ui.py tap <文本>           # 点击文本中心
  python3 ui.py tapany <文本1> <文本2> ...  # 依次尝试，命中第一个就点
  python3 ui.py tapxy <x> <y>        # 按坐标点击
  python3 ui.py tapn <文本> [n]      # 点击第 n 个匹配（n 从 1 开始）
  python3 ui.py wait <文本> [秒]     # 等待文本出现（轮询）
"""
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
ADB = os.environ.get(
    'ADB', os.path.join(ROOT, 'tools', 'android', 'platform-tools', 'adb'))
REMOTE = '/sdcard/_ui.xml'


def sh(*args, timeout=90):
    r = subprocess.run([ADB] + list(args), capture_output=True, text=True,
                       timeout=timeout)
    return r.stdout


def dump():
    """返回 [(text, class, bounds_str, clickable, bounds_tuple)]"""
    sh('shell', 'uiautomator', 'dump', REMOTE)
    xml = sh('shell', 'cat', REMOTE)
    out = []
    for m in re.finditer(r'<node[^>]*>', xml):
        tag = m.group(0)
        t = re.search(r'text="([^"]*)"', tag)
        c = re.search(r'class="([^"]*)"', tag)
        b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
        cl = re.search(r'clickable="([^"]*)"', tag)
        if not b:
            continue
        x1, y1, x2, y2 = (int(b.group(i)) for i in (1, 2, 3, 4))
        out.append((t.group(1) if t else '',
                    c.group(1) if c else '',
                    (x1, y1, x2, y2),
                    (cl.group(1) if cl else 'false') == 'true'))
    return out


def center(b):
    return (b[0] + b[2]) // 2, (b[1] + b[3]) // 2


def match(nodes, text):
    """精确匹配优先，否则子串匹配"""
    exact = [n for n in nodes if n[0] == text]
    if exact:
        return exact
    part = [n for n in nodes if text and text in n[0]]
    return part


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    cmd = sys.argv[1]

    if cmd == 'dump':
        for t, c, b, cl in dump():
            if t.strip():
                print(f'{t!r:60} {c.split(".")[-1]:16} {b} clickable={cl}')
        return 0

    if cmd == 'find':
        nodes = match(dump(), sys.argv[2])
        if not nodes:
            print('未找到:', sys.argv[2])
            return 1
        for t, c, b, cl in nodes:
            print(f'{t!r} {b} center={center(b)} clickable={cl}')
        return 0

    if cmd in ('tap', 'tapn'):
        text = sys.argv[2]
        nodes = match(dump(), text)
        if not nodes:
            print('未找到:', text)
            return 1
        idx = int(sys.argv[3]) - 1 if cmd == 'tapn' else 0
        if idx >= len(nodes):
            print(f'匹配不足：只有 {len(nodes)} 个')
            return 1
        t, c, b, cl = nodes[idx]
        x, y = center(b)
        sh('shell', 'input', 'tap', str(x), str(y))
        print(f'点击 {t!r} @ ({x},{y})')
        return 0

    if cmd == 'tapany':
        # 依次尝试多个候选文本，命中第一个就点。
        # 同一个界面在不同 App 状态下按钮文案会变（如「确认计划，选择围栏」/「确认切换」）
        # 带重试：Compose 界面渲染有延迟，dump 早一步会抓不到元素。
        cands = sys.argv[2:]
        retry = int(os.environ.get('UI_RETRY', '8'))
        for attempt in range(retry):
            nodes = dump()
            for text in cands:
                hit = match(nodes, text)
                if hit:
                    t, c, b, cl = hit[0]
                    x, y = center(b)
                    sh('shell', 'input', 'tap', str(x), str(y))
                    print(f'点击 {t!r} @ ({x},{y})')
                    return 0
            if attempt < retry - 1:
                time.sleep(1.5)
        print('全部未找到:', ' / '.join(cands))
        return 1

    if cmd == 'tapxy':
        sh('shell', 'input', 'tap', sys.argv[2], sys.argv[3])
        print(f'点击 ({sys.argv[2]},{sys.argv[3]})')
        return 0

    if cmd == 'wait':
        text = sys.argv[2]
        limit = int(sys.argv[3]) if len(sys.argv) > 3 else 30
        t0 = time.time()
        while time.time() - t0 < limit:
            if match(dump(), text):
                print(f'已出现: {text}  ({time.time()-t0:.1f}s)')
                return 0
            time.sleep(1.5)
        print(f'超时未出现: {text}')
        return 1

    print('未知命令')
    return 1


if __name__ == '__main__':
    sys.exit(main())
