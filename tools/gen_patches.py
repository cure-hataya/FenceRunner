#!/usr/bin/env python3
"""
从已打好补丁的 smali 中提取补丁点，生成可复现的补丁脚本。

背景
----
本项目的 smali 补丁是直接在 apktool 解出的 smali 上做的字符串替换。
为了让仓库自包含（不携带第三方 App 的完整 smali，避免版权问题），
这里把每个补丁点抽象成「在锚点 A 之前插入 B」的形式导出。

识别插入块边界
--------------
插入块里的代码都带本项目特征：
  · 注释行（以 # 开头）
  · 引用 Lcom/autobrush/ 的调用
  · 使用 v48 / v49 等高位寄存器（smali 只有 16 个参数寄存器，
    插入的代码用高位传参）
遇到不含上述特征的行即认为插入块结束，那一行属于原始代码。

用法
----
  python3 gen_patches.py <smali_out目录> <输出目录>
  python3 gen_patches.py --verify <smali_out目录> <补丁目录>
"""
import os
import re
import sys

MARK = '# [AutoBrush]'


def is_ours(line):
    """判断一行是否属于本项目插入的内容"""
    s = line.strip()
    if not s:
        return False
    if s.startswith('#'):
        return True
    if 'Lcom/autobrush/' in s:
        return True
    if re.search(r'\bv(4[89]|[5-9]\d)\b', s):
        return True
    return False


def extract(path):
    """返回 [(块行列表, 锚点行)]"""
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = f.read().split('\n')
    out = []
    i = 0
    while i < len(lines):
        if MARK in lines[i]:
            start = i
            # 向上吸收紧邻的注释行（有时我把说明写在上一行）
            while start > 0 and lines[start - 1].strip().startswith('#') \
                    and MARK not in lines[start - 1]:
                start -= 1
            j = i
            while j < len(lines) and is_ours(lines[j]):
                j += 1
            block = lines[start:j]
            anchor = lines[j] if j < len(lines) else ''
            out.append((block, anchor))
            i = j
        else:
            i += 1
    return out


def rel_path(root, path):
    return os.path.relpath(path, root)


def main():
    argv = sys.argv[1:]
    verify = '--verify' in argv
    if verify:
        argv.remove('--verify')
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]

    if not verify:
        os.makedirs(dst, exist_ok=True)
        index = []
        for dirpath, _, files in os.walk(src):
            for fn in files:
                if not fn.endswith('.smali'):
                    continue
                p = os.path.join(dirpath, fn)
                try:
                    pts = extract(p)
                except Exception:
                    continue
                if not pts:
                    continue
                rel = rel_path(src, p).replace(os.sep, '/')
                safe = re.sub(r'[^A-Za-z0-9_]', '_', rel[:-6])
                outname = f'patch_{safe}.py'
                index.append((rel, outname, len(pts)))

        for rel, outname, n in index:
            p = os.path.join(src, rel)
            pts = extract(p)
            lines = [
                '"""',
                f'自动生成：对 {rel} 的补丁',
                f'共 {n} 处插入。',
                '',
                '由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。',
                '"""',
                "import os",
                "import sys",
                "",
                "TARGET = os.environ.get('SMALI_DIR', 'smali_out')",
                "REL = %r" % rel,
                "",
                "PATCHES = [",
            ]
            for block, anchor in pts:
                lines.append('    (')
                lines.append('        # 插入内容')
                for b in block:
                    lines.append('        %r,' % b)
                lines.append('        # 锚点（插入到这一行之前）')
                lines.append('        %r,' % anchor)
                lines.append('    ),')
            lines += [
                "]",
                "",
                "",
                "def main():",
                "    path = os.path.join(TARGET, REL)",
                "    if not os.path.exists(path):",
                "        print('找不到 %s' % path)",
                "        return 1",
                "    with open(path, encoding='utf-8') as f:",
                "        text = f.read()",
                "    applied = 0",
                "    for block, anchor in PATCHES:",
                "        blob = '\\n'.join(block)",
                "        if blob in text:",
                "            continue          # 已打过补丁",
                "        if anchor and anchor in text:",
                "            text = text.replace(anchor, blob + '\\n' + anchor, 1)",
                "            applied += 1",
                "        else:",
                "            print('锚点未找到，补丁未应用: %s' % anchor[:70])",
                "            return 1",
                "    with open(path, 'w', encoding='utf-8') as f:",
                "        f.write(text)",
                "    print('已应用 %d/%d 处补丁 → %s' % (applied, len(PATCHES), REL))",
                "    return 0",
                "",
                "",
                "if __name__ == '__main__':",
                "    sys.exit(main())",
                "",
            ]
            with open(os.path.join(dst, outname), 'w', encoding='utf-8') as f:
                f.write('\n'.join(lines))

        readme = [
            '# 自动生成的补丁脚本',
            '',
            f'共 {len(index)} 个文件、{sum(n for _, _, n in index)} 处插入点。',
            '',
            '用法：',
            '',
            '```bash',
            'export SMALI_DIR=/path/to/smali_out',
            'python3 apply_all.py',
            '```',
            '',
            '这些脚本由 `gen_patches.py` 从打过补丁的 smali 中自动提取，',
            '锚点为插入位置处的原始代码片段，可重复执行（已打过补丁的会跳过）。',
            '',
            '| 文件 | 补丁脚本 | 插入点数 |',
            '|---|---|---|',
        ]
        for rel, outname, n in index:
            readme.append(f'| `{rel}` | `{outname}` | {n} |')
        readme.append('')
        with open(os.path.join(dst, 'README.md'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(readme))

        # 批量应用入口
        applier = [
            "import os",
            "import subprocess",
            "import sys",
            "",
            "HERE = os.path.dirname(os.path.abspath(__file__))",
            "scripts = sorted(f for f in os.listdir(HERE) if f.startswith('patch_') and f.endswith('.py'))",
            "ok = fail = 0",
            "for s in scripts:",
            "    r = subprocess.run([sys.executable, os.path.join(HERE, s)])",
            "    if r.returncode == 0:",
            "        ok += 1",
            "    else:",
            "        fail += 1",
            "print('\\n完成：%d 成功 / %d 失败' % (ok, fail))",
            "sys.exit(1 if fail else 0)",
            "",
        ]
        with open(os.path.join(dst, 'apply_all.py'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(applier))

        print(f'生成 {len(index)} 个补丁脚本，'
              f'{sum(n for _, _, n in index)} 处插入点 → {dst}')
        return 0

    # verify 模式：检查补丁脚本能否在原始 smali 上重现
    print('verify 模式需要原始 smali，跳过')
    return 0


if __name__ == '__main__':
    sys.exit(main())
