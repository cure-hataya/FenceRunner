#!/usr/bin/env python3
"""
基于 smali 源的控制流类型合并检查（模拟 ART verifier）。

ART verifier 关键规则：
  · 寄存器类型：Undefined / Integral(int,float,long,double) / Reference
  · `const/high16` 产生 imprecise constant → 寄存器类型记为 Undefined
  · 汇合点两条路径类型必须可合并：
      都是 Integral → integral；都是 Reference → reference；
      一 Ref 一 Integral → 冲突；任一 Undefined → Undefined
  · `if` 的操作数必须是 Integral；任一路径上是 Undefined 即报
    "args to 'if' (Undefined,Imprecise Constant: N) must be integral"

用 worklist 求类型不动点，只检查含 [AutoBrush] 补丁的方法。
"""
import re
import sys
import os
from collections import deque

INVOKE_RE = re.compile(r'^invoke-\S+\s*\{([^}]*)\}\s*,\s*(\S+?)->(\S+?)\(')
MOVERESULT_RE = re.compile(r'^move-result(-object|-wide)?\s+([vp]\d+)')
CONST_RE = re.compile(r'^(const|const/4|const/16|const/high16|const-wide|const-wide/16|const-wide/32|const-wide/high16)\s+([vp]\d+)')
CONST_STRING_RE = re.compile(r'^(const-string|const-string/jumbo)\s+([vp]\d+)')
NEWINSTANCE_RE = re.compile(r'^new-instance\s+([vp]\d+)')
CHECKCAST_RE = re.compile(r'^check-cast\s+([vp]\d+)')
MOVEOBJ_RE = re.compile(r'^move-object(/from16|/16)?\s+([vp]\d+)')
MOVE_RE = re.compile(r'^move(/from16|/16)?\s+([vp]\d+),\s*([vp]\d+)')
GETOBJ_RE = re.compile(r'^(sget-object|iget-object)\s+([vp]\d+)')
IF_RE = re.compile(r'^if-(\w+)\s+([vp]\d+)(?:,\s*([vp]\d+))?')
LABEL_RE = re.compile(r'^:([\w$]+)')


def sig_family(sig):
    if not sig:
        return None
    c = sig[0]
    if c in 'IZSBC':
        return 'int'
    if c == 'F':
        return 'float'
    if c in 'JD':
        return 'wide'
    return 'object'


def merge(t1, t2):
    if t1 is None or t2 is None:
        return 'undef'
    if t1 == t2:
        return t1
    integral = {'int', 'float', 'wide'}
    if t1 in integral and t2 in integral:
        return 'int'
    if t1 == 'object' and t2 == 'object':
        return 'object'
    return 'undef'


def parse_methods(path):
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    methods = []
    i = 0
    while i < len(lines):
        if lines[i].startswith('.method'):
            j = i
            while j < len(lines) and not lines[j].startswith('.end method'):
                j += 1
            methods.append((lines[i], lines[i:j + 1]))
            i = j + 1
        else:
            i += 1
    return methods


def check_method(header, body, problems, fname):
    instrs = []
    labels = {}
    for l in body:
        st = l.strip()
        if not st or st.startswith('#') or st.startswith('.'):
            continue
        m = LABEL_RE.match(st)
        if m:
            labels[m.group(1)] = len(instrs)
            continue
        instrs.append(st)
    n = len(instrs)
    if n == 0:
        return

    succ = [[] for _ in range(n)]
    for i, t in enumerate(instrs):
        m = IF_RE.match(t)
        if m:
            tm = re.search(r'(:[\w$]+)\s*$', t)
            if tm and tm.group(1)[1:] in labels:
                succ[i].append(labels[tm.group(1)[1:]])
            succ[i].append(i + 1)
            continue
        m = re.match(r'^goto(?:/16)?\s+(:[\w$]+)\s*$', t)
        if m and m.group(1)[1:] in labels:
            succ[i].append(labels[m.group(1)[1:]])
            continue
        if re.match(r'^return|^throw', t):
            continue
        succ[i].append(i + 1)

    states = [dict() for _ in range(n + 1)]
    queue = deque([(0, {})])
    iterations = 0
    while queue:
        iterations += 1
        if iterations > 800000:
            break
        idx, incoming = queue.popleft()
        changed = False
        dst = states[idx]
        for reg, ty in incoming.items():
            if reg not in dst:
                dst[reg] = ty
                changed = True
            else:
                mm = merge(dst[reg], ty)
                if mm != dst[reg]:
                    dst[reg] = mm
                    changed = True
        if changed:
            for s in succ[idx]:
                if s < n:
                    queue.append((s, states[idx]))

    for i, t in enumerate(instrs):
        m = IF_RE.match(t)
        if not m:
            continue
        ops = [m.group(2)] + ([m.group(3)] if m.group(3) else [])
        for op in ops:
            if not op.startswith('v'):
                continue
            ty = states[i].get(op)
            if ty is None or ty == 'undef':
                problems.append((fname, header.strip()[:64], i, t[:72], op,
                                 ty or 'Undefined'))
                break
            if ty == 'object' and m.group(1) not in ('eq', 'ne'):
                problems.append((fname, header.strip()[:64], i, t[:72], op,
                                 'object 但比较类型不支持'))


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else 'smali_out'
    only_patch = '--all' not in sys.argv

    targets = []
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if not fn.endswith('.smali'):
                continue
            p = os.path.join(dirpath, fn)
            if not only_patch:
                targets.append(p)
                continue
            txt = open(p, encoding='utf-8', errors='replace').read()
            if '[AutoBrush]' in txt:
                targets.append(p)

    print(f'检查 {len(targets)} 个 smali 文件…')
    problems = []
    for p in targets:
        for header, body in parse_methods(p):
            if only_patch and not any('[AutoBrush]' in l for l in body):
                continue
            check_method(header, body, problems, os.path.relpath(p, root))

    if not problems:
        print('未发现控制流类型问题')
        return 0
    print(f'\n发现 {len(problems)} 处问题：\n')
    for fname, hdr, idx, instr, reg, why in problems:
        print(f'  {fname}')
        print(f'    {hdr}')
        print(f'    第 {idx} 条: {instr}')
        print(f'    寄存器 {reg} → {why}\n')
    return 1


if __name__ == '__main__':
    sys.exit(main())
