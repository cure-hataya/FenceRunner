#!/usr/bin/env python3
"""提取 DEX 方法完整签名（含参数/返回类型），用于定位 Frida hook 点。"""
import struct, glob, sys
sys.path.insert(0, '/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify')
from dexscan import Dex, uleb

def proto_signature(d, pi):
    b = d.b
    shorty_i, ret_i, params_off = struct.unpack_from('<III', b, d.po + 12*pi)
    ret = d.types[ret_i]
    params = []
    if params_off:
        n = struct.unpack_from('<I', b, params_off)[0]
        for k in range(n):
            ti = struct.unpack_from('<H', b, params_off + 4 + 2*k)[0]
            params.append(d.types[ti])
    return ret, params

def find(d, cls_pat, meth_pat=''):
    out = []
    for i, (cls, mn, pi) in enumerate(d.methods):
        if cls_pat.lower() in cls.lower() and meth_pat.lower() in mn.lower():
            ret, params = proto_signature(d, pi)
            out.append((cls, mn, ret, params, i))
    return out

if __name__ == '__main__':
    cls_pat = sys.argv[1] if len(sys.argv) > 1 else ''
    meth_pat = sys.argv[2] if len(sys.argv) > 2 else ''
    seen = set()
    for fn in sorted(glob.glob('/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify/dex/classes*.dex')):
        d = Dex(fn)
        if not hasattr(d, 'po'):
            d.po = struct.unpack_from('<I', d.b, 0x4c)[0]
        for cls, mn, ret, params, idx in find(d, cls_pat, meth_pat):
            key = (cls, mn, ret, tuple(params))
            if key in seen: continue
            seen.add(key)
            ps = ', '.join(params)
            print(f'{fn.split("/")[-1]:15s} {cls}->{mn}({ps}): {ret}')
