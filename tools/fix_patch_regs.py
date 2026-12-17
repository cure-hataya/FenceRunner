#!/usr/bin/env python3
"""
把注入器补丁改用「方法内独占的新寄存器」，消除寄存器类型冲突风险。

背景：dex verifier 要求同一局部寄存器在一个方法内类型自洽。
补丁若复用了原代码的寄存器（如原本当 object 用的 v6 被补丁写成 int），
ART 会拒绝整个类：
    Verifier rejected class ...: args to 'if' (Undefined, Imprecise Constant: 127) must be integral

做法（只动补丁新增的指令，不改原代码）：
  1. 定位补丁指令块：以 "# [AutoBrush]" 注释标记为起点，
     到下一个 ".line" 锚点（或下一个独立注释块）之前的连续指令
  2. 找出这些指令里被读写的寄存器
  3. 若某寄存器在「原代码部分」也被使用，则为它分配一个全新的局部寄存器
     （在 .locals 之后追加），并把「补丁指令块内」对该寄存器的引用全部改名
  4. 原代码部分的引用保持不变（它们用的是原寄存器）
"""
import re
import sys
import os

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'smali_out'


def method_blocks(lines):
    out = []
    i = 0
    n = len(lines)
    while i < n:
        if lines[i].startswith('.method'):
            j = i
            while j < n and not lines[j].startswith('.end method'):
                j += 1
            out.append((i, j, lines[i]))
            i = j + 1
        else:
            i += 1
    return out


def patch_blocks(body):
    """返回补丁指令块的行号区间列表 [(start, end_exclusive)]"""
    blocks = []
    n = len(body)
    i = 0
    while i < n:
        t0 = body[i].strip()
        if t0.startswith('#') and '[AutoBrush]' in t0:
            k = i + 1
            while k < n:
                t = body[k].strip()
                if t.startswith('.line') or t.startswith('.end') or t.startswith('.method'):
                    break
                if t.startswith('#') and 'autobrush' not in t and k > i + 1:
                    break
                k += 1
            blocks.append((i + 1, k))
            i = k
        else:
            i += 1
    return blocks


REG_RE = re.compile(r'\bv(\d+)\b')


def process(path):
    with open(path, encoding='utf-8', errors='replace') as f:
        content = f.read()
    lines = content.split('\n')
    changed = False

    for (s, e, header) in method_blocks(lines):
        body = lines[s:e + 1]
        blocks = patch_blocks(body)
        if not blocks:
            continue

        # .locals
        loc_idx = None
        locals_n = 0
        for i, l in enumerate(body[:8]):
            m = re.match(r'\s*\.locals\s+(\d+)\s*$', l)
            if m:
                loc_idx = i
                locals_n = int(m.group(1))
                break
        if loc_idx is None:
            continue

        patch_line_set = set()
        for (a, b) in blocks:
            patch_line_set.update(range(a, b))

        # 原代码部分用到的寄存器
        orig_used = set()
        for i, l in enumerate(body):
            if i in patch_line_set or l.strip().startswith('#') or not l.strip():
                continue
            orig_used.update('v' + x for x in REG_RE.findall(l))
        orig_used.update('p' + x for x in re.findall(r'\bp(\d+)\b', '\n'.join(body)))

        # 补丁块里被读写的寄存器
        touched = set()
        for i in patch_line_set:
            t = body[i].strip()
            if not t:
                continue
            for mm in re.finditer(r'\b(v\d+)\b', t):
                touched.add(mm.group(1))

        conflict = sorted(touched & orig_used, key=lambda x: int(x[1:]))
        if not conflict:
            continue

        # 分配新寄存器
        mapping = {}
        nxt = locals_n
        for r in conflict:
            mapping[r] = 'v%d' % nxt
            nxt += 1

        # 只改补丁块内的引用
        for i in sorted(patch_line_set):
            t = body[i]
            if not t.strip():
                continue
            for old, new in mapping.items():
                t = re.sub(r'\b' + old + r'\b', new, t)
            body[i] = t

        body[loc_idx] = '    .locals %d' % nxt
        lines[s:e + 1] = body
        changed = True
        print(f'  {os.path.relpath(path, ROOT)}')
        print(f'    {header.strip()[:66]}')
        print(f'    重映射 {mapping}  .locals {locals_n} -> {nxt}')

    if changed:
        with open(path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
    return changed


def main():
    n = 0
    total = 0
    for dirpath, _, files in os.walk(ROOT):
        for fn in files:
            if fn.endswith('.smali'):
                n += 1
                if process(os.path.join(dirpath, fn)):
                    total += 1
    print(f'\n扫描 {n} 个文件，处理 {total} 个')
    return 0


if __name__ == '__main__':
    sys.exit(main())
