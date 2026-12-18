#!/usr/bin/env python3
"""
方法级补丁生成器（v2）

为什么需要 v2
-------------
v1 的补丁只支持「插入」，而实际有 8 个文件需要的是**替换**：
  · `.locals N` → `.locals N+k`（寄存器声明递增）
  · `iget-boolean v0, p0, ...->isMock:Z` → `const/4 v0, 0x0`（把读字段改成写常量）
  · `if-eqz v0, :cond_12` → `if-nez v0, :autobrush_running_ok` + 标签（反转并改写分支）
  · `check-cast p1, ...OfflineIdentityDecision;` → isEnabled 判定块（替换而非插入）
  · `.packed-switch 0x0` → `nop`（中和 switch）
插入式补丁无法表达这些语义，v1 里甚至有一处「锚点指向自己插入的标签」，
导致补丁对干净文件根本不生效。

方法级替换天然规避标签问题：smali 的标签是**方法内作用域**，
把整个方法体换成基准版本后，方法内部标签自洽，与外部无冲突。

用法：
  python3 tools/gen_method_patches.py --truth <基准smali根> --out <输出目录> \
      [--files f1,f2,...] [--also-insert <插入补丁目录>]

生成的脚本形如 patches/method/patch_<rel>.py，由 patches/apply_all.py 统一调用。
"""
import argparse
import os
import re
import sys

METHOD_START = re.compile(r'^\s*\.method\b')
METHOD_END = re.compile(r'^\s*\.end method\b')


def split_methods(lines):
    """→ [(方法头行索引, 方法体行区间)]"""
    out = []
    i = 0
    while i < len(lines):
        if METHOD_START.match(lines[i]):
            j = i + 1
            while j < len(lines) and not METHOD_END.match(lines[j]):
                j += 1
            out.append((i, j, lines[i].strip()))
            i = j
        i += 1
    return out


def find_method(lines, sig):
    for (i, j, header) in split_methods(lines):
        # header 形如 ".method public final foo(Ljava/lang/String;)V"
        if sig in header:
            return i, j
    return None, None


def read(p):
    return open(p, encoding='utf-8', errors='replace').read().split('\n')


SCRIPT_TMPL = '''"""
方法级替换补丁：对 @@REL@@ 的方法
    @@SIG@@

由 gen_method_patches.py 从基准版本生成，请勿手工编辑。

与插入式补丁的区别：smali 标签是方法内作用域，整段替换后方法内标签自洽，
因此不依赖任何跨方法的标签编号，可直接作用于干净的原始反编译产物。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = @@REL_REPR@@

METHOD_PATCHES = [
@@BODY@@
]


def main():
    path = os.path.join(TARGET, REL)
    if not os.path.exists(path):
        print('找不到 %s' % path)
        return 1
    with open(path, encoding='utf-8') as f:
        lines = f.read().split('\\n')

    applied = 0
    for sig, body in METHOD_PATCHES:
        # 定位 .method 行
        start = None
        for idx, L in enumerate(lines):
            if L.strip().startswith('.method') and sig in L:
                start = idx
                break
        if start is None:
            print('方法未找到: %s' % sig)
            return 1
        end = None
        for idx in range(start + 1, len(lines)):
            if lines[idx].strip().startswith('.end method'):
                end = idx
                break
        if end is None:
            print('方法结束未找到: %s' % sig)
            return 1
        # 替换方法体（保留 .method 行与 .end method 行）
        new = lines[:start + 1] + list(body) + lines[end:]
        if new == lines:
            continue                       # 已经是目标状态
        lines = new
        applied += 1

    with open(path, 'w', encoding='utf-8') as f:
        f.write('\\n'.join(lines))
    print('已替换 %d/%d 个方法 → %s' % (applied, len(METHOD_PATCHES), REL))
    return 0


if __name__ == '__main__':
    sys.exit(main())
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--truth', required=True, help='基准 smali 根目录')
    ap.add_argument('--out', required=True, help='补丁输出目录')
    ap.add_argument('--files', required=True, help='逗号分隔的相对路径列表')
    ap.add_argument('--sig', default=None,
                    help='逗号分隔的方法签名（不含 .method 前缀），默认整文件所有方法')
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    sigs = [s for s in (args.sig.split(',') if args.sig else []) if s]

    for rel in args.files.split(','):
        rel = rel.strip()
        if not rel:
            continue
        tp = os.path.join(args.truth, rel)
        if not os.path.exists(tp):
            print('跳过（基准中不存在）: %s' % rel)
            continue
        tlines = read(tp)
        picked = []
        for (i, j, header) in split_methods(tlines):
            body = tlines[i + 1:j]
            if sigs:
                if not any(s in header for s in sigs):
                    continue
            else:
                # 整文件：只挑有 AutoBrush 痕迹的方法
                if not any('autobrush' in b.lower() for b in body):
                    continue
            picked.append((header, body))
        if not picked:
            print('跳过（无可替换方法）: %s' % rel)
            continue
        out_parts = []
        for header, body in picked:
            sig = header[len('.method'):].strip()
            body_txt = '\n'.join('            %r,' % b for b in body)
            out_parts.append('    (\n        %r,\n        [\n%s\n        ],\n    ),'
                              % (sig, body_txt))
        script = (SCRIPT_TMPL
                  .replace('@@REL@@', rel)
                  .replace('@@SIG@@', picked[0][0][len('.method'):].strip())
                  .replace('@@REL_REPR@@', repr(rel))
                  .replace('@@SIG_REPR@@',
                           repr(picked[0][0][len('.method'):].strip()))
                  .replace('@@BODY@@', '\n'.join(out_parts)))
        safe = ''.join(c if c.isalnum() or c == '_' else '_' for c in rel[:-6])
        out = os.path.join(args.out, 'patch_%s.py' % safe)
        with open(out, 'w', encoding='utf-8') as f:
            f.write(script)
        print('生成 %s（%d 个方法）' % (os.path.basename(out), len(picked)))


if __name__ == '__main__':
    main()
