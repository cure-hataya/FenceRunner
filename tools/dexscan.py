#!/usr/bin/env python3
"""最小 DEX 解析器：提取字符串、类/方法/字段索引，供静态核对。"""
import struct, glob, sys, json, os
from collections import defaultdict

def uleb(b, off):
    r = 0; s = 0
    while True:
        x = b[off]; off += 1
        r |= (x & 0x7f) << s
        if not (x & 0x80): break
        s += 7
    return r, off

def mutf8(b, off):
    n, off = uleb(b, off)  # UTF-16 code unit count
    units = []
    while len(units) < n:
        c = b[off]; off += 1
        if c < 0x80:
            units.append(c)
        elif c & 0xE0 == 0xC0:
            c2 = b[off]; off += 1
            units.append(((c & 0x1f) << 6) | (c2 & 0x3f))
        elif c & 0xF0 == 0xE0:
            c2 = b[off]; c3 = b[off+1]; off += 2
            units.append(((c & 0x0f) << 12) | ((c2 & 0x3f) << 6) | (c3 & 0x3f))
        elif c & 0xF8 == 0xF0:
            c2 = b[off]; c3 = b[off+1]; c4 = b[off+2]; off += 3
            cp = ((c & 0x07) << 18) | ((c2 & 0x3f) << 12) | ((c3 & 0x3f) << 6) | (c4 & 0x3f)
            cp -= 0x10000
            units.append(0xD800 | (cp >> 10)); units.append(0xDC00 | (cp & 0x3ff))
    return ''.join(chr(u) for u in units)

class Dex:
    def __init__(self, path):
        self.b = open(path, 'rb').read(); b = self.b
        (ss, so) = struct.unpack_from('<II', b, 0x38)
        (ts, to) = struct.unpack_from('<II', b, 0x40)
        (ps, po) = struct.unpack_from('<II', b, 0x48)
        (fs, fo) = struct.unpack_from('<II', b, 0x50)
        (ms, mo) = struct.unpack_from('<II', b, 0x58)
        (cs, co) = struct.unpack_from('<II', b, 0x60)
        self.ss, self.strings = ss, [mutf8(b, struct.unpack_from('<I', b, so+4*i)[0]) for i in range(ss)]
        self.types = [self.strings[struct.unpack_from('<I', b, to+4*i)[0]] for i in range(ts)]
        self.fields = []
        for i in range(fs):
            ci, ti, ni = struct.unpack_from('<HHI', b, fo+8*i)
            self.fields.append((self.types[ci], self.types[ti], self.strings[ni]))
        self.methods = []
        for i in range(ms):
            ci, pi, ni = struct.unpack_from('<HHI', b, mo+8*i)
            self.methods.append((self.types[ci], self.strings[ni], pi))
        self.classes = []
        for i in range(cs):
            ci, af, sup, itf, sf, ann, cdo, svo = struct.unpack_from('<IIIIIIII', b, co+32*i)
            self.classes.append((self.types[ci], self.types[sup] if sup != 0xffffffff else None, cdo, svo))
        self.class_by_name = {c[0]: c for c in self.classes}

    def method_names(self, cls):
        """返回 (类名, 方法名, code_off) 列表"""
        b = self.b; out = []
        c = self.class_by_name.get(cls)
        if not c: return out
        cdo = c[2]
        if not cdo: return out
        sf, off = uleb(b, cdo)
        ifa, off = uleb(b, off)
        dm, off = uleb(b, off)
        vm, off = uleb(b, off)
        for _ in range(sf+ifa):
            _, off = uleb(b, off); _, off = uleb(b, off); _, off = uleb(b, off)
        prev = 0
        for _ in range(dm+vm):
            idx, off = uleb(b, off); _, off = uleb(b, off); co, off = uleb(b, off)
            prev += idx
            if prev < len(self.methods):
                mn = self.methods[prev][1]
                out.append((cls, mn, co))
        return out

if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'classes'
    all_classes = []; all_methods = []; all_strings = []
    dex_dir = os.environ.get('DEX_DIR', '/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify/dex')
    for fn in sorted(glob.glob(os.path.join(dex_dir, 'classes*.dex'))):
        d = Dex(fn)
        all_classes += [c[0] for c in d.classes]
        all_methods += [m[:2] for m in d.methods]
        all_strings += d.strings
    if mode == 'classes':
        pat = sys.argv[2] if len(sys.argv) > 2 else ''
        for c in sorted(set(all_classes)):
            if pat.lower() in c.lower(): print(c)
    elif mode == 'methods':
        pat = sys.argv[2] if len(sys.argv) > 2 else ''
        for c, m in sorted(set(all_methods)):
            if pat.lower() in (c+'->'+m).lower(): print(f'{c}->{m}')
    elif mode == 'strings':
        pat = sys.argv[2] if len(sys.argv) > 2 else ''
        for s in all_strings:
            if pat.lower() in s.lower(): print(repr(s))
