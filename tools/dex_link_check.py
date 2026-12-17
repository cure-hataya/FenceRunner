#!/usr/bin/env python3
"""
跨 dex 方法引用完整性检查。

要回答的核心问题：App 代码（classes3.dex）调用的注入器方法（classes6.dex）
能否被真正解析到。若引用无法解析，运行时会是 NoSuchMethodError / NoClassDefFoundError，
表现为"装了包但毫无反应"。

做法：
  1. 用 dexdump 提取每个 dex 的 class_defs → 方法名+签名 集合
  2. 提取每个 dex 的 method_ids（引用表）
  3. 对每条引用，解析其所属 class（从 code_item 的寄存器/指令上下文反查太麻烦），
     改为：统计所有引用中 class 以 Lcom/autobrush/inject/ 开头的，
     逐条到注入器 dex 的类定义里核对方法是否存在
  4. 同时检查注入器 dex 里是否引用了不存在的类（跨 dex 的外部类）
"""
import re
import subprocess
import sys
import os

BT = None
for root, _, files in os.walk('tools/bt'):
    if 'dexdump' in files:
        BT = os.path.join(root, 'dexdump')
        break


def dump(dex):
    r = subprocess.run([BT, '-d', dex], capture_output=True, text=True,
                       errors='replace')
    return r.stdout


def parse_classes(text):
    """返回 {class_descriptor: set(method_name)}"""
    classes = {}
    cur = None
    in_defs = False
    for line in text.split('\n'):
        # class_defs 段以 'Class #N' 开头；进入后才有 Class descriptor
        if re.match(r"^Class #\d+", line):
            in_defs = True
            cur = None
            continue
        # 离开 class_defs 段（后续是 type_ids / method_ids / field_ids 等）
        if in_defs and re.match(r"^(type_ids|method_ids|field_ids|proto_ids|"
                                 r"call_site_ids|method_handles|"
                                 r"annotations_directory_item)\s+size:", line):
            in_defs = False
            cur = None
            continue
        m = re.match(r"^\s*Class descriptor\s*:\s*'([^']*)'", line)
        if m:
            cur = m.group(1)
            classes[cur] = set()
            continue
        if cur is None:
            continue
        m = re.match(r"^\s*name\s*:\s*'([^']*)'", line)
        if m:
            classes[cur].add(m.group(1))
    return classes


def parse_method_refs(text):
    """提取所有方法引用。dexdump 格式：L类;.方法:描述符"""
    refs = []
    pat = re.compile(r'(L[\w/$]+);\.([\w$<>]+):')
    for line in text.split('\n'):
        for m in pat.finditer(line):
            refs.append((m.group(1) + ';', m.group(2)))
    return refs


def main():
    apk = sys.argv[1] if len(sys.argv) > 1 else 'autobrush_signed.apk'
    import zipfile
    z = zipfile.ZipFile(apk)
    dexnames = sorted(n for n in z.namelist() if n.endswith('.dex'))

    # 收集所有 dex 的类定义与引用
    all_methods = {}   # class -> set of method names
    all_refs = []      # (from_dex, class, method)
    for dn in dexnames:
        path = '/tmp/_link_' + dn.replace('/', '_')
        with open(path, 'wb') as f:
            f.write(z.read(dn))
        text = dump(path)
        os.remove(path)
        cs = parse_classes(text)
        for c, ms in cs.items():
            all_methods.setdefault(c, set()).update(m for m in ms if isinstance(m, str))
        for c, m in parse_method_refs(text):
            all_refs.append((dn, c, m))

    print(f'APK: {apk}')
    print(f'dex 数: {len(dexnames)}  类定义总数: {len(all_methods)}  '
          f'方法引用总数: {len(all_refs)}')

    # 1) 注入器自身的方法引用是否都能解析
    inj_classes = {c for c in all_methods if c.startswith('Lcom/autobrush/inject/')}
    print(f'\n注入器类: {len(inj_classes)}')
    for c in sorted(inj_classes):
        print(f'  {c}  方法 {len(all_methods[c])} 个')

    # 注入器是独立编写的（无继承），其内部引用必须全部可解析。
    # App 原有代码存在大量继承/覆写（父类方法不在本 dex），不纳入判定。
    unresolved = []
    for dn, c, m in all_refs:
        if not c.startswith('Lcom/autobrush/inject/'):
            continue
        if m.startswith('val$') or m.startswith('$stable'):
            continue          # Kotlin 合成字段
        if c in all_methods and m not in all_methods[c]:
            unresolved.append((dn, c, m))

    print(f'\n注入器内部无法解析的调用: {len(unresolved)}')
    seen = set()
    for dn, c, m in unresolved:
        k = (c, m)
        if k in seen:
            continue
        seen.add(k)
        print(f'  {dn}  {c}->{m}')

    # 注入器引用的类是否都存在于 APK 内
    inj_classes_used = sorted({c for dn, c, m in all_refs
                               if c.startswith('Lcom/autobrush/inject/')})
    missing = [c for c in inj_classes_used if c not in all_methods]
    print(f'\n注入器引用的自身类: {len(inj_classes_used)}，其中未定义: {len(missing)}')
    for c in missing:
        print(f'  {c}')

    # 2) App 侧对注入器的引用是否都能解析
    app_to_inj = [(dn, c, m) for dn, c, m in all_refs
                  if c.startswith('Lcom/autobrush/inject/')]
    bad = [(dn, c, m) for dn, c, m in app_to_inj if m not in all_methods.get(c, set())]
    print(f'\nApp → 注入器 的调用: {len(app_to_inj)} 条，无法解析: {len(bad)}')
    for dn, c, m in bad:
        print(f'  {dn}  {c}->{m}')

    # 注入器类引用了哪些外部类（确认没有指向不存在的类）
    used = sorted({c for dn, c, m in app_to_inj})
    notdef = [c for c in used if c not in all_methods]
    print(f'\nApp 引用的注入器类: {len(used)}，其中未定义: {len(notdef)}')
    for c in notdef:
        print(f'  {c}')

    ok = (len(unresolved) == 0 and len(bad) == 0)
    print('\n结论:', '✓ 所有跨 dex 引用均可解析' if ok else '✗ 存在无法解析的引用')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
