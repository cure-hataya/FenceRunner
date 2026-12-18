#!/usr/bin/env python3
"""
smali 语义比对器（CFG 归一化）

为什么需要它
------------
比对「打过补丁的 smali」和「从已发布 APK 反解出来的 smali」时，原始文本差异
绝大多数是噪声：
  · 注释 —— 注释不进 DEX，反解后必然消失
  · .line 指令 —— 来自 DEX 调试信息，行号会随插入而偏移
  · 标签名 —— 汇编器会按出现顺序重新编号（:cond_0 → :cond_9）
真正需要关注的只有：指令序列本身、分支目标、以及 .locals 这类寄存器声明。

本工具把每个方法解析成「指令 + 分支目标指令序号」的序列，
标签名被彻底消解，因此两份文件只要控制流等价就判定为一致。

用法：
  python3 tools/cmp_smali.py <目录A> <目录B> [--only <子串>] [--max N]
"""
import argparse
import os
import re
import sys

LABEL_DEF = re.compile(r'^:\S+')
BRANCH = re.compile(r'(:\S+)')
# 只保留真正影响语义的指令（去掉 .line/.local/.prologue 等调试信息）
SKIP = ('.line', '.local', '.prologue', '.param', '.end local', '.restart local')


def methods(lines):
    """把 smali 文本切成 {方法签名: [指令行]}，方法内含标签定义行"""
    out = []
    cur_name = None
    cur = []
    for L in lines:
        s = L.strip()
        if s.startswith('.method'):
            cur_name = s
            cur = []
            continue
        if s.startswith('.end method'):
            if cur_name is not None:
                out.append((cur_name, cur))
            cur_name = None
            cur = []
            continue
        if cur_name is None:
            continue
        if s.startswith('#') or not s:
            continue
        if any(s.startswith(k) for k in SKIP):
            continue
        cur.append(s)
    return out


def normalize(instrs):
    """把分支标签替换成目标指令序号，返回可比较序列"""
    # 第一遍：标签 → 指令序号
    idx = {}
    n = 0
    for s in instrs:
        if LABEL_DEF.match(s):
            idx[s[:-1]] = n
        else:
            n += 1
    out = []
    for s in instrs:
        if LABEL_DEF.match(s):
            continue                      # 标签定义本身不参与比较
        s2 = BRANCH.sub(lambda m: '@%d' % idx.get(m.group(1)[1:], -1), s)
        out.append(s2)
    return out


def collect(root):
    """收集目录下所有 smali → {相对路径: {方法签名: 归一化指令序列}}"""
    out = {}
    for dp, _, fs in os.walk(root):
        for fn in fs:
            if not fn.endswith('.smali'):
                continue
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, root)
            try:
                lines = open(p, encoding='utf-8', errors='replace').read().split('\n')
            except Exception:
                continue
            out[rel] = {sig: normalize(body) for sig, body in methods(lines)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('a')
    ap.add_argument('b')
    ap.add_argument('--only', default=None, help='只比对路径含该子串的文件')
    ap.add_argument('--max', type=int, default=12, help='每个文件最多显示多少处差异')
    args = ap.parse_args()

    A = collect(args.a)
    B = collect(args.b)
    common = sorted(set(A) & set(B))
    if args.only:
        common = [f for f in common if args.only in f]

    same = 0
    diffs = []
    for rel in common:
        ma, mb = A[rel], B[rel]
        keys = set(ma) | set(mb)
        bad = []
        for k in sorted(keys):
            if ma.get(k) != mb.get(k):
                bad.append(k)
        if bad:
            diffs.append((rel, bad, ma, mb))
        else:
            same += 1

    print('  语义一致: %d / %d 个文件' % (same, len(common)))
    for rel, bad, ma, mb in diffs:
        print('\n  ✗ %s  （%d 个方法有差异）' % (rel, len(bad)))
        for k in bad[:args.max]:
            print('      方法: %s' % k[:88])
            xa, xb = ma.get(k, []), mb.get(k, [])
            for i in range(min(len(xa), len(xb))):
                if xa[i] != xb[i]:
                    print('        A: %s' % xa[i][:84])
                    print('        B: %s' % xb[i][:84])
                    break
            else:
                print('        长度不同 A=%d B=%d' % (len(xa), len(xb)))
                if len(xa) < len(xb) and xa:
                    print('        A 末: %s' % xa[-1][:84])
                if len(xb) < len(xb):
                    pass
                if xb:
                    print('        B 末: %s' % xb[-1][:84])
    only_a = sorted(set(A) - set(B))
    only_b = sorted(set(B) - set(A))
    if only_a:
        print('\n  仅在 A 中: %d 个' % len(only_a))
    if only_b:
        print('\n  仅在 B 中: %d 个' % len(only_b))
    return 0 if not diffs else 1


if __name__ == '__main__':
    sys.exit(main())
