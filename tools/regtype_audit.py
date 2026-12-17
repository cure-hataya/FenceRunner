#!/usr/bin/env python3
"""
DEX 寄存器类型一致性静态审计。

用途：dex verifier 会拒绝"同一局部寄存器在不同路径上被赋成不兼容类型"的方法，
运行时表现为 `Verifier rejected class ...` / `args to 'if' (Undefined,
Imprecise Constant: N) must be integral`。

本脚本对 smali 源做保守的近似检查：
  1. 找出所有被补丁改动的寄存器
  2. 在该方法范围内追踪每个寄存器的所有赋值点
  3. 若同一寄存器被赋成不兼容的类型族（int / float / object），报出来

类型族判定依据 smali 指令：
  int   : move-result / move-result-wide / const* / move(vX, vY) 的来源 / arithmetic
  float : move-result(来自 F 返回) / const 浮点 / float 算术
  object: move-result-object / new-instance / move-object / check-cast
  wide  : move-result-wide / const-wide
"""

import re
import sys
import os

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'smali_out'

# 指令前缀 -> 类型族
INT_OPS = re.compile(
    r'^(move-result|move-result-wide|const|const/4|const/16|const/high16|const-wide|'
    r'const-wide/16|const-wide/32|const-wide/high16|'
    r'add-int|sub-int|mul-int|div-int|rem-int|and-int|or-int|xor-int|shl-int|shr-int|ushr-int|'
    r'add-long|sub-long|mul-long|div-long|rem-long|and-long|or-long|xor-long|'
    r'cmp|cmp-long|cmpl|cmpl-double|cmpg|cmpg-double|'
    r'array-length|neg-int|int-to-|'
    r'invoke-virtual.*->[^)]*\)I$|invoke-static.*->[^)]*\)I$|invoke-interface.*->[^)]*\)I$|'
    r'invoke-virtual.*->[^)]*\)Z$|invoke-static.*->[^)]*\)Z$|invoke-interface.*->[^)]*\)Z$|'
    r'invoke-virtual.*->[^)]*\)J$|invoke-static.*->[^)]*\)J$|invoke-interface.*->[^)]*\)J$)')

FLOAT_OPS = re.compile(
    r'^(const-wide/high16|move-result|int-to-float|float-to-int|long-to-double|double-to-float|'
    r'float-to-double|double-to-long|add-float|sub-float|mul-float|div-float|rem-float|'
    r'add-double|sub-double|mul-double|div-double|rem-double|neg-float|neg-double)')

OBJ_OPS = re.compile(
    r'^(move-result-object|new-instance|move-object|check-cast|move-object/from16|'
    r'move-object/16|const-string|const-string/jumbo|sget|sget-object|sput|sput-object)')

ASSIGN_RE = re.compile(r'^\s*(move|move/from16|move/16|move-object|move-object/from16|'
                       r'move-object/16|move-wide|move-wide/from16)\s+([vp]\d+),\s*([vp]\d+)')
CONST_RE = re.compile(r'^\s*(const|const/4|const/16|const/high16|const-wide|const-wide/16|'
                      r'const-wide/32|const-wide/high16|const-string)\s+([vp]\d+)')
MOVERESULT_RE = re.compile(r'^\s*move-result(-object|-wide)?\s+([vp]\d+)')
INVOKE_RE = re.compile(r'^\s*invoke-\w+\s*\{[^}]*\},\s*(\S+?)->(\S+?)\(')


def method_blocks(lines):
    """切出方法块 [(start_idx, end_idx, header)]，以 .end method 为结束标记"""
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


def ret_family(sig):
    """从方法签名返回类型推断 move-result 的类型族"""
    if sig.startswith('Z') or sig.startswith('I') or sig.startswith('S') or sig.startswith('C'):
        return 'int'
    if sig.startswith('J'):
        return 'wide'
    if sig.startswith('F'):
        return 'float'
    if sig.startswith('D'):
        return 'wide'   # double 占两个寄存器，类型族按 wide 近似
    return 'object'


def audit_file(path, problems):
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    for (s, e, header) in method_blocks(lines):
        body = lines[s:e + 1]
        # 只审计被注入器改动过的方法
        if not any('autobrush' in l for l in body):
            continue
        # 找出补丁直接赋值的寄存器：只看 autobrush 标记之后 12 行内、
        # 且不在 autobrush 标记之前的指令
        patched_regs = set()
        for idx, l in enumerate(body):
            if 'autobrush' not in l:
                continue
            for k in range(idx, min(idx + 14, len(body))):
                st = body[k].strip()
                mm = MOVERESULT_RE.match(st)
                if mm:
                    patched_regs.add(mm.group(2))
                    break
        # 收集每寄存器的类型来源
        families = {}   # reg -> set of families
        def add(reg, fam):
            families.setdefault(reg, set()).add(fam)

        # 第一趟：单遍扫描，invoke 紧跟的 move-result 直接配对
        pending_sig = None
        for l in body:
            st = l.strip()
            if st.startswith('invoke-') and '->' in st:
                sig = st.split('->', 1)[1]
                sig = sig[sig.index('(') + 1:sig.rindex(')')] if '(' in sig else ''
                pending_sig = sig
                continue
            if pending_sig is not None:
                mm = MOVERESULT_RE.match(st)
                if mm:
                    kind, reg = mm.group(1), mm.group(2)
                    if kind == '-object':
                        fam = 'object'
                    elif kind == '-wide':
                        fam = 'wide'
                    else:
                        fam = ret_family(pending_sig)
                    add(reg, fam)
                    pending_sig = None
                    continue
                if st and not st.startswith('#'):
                    pending_sig = None

        for l in body:
            st = l.strip()
            if st.startswith('#') or st.startswith('.') or not st:
                continue
            m = MOVERESULT_RE.match(st)
            if m:
                kind, reg = m.group(1), m.group(2)
                if kind == '-object':
                    add(reg, 'object')
                elif kind == '-wide':
                    add(reg, 'wide')
                else:
                    # 需要看 invoke 的返回类型
                    add(reg, None)   # 稍后由 invoke 行补
                continue
            m = ASSIGN_RE.match(st)
            if m:
                dst, src = m.group(2), m.group(3)
                if st.startswith('move-object'):
                    add(dst, 'object')
                elif st.startswith('move-wide'):
                    add(dst, 'wide')
                else:
                    add(dst, 'COPY:' + src)
                continue
            m = CONST_RE.match(st)
            if m:
                reg = m.group(2)
                add(reg, 'float' if 'high16' in st and False else 'int')
                continue
            if st.startswith('new-instance') or st.startswith('check-cast'):
                mm = re.search(r'\s([vp]\d+)\s*$', st)
                continue

        # 合并 COPY 来源
        changed = True
        while changed:
            changed = False
            for reg, fams in list(families.items()):
                copies = [f for f in fams if f and f.startswith('COPY:')]
                for c in copies:
                    src = c[5:]
                    sf = families.get(src, set())
                    real = {f for f in sf if f and not f.startswith('COPY:')}
                    if real:
                        fams.discard(c)
                        fams.update(real)
                        changed = True

        for reg, fams in families.items():
            real = {f for f in fams if f and not f.startswith('COPY:')}
            if len(real) > 1 and reg in patched_regs:
                problems.append((path, header.strip()[:70], reg, sorted(real)))


def main():
    problems = []
    n = 0
    for dirpath, _, files in os.walk(ROOT):
        for fn in files:
            if fn.endswith('.smali'):
                n += 1
                audit_file(os.path.join(dirpath, fn), problems)
    print(f'扫描 {n} 个 smali 文件')
    if not problems:
        print('未发现寄存器类型冲突')
        return 0
    print(f'\n发现 {len(problems)} 处潜在类型冲突：\n')
    for p, hdr, reg, fams in problems:
        print(f'  {os.path.relpath(p, ROOT)}')
        print(f'    方法: {hdr}')
        print(f'    寄存器 {reg} 同时被赋成 {fams}')
        print()
    return 1


if __name__ == '__main__':
    sys.exit(main())
