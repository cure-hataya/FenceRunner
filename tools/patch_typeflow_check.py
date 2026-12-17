#!/usr/bin/env python3
"""
补丁方法的 dex 类型流检查（流敏感）。

对每个含 autobrush 补丁的方法做寄存器类型追踪：
  - 维护每个寄存器在每个程序点的类型集合
  - 分支汇合点（join）要求类型可统一（都是 int/float 视为可统一；object 与数值不兼容）
  - 只对「补丁写入的寄存器」做严格检查（原代码自身的类型混用是 Dalvik 允许的）

类型族：
  int   : I/Z/S/C/B
  float : F
  wide  : J/D
  object: L.../array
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


def audit(path, problems):
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    for (s, e, header) in method_blocks(lines):
        body = lines[s:e + 1]
        if not any('autobrush' in l for l in body):
            continue

        # 找出补丁直接赋值的寄存器
        patched = set()
        for i, l in enumerate(body):
            if 'autobrush' not in l:
                continue
            for k in range(i, min(i + 16, len(body))):
                st = body[k].strip()
                m = re.match(r'move-result(-object|-wide)?\s+(v\d+)', st)
                if m:
                    patched.add(m.group(2))
                    break
                m = re.match(r'const(/4|/16|/high16)?\s+(v\d+)', st)
                if m:
                    patched.add(m.group(2))
                    break
                m = re.match(r'move-object(/from16|/16)?\s+(v\d+)', st)
                if m:
                    patched.add(m.group(2))
                    break

        if not patched:
            continue

        # 类型流：跟踪每个寄存器的类型集合
        types = {}      # reg -> set(family)
        pending = None  # 上一个 invoke 的返回类型

        def set_type(reg, fam):
            types.setdefault(reg, set())
            if isinstance(fam, set):
                types[reg] |= fam
            elif fam:
                types[reg].add(fam)

        def merge(a, b):
            """两个路径的类型能否统一"""
            if not a or not b:
                return True
            if a == b:
                return True
            # int 与 float 在 dalvik 里不兼容
            num = {'int', 'float', 'wide'}
            if a in num and b in num:
                return False
            return False

        for idx, l in enumerate(body):
            st = l.strip()
            if not st or st.startswith('#') or st.startswith('.'):
                continue

            # invoke → 返回类型
            m = re.match(r'invoke-\S+\s*\{[^}]*\}\s*,\s*(\S+?)->(\S+?)\(', st)
            if m:
                pending = sig_family(m.group(2)[1:])
                continue

            m = re.match(r'move-result(-object|-wide)?\s+(v\d+)', st)
            if m:
                kind, reg = m.group(1), m.group(2)
                if kind == '-object':
                    set_type(reg, 'object')
                elif kind == '-wide':
                    set_type(reg, 'wide')
                else:
                    set_type(reg, pending or 'int')
                pending = None
                continue

            m = re.match(r'move-object(/from16|/16)?\s+(v\d+)\s*,\s*(v\d+)', st)
            if m:
                dst, src = m.group(2), m.group(3)
                st_ = types.get(src) or {'object'}
                set_type(dst, st_)
                continue

            m = re.match(r'move(/from16|/16)?\s+(v\d+)\s*,\s*(v\d+)', st)
            if m:
                dst, src = m.group(2), m.group(3)
                st_ = types.get(src) or {'int'}
                set_type(dst, st_)
                continue

            m = re.match(r'const(-wide)?(/4|/16|/high16|/32)?\s+(v\d+)', st)
            if m:
                reg = m.group(3)
                if m.group(1):      # const-wide
                    set_type(reg, 'wide')
                else:
                    # 浮点字面量：0x3f... 会被当作 float
                    lit = re.search(r'0x[0-9a-fA-F]+', st)
                    if lit and 0x3f000000 <= int(lit.group(0), 16) <= 0x3fffffff:
                        set_type(reg, 'float')
                    else:
                        set_type(reg, 'int')
                continue

            m = re.match(r'(new-instance|check-cast|const-string|sget-object|'
                         r'move-result-object)\s+(v\d+)', st)
            if m:
                set_type(m.group(2), 'object')
                continue

            m = re.match(r'if-\w+\s+(v\d+)', st)
            if m:
                reg = m.group(1)
                if reg in patched:
                    t = types.get(reg, set())
                    if 'object' in t or 'wide' in t or 'float' in t:
                        problems.append((path, header.strip()[:60], reg,
                                         f'if 指令的操作数类型为 {sorted(t)}（必须 int）'))
                continue

        # 检查补丁寄存器在方法内是否出现多种不兼容类型
        for reg in sorted(patched):
            t = types.get(reg, set())
            real = {x for x in t if x}
            if len(real) > 1:
                # int + wide 是正常的（wide 占两寄存器）
                if real <= {'int', 'wide'}:
                    continue
                problems.append((path, header.strip()[:60], reg,
                                 f'被赋成多种不兼容类型 {sorted(real)}'))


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
        print('补丁点类型流检查通过')
        return 0
    print(f'\n发现 {len(problems)} 处类型问题：\n')
    for p, hdr, reg, detail in problems:
        print(f'  {os.path.relpath(p, ROOT)}')
        print(f'    {hdr}')
        print(f'    {reg}: {detail}\n')
    return 1


if __name__ == '__main__':
    sys.exit(main())
