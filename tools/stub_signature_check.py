#!/usr/bin/env python3
"""
Android stub 签名校验器。

问题背景：
    为了在 PC 上编译 Android 注入器，我为每个用到的 Android 类写了 stub。
    stub 的方法签名只要与真机有任何差异（方法名、参数类型、**返回类型**），
    真机运行就会抛 NoSuchMethodError —— 而这正是 v8~v13 悬浮球一直不出现的原因：
        · View.setBackground(Object)      真机是 setBackground(Drawable)
        · View.getWindowToken():Object    真机该方法不存在（hidden API）

做法：
    1. 从真机 pull /system/framework/framework.jar，解出 classes.dex
    2. 用 dexdump 提取「类 → 方法名+完整签名」的映射
    3. 解析 injector/stub 下每个 stub 源码里的方法声明
    4. 逐个比对：真机不存在 / 签名不符 → 报出来

用法：
    python3 stub_signature_check.py [framework_classes.dex]
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
STUB = os.path.join(ROOT, 'injector', 'stub')
BT = None
for r, _, fs in os.walk(os.path.join(ROOT, 'tools', 'bt')):
    if 'dexdump' in fs:
        BT = os.path.join(r, 'dexdump')
        break


def build_real_map(dex_path):
    """返回 {类描述符: set(方法名+完整签名)}"""
    r = subprocess.run([BT, '-d', dex_path], capture_output=True, text=True,
                       errors='replace')
    out = r.stdout
    # 段落格式：
    #   Class #123            -
    #     Class descriptor  : 'Landroid/view/View;'
    #     ...
    #     #0  : (in Landroid/view/View;)
    #       name          : 'setBackground'
    #       type          : '(Landroid/graphics/drawable/Drawable;)V'
    classes = {}
    cur_class = None
    cur_meth = None
    in_defs = False
    for line in out.split('\n'):
        if re.match(r'^Class #\d+', line):
            in_defs = True
            cur_class = None
            cur_meth = None
            continue
        if in_defs and re.match(r'^(type_ids|method_ids|field_ids|proto_ids|'
                                r'call_site_ids|method_handles|'
                                r'annotations_directory_item)\s+size:', line):
            in_defs = False
            cur_class = None
            continue
        m = re.match(r"^\s*Class descriptor\s*:\s*'([^']*)'", line)
        if m:
            cur_class = m.group(1)
            classes.setdefault(cur_class, set())
            continue
        if not in_defs or cur_class is None:
            continue
        m = re.match(r"^\s*name\s*:\s*'([^']*)'", line)
        if m:
            cur_meth = m.group(1)
            continue
        m = re.match(r"^\s*type\s*:\s*'\((.*)\)(.*)'", line)
        if m and cur_meth:
            classes[cur_class].add(f'{cur_meth}({m.group(1)}){m.group(2)}')
            cur_meth = None
    return classes


JAVA_TO_DESCRIPTOR = {
    'void': 'V', 'boolean': 'Z', 'byte': 'B', 'char': 'C', 'short': 'S',
    'int': 'I', 'long': 'J', 'float': 'F', 'double': 'D',
}


# 全局：简单类名 → 完全限定类名（如 View -> android.view.View）
KNOWN = {}


def desc_of(jtype, simple_names):
    jtype = jtype.strip()
    # 泛型擦除：List<Foo> -> List
    if '<' in jtype:
        jtype = jtype[:jtype.index('<')]
    if jtype in JAVA_TO_DESCRIPTOR:
        return JAVA_TO_DESCRIPTOR[jtype]
    if jtype.startswith('android.') or jtype.startswith('java.') \
       or jtype.startswith('androidx.') or jtype.startswith('kotlin'):
        return 'L' + jtype.replace('.', '/') + ';'
    if jtype in simple_names:                 # 同包内的简单类名（最精确）
        v = simple_names[jtype]
        # 嵌套类：a.b.Outer.Inner → a/b/Outer$Inner
        parts = v.split('.')
        if len(parts) > 2:
            v = '.'.join(parts[:-2]) + '.' + parts[-2] + '$' + parts[-1]
        return 'L' + v.replace('.', '/') + ';'
    if jtype in KNOWN and KNOWN[jtype]:      # 真机索引里的全限定名
        return 'L' + KNOWN[jtype].replace('.', '/') + ';'
    return 'L' + jtype.replace('.', '/') + ';'      # 尽力而为


def parse_stub(path):
    """返回 (包名, [(方法名, 参数描述符列表, 返回描述符), ...])"""
    src = open(path, encoding='utf-8').read()
    pkg = re.search(r'^package\s+([\w.]+);', src, re.M)
    pkg = pkg.group(1) if pkg else ''
    simple = {}
    for cm in re.finditer(r'^(?:public\s+)?(?:static\s+)?(?:abstract\s+)?(?:final\s+)?'
                          r'(?:class|interface)\s+(\w+)', src, re.M):
        simple[cm.group(1)] = pkg + '.' + cm.group(1)
    # 嵌套类记成 Outer$Inner
    for cm in re.finditer(r'(?:public\s+)?(?:static\s+)?(?:abstract\s+)?(?:final\s+)?'
                          r'(?:class|interface)\s+(\w+)\s*(?:extends|implements)[^{]*\{'
                          r'(.*?)\n\s*\}', src, re.S):
        outer = cm.group(1)
        for im in re.finditer(r'(?:class|interface)\s+(\w+)', cm.group(2)):
            simple[im.group(1)] = pkg + '.' + outer + '$' + im.group(1)
    methods = []
    for mm in re.finditer(r'^\s*public\s+(?:static\s+)?(?:abstract\s+)?'
                          r'(\w+(?:<[^>]*>)?)\s+(\w+)\s*\(([^)]*)\)\s*[;{]', src, re.M):
        ret, name, params = mm.group(1), mm.group(2), mm.group(3).strip()
        ptypes = []
        if params:
            for p in params.split(','):
                p = p.strip()
                if not p:
                    continue
                ptypes.append(desc_of(p.rsplit(' ', 1)[0], simple))
        methods.append((name, ptypes, desc_of(ret, simple)))
    return pkg, simple, methods


def main():
    args = sys.argv[1:]
    if not args:
        args = sorted(os.path.join('/tmp/fw', f)
                      for f in os.listdir('/tmp/fw')
                      if f.endswith('.dex')) if os.path.isdir('/tmp/fw') else []
    if not args:
        print('找不到 dex。先执行：')
        print('  adb pull /system/framework/framework.jar /tmp/framework.jar')
        print('  cd /tmp && mkdir -p fw && cd fw && unzip -q -o ../framework.jar "*.dex"')
        return 2
    real = {}
    for dex in args:
        print(f'解析: {dex}')
        m = build_real_map(dex)
        for c, s in m.items():
            real.setdefault(c, set()).update(s)
    print(f'真机类定义: {len(real)}（来自 {len(args)} 个 dex）')

    # 从真机签名里反查「简单类名 → 全限定名」索引
    import collections
    cnt = collections.Counter()
    for c, ms in real.items():
        base = c[1:-1].split('/')[-1].split('$')[-1]
        cnt[base] += 1
        for sig in ms:
            for t in re.findall(r'L([\w/$]+);', sig):
                b = t.split('/')[-1].split('$')[-1]
                cnt[b] += 1
    for k, v in cnt.most_common():
        KNOWN.setdefault(k, None)
    # 精确映射：从签名里的类型串里找全限定名
    full = {}
    for c, ms in real.items():
        base = c[1:-1].split('/')[-1].split('$')[-1]
        full.setdefault(base, c[1:-1].replace('.', '/'))
        for sig in ms:
            for t in re.findall(r'L([\w/$]+);', sig):
                b = t.split('/')[-1].split('$')[-1]
                full.setdefault(b, t)
    for k, v in full.items():
        KNOWN[k] = v

    # 再扫一遍所有 stub，收集「简单类名 → 全限定名」
    for dp, _, fs in os.walk(STUB):
        for fn in fs:
            if not fn.endswith('.java'):
                continue
            p = os.path.join(dp, fn)
            pkg, simple, methods = parse_stub(p)
            base = os.path.splitext(fn)[0]
            if base in simple and pkg.startswith('android'):
                KNOWN[base] = pkg + '.' + base

    bad, checked, skipped = [], 0, 0
    for dp, _, fs in os.walk(STUB):
        for fn in fs:
            if not fn.endswith('.java'):
                continue
            p = os.path.join(dp, fn)
            pkg, simple, methods = parse_stub(p)
            if not pkg.startswith('android'):
                continue          # 注入器自己的类不校验
            # 主类名 = 与文件名同名的那个 class（内部类另算）
            base = os.path.splitext(fn)[0]
            if base not in simple:
                continue
            cls = 'L' + pkg.replace('.', '/') + '/' + base + ';'
            for (name, ptypes, rtype) in methods:
                sig = f'{name}({"".join(ptypes)}){rtype}'
                checked += 1
                if cls not in real:
                    skipped += 1
                    continue
                if sig in real[cls]:
                    continue
                # 找同名方法的其它签名
                alts = sorted(x for x in real[cls] if x.startswith(name + '('))
                if alts:
                    bad.append((cls, sig, alts))
                else:
                    bad.append((cls, sig, ['<该类无此方法>']))

    print(f'\n校验 stub 方法 {checked} 个（真机类中可校验 {checked-skipped} 个）')
    if not bad:
        print('✓ 所有 stub 方法签名与真机一致')
        return 0
    print(f'✗ 发现 {len(bad)} 处不一致：\n')
    for cls, sig, alts in bad:
        print(f'  {cls}')
        print(f'    stub : {sig}')
        for a in alts[:4]:
            print(f'    真机 : {a}')
        print()
    return 1


if __name__ == '__main__':
    sys.exit(main())
