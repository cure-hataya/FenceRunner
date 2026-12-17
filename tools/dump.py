import struct, glob, sys
sys.path.insert(0,'/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify')
from dexscan import Dex

def show(cls_pat, meth_pat=''):
    seen=set()
    for fn in sorted(glob.glob('/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify/dex/classes*.dex')):
        d=Dex(fn); d.po=struct.unpack_from('<I',d.b,0x4c)[0]
        for fcls,ftype,fname in d.fields:
            if cls_pat.lower() in fcls.lower() and (not meth_pat or meth_pat.lower() in fname.lower()):
                k=('F',fcls,fname,ftype)
                if k not in seen: seen.add(k); print(f'  FIELD {fname}: {ftype}')
        for i,(cls,mn,pi) in enumerate(d.methods):
            if cls_pat.lower() in cls.lower() and (not meth_pat or meth_pat.lower() in mn.lower()):
                if mn.startswith('component') or mn.startswith('get') or mn==mn:
                    si,ri,po=struct.unpack_from('<III',d.b,d.po+12*pi)
                    ret=d.types[ri]; ps=[]
                    if po:
                        n=struct.unpack_from('<I',d.b,po)[0]
                        ps=[d.types[struct.unpack_from('<H',d.b,po+4+2*k)[0]] for k in range(n)]
                    k=('M',cls,mn,tuple(ps),ret)
                    if k in seen: continue
                    seen.add(k)
                    if '$' in mn or mn.startswith('access') or mn.startswith('$r8'): continue
                    print(f'  {mn}({",".join(ps)}): {ret}')

for arg in sys.argv[1:]:
    print(f'===== {arg} =====')
    show(arg)
