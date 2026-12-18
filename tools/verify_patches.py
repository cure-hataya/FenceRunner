#!/usr/bin/env python3
"""
补丁可复现性验证器
==================

回答一个问题：**仓库里的 patches/ 能否在干净的原始 APK 上重现出发布版 APK 的补丁结果？**

流程：
  1. apktool d  原始 APK        → 临时目录 clean
  2. apply_all.py 打补丁到 clean
  3. apktool d  基准（发布版）APK → 临时目录 truth
  4. 逐个 smali 文件比对 clean 与 truth
  5. 报告一致 / 不一致（给出首个差异行）

用法：
  python3 tools/verify_patches.py --apk 原版.apk --truth 发布版.apk \
      [--java /path/to/java] [--apktool /path/to/apktool-cli.jar] [--keep]

退出码：0 = 全部一致；1 = 有差异或执行失败。
"""
import argparse
import difflib
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PATCHES = os.path.join(REPO, 'patches')


def find_java(explicit):
    if explicit:
        return explicit
    for cand in ('/opt/homebrew/opt/openjdk/bin/java',
                 '/usr/libexec/java_home'):
        if os.path.isfile(cand):
            return cand
    p = shutil.which('java')
    return p


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def decompile(java, apktool, apk, out):
    """apktool d，返回 smali 根目录"""
    r = run([java, '-jar', apktool, 'd', '-f', '-o', out, apk])
    if r.returncode != 0:
        print(r.stdout[-2000:])
        print(r.stderr[-2000:])
        raise SystemExit('apktool d 失败: %s' % apk)
    return out


def apply_patches(smali_dir):
    env = dict(os.environ)
    env['SMALI_DIR'] = smali_dir
    r = run([sys.executable, os.path.join(PATCHES, 'apply_all.py')],
            cwd=REPO, env=env)
    sys.stdout.write(r.stdout[-4000:])
    sys.stdout.write(r.stderr[-2000:])
    return r.returncode == 0


def collect(smali_root):
    """收集所有 smali 文件 → {相对路径: 内容}"""
    out = {}
    for dp, _, fs in os.walk(smali_root):
        for fn in fs:
            if not fn.endswith('.smali'):
                continue
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, smali_root)
            try:
                out[rel] = open(p, encoding='utf-8', errors='replace').read()
            except Exception:
                pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apk', required=True, help='原始（未打补丁）APK')
    ap.add_argument('--truth', required=True, help='基准（发布版/已打补丁）APK')
    ap.add_argument('--java', default=None)
    ap.add_argument('--apktool', default=None)
    ap.add_argument('--keep', action='store_true', help='保留临时目录')
    args = ap.parse_args()

    java = find_java(args.java)
    if not java:
        raise SystemExit('找不到 java，请用 --java 指定')
    apktool = args.apktool
    if not apktool:
        for cand in (os.path.join(REPO, 'tools', 'apktool-cli.jar'),
                     os.path.join(os.path.dirname(REPO), 'rdxq_verify',
                                  'tools', 'apktool-cli.jar')):
            if os.path.isfile(cand):
                apktool = cand
                break
    if not apktool or not os.path.isfile(apktool):
        raise SystemExit('找不到 apktool-cli.jar，请用 --apktool 指定'
                         '（可先跑 bash tools/fetch_toolchain.sh）')

    tmp = tempfile.mkdtemp(prefix='fr_verify_')
    clean = os.path.join(tmp, 'clean')
    truth = os.path.join(tmp, 'truth')
    try:
        print('== 1/4 反编译原始 APK ==')
        decompile(java, apktool, args.apk, clean)
        print('   %d 个 smali' % sum(1 for _ in collect(clean)))

        print('== 2/4 应用补丁 ==')
        ok = apply_patches(clean)
        if not ok:
            print('   ✗ 补丁应用存在失败项（详见上方输出）')

        print('== 3/4 反编译基准 APK ==')
        decompile(java, apktool, args.truth, truth)

        print('== 4/4 逐文件比对 ==')
        a = collect(clean)
        b = collect(truth)
        only_a = sorted(set(a) - set(b))
        only_b = sorted(set(b) - set(a))
        same = diff = 0
        bad = []
        for rel in sorted(set(a) & set(b)):
            if a[rel] == b[rel]:
                same += 1
            else:
                diff += 1
                bad.append(rel)
        print('   一致 %d 个文件，不一致 %d 个文件' % (same, diff))
        if only_a:
            print('   仅在补丁结果中: %d 个' % len(only_a))
        for r in only_a[:5]:
            print('     - %s' % r)
        if only_b:
            print('   仅在基准中: %d 个' % len(only_b))
            for r in only_b[:5]:
                print('     - %s' % r)
        for rel in bad[:5]:
            print('\n   ✗ %s' % rel)
            d = list(difflib.unified_diff(
                b[rel].split('\n'), a[rel].split('\n'),
                fromfile='truth(基准)', tofile='clean(补丁结果)', lineterm='', n=2))
            for line in d[:24]:
                print('     %s' % line)
        if diff == 0 and not only_a and not only_b:
            print('\n✅ 完全可复现：补丁结果与基准 APK 逐字节一致')
            return 0
        print('\n❌ 存在差异，仓库的补丁无法完全重现基准')
        return 1
    finally:
        if args.keep:
            print('\n临时目录保留: %s' % tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
