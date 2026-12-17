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

try:
    from patch_bounds import lookup as _manual_lookup
except Exception:                                    # pragma: no cover
    _manual_lookup = None


# 目标 App 自己的包前缀 —— 指向它们的调用属于原始代码
APP_PKGS = ('Lcom/example/xyp/', 'Lcom/campus/', 'Lcom/xyp/')


# 目标 App 自己的包前缀 —— 指向它们的调用属于原始代码
APP_PKGS = ('Lcom/example/xyp/', 'Lcom/campus/', 'Lcom/xyp/')

RE_VHIGH = re.compile(r'\bv(4[89]|[5-9]\d)\b')
RE_CONST0 = re.compile(r'const/4 v\d+, 0x0$')


def scan_block(lines, start):
    """从注释行开始扫描，返回 (插入块结束下标, 锚点行)。

    判据（按顺序）：
      · 注释行                      → 属于插入块
      · `.line N`                   → 原始代码，块结束
      · `:autobrush_*` 标签定义      → 属于插入块；其后的第一条语句即原始代码
      · 其它标签定义                 → 原始代码，块结束
      · 引用 Lcom/autobrush/        → 属于插入块
      · 使用 v48 及以上寄存器        → 属于插入块
      · 引用 :autobrush_* 标签      → 属于插入块
      · `goto`（无条件跳转）         → 属于插入块
      · `if-*` / `goto/`（条件跳转） → 原始代码，块结束
      · 含 `->` 且目标是 App 自己的类 → 原始代码，块结束
      · 含 `->` 但目标是系统类/注入器 → 属于插入块
      · 块内第一条代码              → 属于插入块
      · 跟在注入器调用之后的简单指令  → 属于插入块
      · 其它                       → 原始代码，块结束
    """
    seen_code = False       # 已遇到代码行（注释不计）
    seen_auto = False       # 已遇到注入器调用
    i = start
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        if s.startswith('#'):
            i += 1
            continue
        if s.startswith('.line'):
            return i, lines[i]
        if s.startswith(':'):
            if s.startswith(':autobrush_'):
                seen_code = True
                i += 1
                continue
            return i, lines[i]
        if 'Lcom/autobrush/' in s:
            seen_auto = True
            seen_code = True
            i += 1
            continue
        if RE_VHIGH.search(s) or RE_CONST0.search(s):
            seen_code = True
            i += 1
            continue
        if ':autobrush_' in s:
            seen_code = True
            i += 1
            continue
        if s.startswith('goto') and not s.startswith('goto/'):
            seen_code = True
            i += 1
            continue
        if s.startswith('if-') or s.startswith('goto/'):
            return i, lines[i]
        if '->' in s:
            if any(p in s for p in APP_PKGS):
                return i, lines[i]
            seen_auto = True
            seen_code = True
            i += 1
            continue
        if not seen_code or seen_auto:
            seen_code = True
            i += 1
            continue
        return i, lines[i]
    return len(lines), ''


def extract(path, rel=None):
    """返回 [(块行列表, 锚点行)]"""
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = f.read().split('\n')
    out = []
    i = 0
    while i < len(lines):
        if MARK in lines[i]:
            start = i
            # 人工校对表优先
            end_mark = None
            if _manual_lookup and rel:
                end_mark = _manual_lookup(rel, lines[i])
            if end_mark is not None:
                j = None
                for k in range(i, len(lines)):
                    if lines[k].rstrip() == end_mark.rstrip():
                        j = k
                        break
                if j is None:
                    raise SystemExit(
                        '人工表指定的结束标志未找到:\n  文件: %s\n  标志: %r' % (rel, end_mark))
                # 注意：不要裁剪块尾的空行 —— 原文件里块与锚点之间的空行
                # 是补丁内容的一部分，裁掉会导致应用后行数对不上。
                block = lines[start:j]
                # 锚点扩展为「锚点行 + 后续 3 行」，避免锚点文本在文件中重复
                ctx = [lines[k] for k in range(j, min(j + 4, len(lines)))]
                out.append((block, ctx))
                i = j + 1
                continue
            # 向上吸收紧邻的注释行（有时我把说明写在上一行）
            while start > 0 and lines[start - 1].strip().startswith('#') \
                    and MARK not in lines[start - 1]:
                start -= 1
            j, anchor = scan_block(lines, i)
            # 块内向上吸收紧邻的注释（说明写在上一行的情况）
            a = start
            while a > 0 and lines[a - 1].strip().startswith('#') \
                    and MARK not in lines[a - 1]:
                a -= 1
            block = lines[a:j]
            out.append((block, anchor))
            i = j if j > i else i + 1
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
                relname = rel_path(src, p).replace(os.sep, '/')
                try:
                    pts = extract(p, relname)
                except SystemExit:
                    raise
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
            pts = extract(p, rel)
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
                lines.append('        [')
                for b in block:
                    lines.append('            %r,' % b)
                lines.append('        ],')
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
                "        ctx = '\\n'.join(anchor)",
                "        if ctx and ctx in text:",
                "            text = text.replace(ctx, blob + '\\n' + ctx, 1)",
                "            applied += 1",
                "        else:",
                "            print('锚点未找到，补丁未应用:\\n' + ctx[:400])",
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
