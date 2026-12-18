#!/usr/bin/env python3
"""
DEX 反汇编工具（基于 androguard，纯 Python，无需 Java）。

用途：
  DEX_DIR=/path/to/dexs python3 dexdis.py classes <子串>     # 列出匹配的类
  DEX_DIR=/path/to/dexs python3 dexdis.py fields  <类名>      # 列出字段
  DEX_DIR=/path/to/dexs python3 dexdis.py method  <类名> <方法> # 反汇编单个方法
  DEX_DIR=/path/to/dexs python3 dexdis.py methods <类名>      # 列出方法
  DEX_DIR=/path/to/dexs python3 dexdis.py grep   <字符串>     # 在所有 dex 里搜字符串

dex 目录里放 classes*.dex（从 APK 里 unzip 出来即可）。
"""
import os
import sys
import glob

DEFAULT_DEX_DIR = os.environ.get(
    'DEX_DIR', '/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify/dex')


def _silence():
    """androguard 用 loguru 打大量 DEBUG，必须先静音。"""
    try:
        from loguru import logger
        logger.remove()
    except Exception:
        pass
    import logging
    logging.disable(logging.CRITICAL)


def load_all(dex_dir):
    """加载全部 classes*.dex，返回 DEX 对象列表。"""
    _silence()
    from androguard.core.dex import DEX
    files = sorted(glob.glob(os.path.join(dex_dir, 'classes*.dex')))
    if not files:
        sys.exit('DEX 目录 %s 下没有 classes*.dex' % dex_dir)
    out = []
    for f in files:
        with open(f, 'rb') as fh:
            out.append((os.path.basename(f), DEX(fh.read())))
    return out


def find_class(dexes, name):
    """按完整类名找类，name 可不含 L...; 前缀。"""
    want = name.strip('L;')
    # 第一轮：完全匹配；第二轮：子串匹配（避免 ComposableSingletons$MainActivityKt
    # 这类前缀相同的类抢先命中）
    for exact in (True, False):
        for src, d in dexes:
            for c in d.get_classes():
                cn = c.get_name()
                simple = cn.rsplit('/', 1)[-1].rstrip(';')
                if exact:
                    hit = (cn == name or cn.strip('L;') == want or simple == want)
                else:
                    hit = want in cn
                if hit:
                    return src, c
    return None, None


def fmt_field(f):
    return '  %-28s %s' % (f.get_name(), f.get_descriptor())


def disasm(method, max_lines=400):
    """反汇编方法，逐条打印指令。"""
    code = method.get_code()
    if code is None:
        print('    (无代码)')
        return
    bc = code.get_bc()
    lines = []
    for ins in bc.get_instructions():
        try:
            out = ins.get_output()
        except Exception:
            out = ''
        lines.append('    %-6s %s' % (ins.get_name(), out))
        if len(lines) >= max_lines:
            lines.append('    ... (截断)')
            break
    print('\n'.join(lines))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    mode = sys.argv[1]
    dexes = load_all(DEFAULT_DEX_DIR)

    if mode == 'classes':
        pat = sys.argv[2].lower()
        for src, d in dexes:
            for c in d.get_classes():
                if pat in c.get_name().lower():
                    print('  [%s] %s' % (src, c.get_name()))
        return 0

    if mode == 'findstr':
        # 反查：哪些方法引用了包含指定文本的字符串常量
        pat = sys.argv[2]
        for src, d in dexes:
            for c in d.get_classes():
                for m in c.get_methods():
                    code = m.get_code()
                    if code is None:
                        continue
                    try:
                        ins_list = list(code.get_bc().get_instructions())
                    except Exception:
                        continue
                    for ins in ins_list:
                        try:
                            out = ins.get_output()
                        except Exception:
                            continue
                        if pat in out:
                            print('  %-58s %s' % (c.get_name(), m.get_name()))
                            break
        return 0

    if mode == 'grep':
        pat = sys.argv[2]
        for src, d in dexes:
            for s in d.get_strings():
                if pat.lower() in s.lower():
                    print('  [%s] %r' % (src, s))
        return 0

    cls_name = sys.argv[2]
    src, c = find_class(dexes, cls_name)
    if c is None:
        print('  未找到类: %s' % cls_name)
        return 1

    if mode == 'fields':
        print('  === %s (%s) 字段 ===' % (c.get_name(), src))
        for f in c.get_fields():
            print(fmt_field(f))
        return 0

    if mode == 'methods':
        print('  === %s (%s) 方法 ===' % (c.get_name(), src))
        for m in c.get_methods():
            print('  %-58s %s' % (m.get_name(), m.get_descriptor()))
        return 0

    if mode == 'method':
        mname = sys.argv[3]
        print('  === %s.%s ===' % (c.get_name(), mname))
        found = False
        for m in c.get_methods():
            if m.get_name() == mname:
                found = True
                disasm(m)
        if not found:
            print('  未找到方法 %s' % mname)
            return 1
        return 0

    print('未知模式: %s' % mode)
    return 1


if __name__ == '__main__':
    sys.exit(main())
