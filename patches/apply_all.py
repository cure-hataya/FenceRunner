import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run_dir(d):
    """应用某个目录下的全部 patch_*.py，返回 (成功数, 失败数)"""
    if not os.path.isdir(d):
        return 0, 0
    scripts = sorted(f for f in os.listdir(d)
                     if f.startswith('patch_') and f.endswith('.py'))
    ok = fail = 0
    for s in scripts:
        r = subprocess.run([sys.executable, os.path.join(d, s)])
        if r.returncode == 0:
            ok += 1
        else:
            fail += 1
    return ok, fail


# 第一层：插入式补丁（8 个文件，仅做插入）
ok1, fail1 = run_dir(HERE)
print('\n[插入式] %d 成功 / %d 失败' % (ok1, fail1))

# 第二层：方法级替换补丁（8 个文件，需要替换 .locals / 改写分支等）
ok2, fail2 = run_dir(os.path.join(HERE, 'method'))
print('[方法级] %d 成功 / %d 失败' % (ok2, fail2))

print('\n完成：%d 成功 / %d 失败' % (ok1 + ok2, fail1 + fail2))

# 第三层：AndroidManifest.xml 补丁（权限 + 静态接收器）
# 必须单独一步：改的是 manifest 而不是 smali，
# 且这两处是 Android 14 上「mock 权限」与「广播控制」能工作的前提。
mret = subprocess.run([sys.executable, os.path.join(HERE, 'manifest_patch.py')])
if mret.returncode != 0:
    print('manifest 补丁失败')
    sys.exit(1)

sys.exit(1 if (fail1 + fail2) else 0)
