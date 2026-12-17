import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
scripts = sorted(f for f in os.listdir(HERE) if f.startswith('patch_') and f.endswith('.py'))
ok = fail = 0
for s in scripts:
    r = subprocess.run([sys.executable, os.path.join(HERE, s)])
    if r.returncode == 0:
        ok += 1
    else:
        fail += 1
print('\n完成：%d 成功 / %d 失败' % (ok, fail))
sys.exit(1 if fail else 0)
