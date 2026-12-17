#!/usr/bin/env python3
"""从指定类的所有方法 code_item 提取常量（const*/const-string），以核对报告数值。"""
import struct, glob, sys
sys.path.insert(0, '/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify')
from dexscan import Dex, uleb

def insns_consts(b, code_off):
    regs, ins, outs, tries, dbg, insns_size = struct.unpack_from('<HHHHII', b, code_off)
    p = code_off + 16
    end = p + insns_size * 2
    out = []
    while p + 2 <= end:
        try:
            w = struct.unpack_from('<H', b, p)[0]
        except struct.error:
            break
        op = w & 0xff
        hi = w >> 8
        # 12x: const/4 vAA, #+BB (signed nibble)
        if op == 0x12:
            out.append(('const/4', hi & 0x0f if (hi & 0x0f) < 8 else (hi & 0x0f) - 16)); p += 2
        elif op in (0x13, 0x16):  # const/16, const-wide/16
            v = struct.unpack_from('<h', b, p+2)[0]; out.append((('const/16' if op==0x13 else 'const-wide/16'), v)); p += 4
        elif op in (0x14, 0x17):  # const, const-wide/32 (32-bit)
            v = struct.unpack_from('<i', b, p+2)[0]; out.append((('const' if op==0x14 else 'const-wide/32'), v)); p += 6
        elif op in (0x15, 0x18):  # const/high16, const-wide/high16 -> float/double bits
            bits = struct.unpack_from('<H', b, p+2)[0] << 16
            if op == 0x15:
                out.append(('const/high16', struct.unpack('<f', struct.pack('<I', bits))[0]))
            else:
                out.append(('const-wide/high16', struct.unpack('<d', struct.pack('<Q', bits))[0]))
            p += 4
        elif op == 0x1a:  # const-string
            si = struct.unpack_from('<H', b, p+2)[0]; out.append(('const-string', si)); p += 4
        elif op == 0x1b:  # const-string/jumbo
            si = struct.unpack_from('<I', b, p+2)[0]; out.append(('const-string', si)); p += 6
        elif op == 0x6f or op == 0x70 or op == 0x71:  # invoke-{virtual,direct,static} 45x
            p += 6
        elif op == 0x1c or op == 0x1d:  # const-class / monitor-enter
            p += 4
        else:
            # 用简单的宽度表推进
            fmt = op_width.get(op)
            p += 2 if fmt is None else fmt
    return out

# 常见指令宽度（字节）
op_width = {}
for o in [0x00,0x01,0x02,0x03,0x04,0x05,0x06,0x07,0x08,0x09,0x0a,0x0b,0x0c,0x0d,0x0e,0x0f,
          0x10,0x11,0x1c,0x1d,0x1e,0x1f,0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,0x28,0x29,0x2a,0x2b,0x2c,0x2d,
          0x2e,0x2f,0x30,0x31,0x32,0x33,0x34,0x35,0x36,0x37,0x38,0x39,0x3a,0x3b,0x3c,0x3d,0x3e,0x3f,
          0x40,0x41,0x42,0x43,0x44,0x45,0x46,0x47,0x48,0x49,0x4a,0x4b,0x4c,0x4d,0x4e,0x4f]:
    op_width[o] = 2
for o in [0x52,0x53,0x54,0x55,0x56,0x57,0x58,0x59,0x5a,0x5b,0x5c,0x5d,0x5e,0x5f,
          0x60,0x61,0x62,0x63,0x64,0x65,0x66,0x67,0x68,0x69,0x6a,0x6b,0x6c,0x6d,0x6e,
          0x72,0x73,0x74,0x75,0x76,0x77,0x78,0x79,0x7a,0x7b,0x7c,0x7d,0x7e,0x7f,
          0x80,0x81,0x82,0x83,0x84,0x85,0x86,0x87,0x88,0x89,0x8a,0x8b,0x8c,0x8d,0x8e,0x8f]:
    op_width[o] = 4
for o in [0x1a,0x1c,0x1f,0x20,0x21,0x22,0x23,0x24,0x25,0x26,0x27,0x28,0x29,0x2a,0x2b,0x2c,0x2d,
          0x31,0x32,0x33,0x34,0x35,0x36,0x37,0x38,0x39,0x3a,0x3b,0x3c,0x3d,0x3e,0x3f,
          0x44,0x45,0x46,0x47,0x48,0x49,0x4a,0x4b,0x4c,0x4d,0x4e,0x4f]:
    op_width[o] = 4
for o in [0x6f,0x70,0x71,0x14,0x17,0x1b,0x35,0x36,0x37,0x3c,0x3d,0x3e]:
    op_width[o] = 6

cls = sys.argv[1]
for fn in sorted(glob.glob('/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify/dex/classes*.dex')):
    d = Dex(fn)
    ms = d.method_names(cls)
    if not ms: continue
    print(f'### {fn.split("/")[-1]}  methods={len(ms)}')
    for c, mn, coff in ms:
        if not coff: continue
        cs = insns_consts(d.b, coff)
        # 数值常量 + 字符串
        nums = [(k,v) for k,v in cs if k.startswith('const/') or k.startswith('const-wide/') or k=='const']
        strs = [d.strings[v] for k,v in cs if k=='const-string' and v < len(d.strings)]
        interesting = []
        for k,v in nums:
            if isinstance(v,float):
                if v != 0.0 and abs(v) < 1e12: interesting.append(f'{k}={v}')
            elif isinstance(v,int) and v != 0:
                interesting.append(f'{k}={v}')
        if interesting or strs:
            print(f'  [{mn}]')
            if interesting: print('    数值:', ', '.join(dict.fromkeys(interesting))[:400])
            if strs: print('    字符串:', ', '.join(repr(s) for s in dict.fromkeys(strs))[:400])
