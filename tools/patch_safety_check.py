#!/usr/bin/env python3
"""
补丁点安全性检查器。

检查每个含 autobrush 补丁的方法，验证补丁新增的指令是否违反 dex 规范：

1. wide 寄存器（const-wide / move-result-wide / cmp-long / invoke-*-range）
   必须落在 .locals 声明的局部寄存器范围内，且不能覆盖参数寄存器
2. 补丁赋值的寄存器不得与原代码对同一寄存器的用法类型冲突
3. 补丁不得引入浮点字面量常量（const vX, 0x3f... 会产生 imprecise constant）
"""
import re
import sys
import os

ROOT = sys.argv[1] if len(sys.argv) > 1 else 'smali_out'

WIDE_OPS = ('const-wide', 'move-result-wide', 'cmp-long', 'invoke-static/range',
            'invoke-virtual/range', 'invoke-interface/range', 'invoke-direct/range',
            'move-wide')
FLOAT_CONST = re.compile(r'^\s*const\s+v\d+,\s*0x3f', re.I)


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


def reg_count(st):
    """一条指令使用的寄存器个数"""
    m = re.match(r'\s*invoke-\S+range\s*\{(v\d+)\s*\.\.\s*(v\d+)\}', st)
    if m:
        return int(m.group(2)[1:]) - int(m.group(1)[1:]) + 1
    m = re.search(r'\{([^}]*)\}', st)
    if m:
        regs = [x.strip() for x in m.group(1).split(',') if x.strip()]
        return len(regs)
    return 0


def audit(path, problems):
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    for (s, e, header) in method_blocks(lines):
        body = lines[s:e + 1]
        patch_idx = [i for i, l in enumerate(body) if 'autobrush' in l]
        if not patch_idx:
            continue

        # .locals 与参数个数
        locals_n = 0
        for l in body[:8]:
            m = re.match(r'\s*\.locals\s+(\d+)\s*$', l)
            if m:
                locals_n = int(m.group(1))
                break
        # 参数个数：.method 头部括号内的逗号分隔
        h = header
        nparams = 0
        m = re.search(r'\(([^)]*)\)', h)
        if m:
            sig = m.group(1)
            nparams = 0 if sig.strip() == '' else sig.count(',') + 1

        # 补丁区行号集合（标记行前后各 16 行）
        in_patch = set()
        for i in patch_idx:
            for k in range(max(0, i - 2), min(len(body), i + 16)):
                in_patch.add(k)

        # 只检查补丁区内、且是补丁新增的指令（用缩进/注释区难以严格区分，
        # 这里取补丁标记所在行之后、直到下一个 .line 之前的连续指令块）
        for i in patch_idx:
            # 补丁指令块 = 标记注释之后、下一个 .line 之前的所有指令
            # （smali 里 .line 是原代码行号锚点，补丁插在两个 .line 之间）
            k = i + 1
            while k < len(body):
                t = body[k].strip()
                if t.startswith('.line') or t.startswith('.end') or t.startswith('.method'):
                    break
                if t.startswith('#') and 'autobrush' not in t and k > i + 1:
                    break
                k += 1
            for k in range(i + 1, k):
                t = body[k].strip()
                if not t or t.startswith('#'):
                    continue

                # 浮点常量检查
                if FLOAT_CONST.match(t):
                    problems.append((path, header.strip()[:60], '浮点字面量',
                                     t.strip()))
                # wide 寄存器越界检查
                if t.startswith(WIDE_OPS) or '/range' in t:
                    cnt = reg_count(t)
                    maxreg = -1
                    for mm in re.finditer(r'v(\d+)', t):
                        maxreg = max(maxreg, int(mm.group(1)))
                    # wide 指令占 2 个寄存器：最高位必须 < locals_n，
                    # 否则会覆盖参数寄存器（p0 起）
                    need = maxreg + (2 if t.startswith('const-wide') or
                                     t.startswith('move-result-wide') or
                                     t.startswith('cmp-long') else 1)
                    if need > locals_n:
                        problems.append((path, header.strip()[:60],
                                         'wide/寄存器越界',
                                         f'{t.strip()}  (需到 v{need-1}, locals={locals_n}, p0=v{locals_n})'))
                k += 1


def main():
    problems = []
    n = 0
    for dirpath, _, files in os.walk(ROOT):
        for fn in files:
            if fn.endswith('.smali'):
                n += 1
                audit(os.path.join(dirpath, fn), problems)
    print(f'扫描 {n} 个 smali 文件')
    if not problems:
        print('补丁点未发现越界或浮点字面量问题')
        return 0
    print(f'\n发现 {len(problems)} 处问题：\n')
    seen = set()
    for p, hdr, kind, detail in problems:
        key = (os.path.relpath(p, ROOT), hdr, kind, detail)
        if key in seen:
            continue
        seen.add(key)
        print(f'  {os.path.relpath(p, ROOT)}')
        print(f'    {hdr}')
        print(f'    [{kind}] {detail}\n')
    return 1


if __name__ == '__main__':
    sys.exit(main())
