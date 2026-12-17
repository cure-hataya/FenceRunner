"""
自动生成：对 smali_classes3/com/example/xyp/location/LocationManager.smali 的补丁
共 3 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/example/xyp/location/LocationManager.smali'

PATCHES = [
    (
        # 插入内容
        [
            '    # [AutoBrush] 去掉 running 检查。',
            '    # 原逻辑：running=false（未授予定位权限，或系统 GPS 开关关闭）时直接丢弃定位。',
            '    # 此时 App 根本不会订阅 GPS、不会有真实定位进来，所以放行是安全的——',
            '    # 只会让注入器伪造的定位被正常处理（坐标转换、围栏判定、地图显示都生效）。',
            '    if-nez v0, :autobrush_running_ok',
            '',
            '    :autobrush_running_ok',
            '',
        ],
        # 锚点（插入到这一行之前）
        ['    invoke-direct/range {p0 .. p1}, Lcom/example/xyp/location/LocationManager;->isValidPlatformLocation(Landroid/location/Location;)Z', '', '    move-result v0', ''],
    ),
    (
        # 插入内容
        [
            '    # [AutoBrush] 放行定位权限检查。',
            '    # 原逻辑：无精确定位权限时 setError(-1003, "缺少精确定位权限") 并 return，',
            '    # running 不置 true，App 拿不到任何定位。',
            '    # 定位由 mock provider / 注入提供，不依赖系统权限。',
            '    goto :cond_2',
            '',
        ],
        # 锚点（插入到这一行之前）
        ['    .line 138', '    const-string p1, "\\u7f3a\\u5c11\\u7cbe\\u786e\\u5b9a\\u4f4d\\u6743\\u9650"', '', '    invoke-direct {p0, v10, p1}, Lcom/example/xyp/location/LocationManager;->setError(ILjava/lang/String;)V'],
    ),
    (
        # 插入内容
        [
            '    # [AutoBrush] 放行 GPS 可用性检查。',
            '    # 原逻辑：系统 GPS 开关关闭（或被 mock provider 替换后未 enable）时',
            '    # 直接 setError(-1004, "卫星定位不可用") 并 return，running 不置 true，',
            '    # App 从此拿不到任何定位。',
            '    # 我们已经用 mock provider / 注入提供了定位来源，这里必须继续往下走。',
            '    goto :cond_3',
            '',
        ],
        # 锚点（插入到这一行之前）
        ['    .line 142', '    const-string p1, "\\u536b\\u661f\\u5b9a\\u4f4d\\u4e0d\\u53ef\\u7528"', '', '    const/16 p2, -0x3ec'],
    ),
]


def main():
    path = os.path.join(TARGET, REL)
    if not os.path.exists(path):
        print('找不到 %s' % path)
        return 1
    with open(path, encoding='utf-8') as f:
        text = f.read()
    applied = 0
    for block, anchor in PATCHES:
        blob = '\n'.join(block)
        if blob in text:
            continue          # 已打过补丁
        ctx = '\n'.join(anchor)
        if ctx and ctx in text:
            text = text.replace(ctx, blob + '\n' + ctx, 1)
            applied += 1
        else:
            print('锚点未找到，补丁未应用:\n' + ctx[:400])
            return 1
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    print('已应用 %d/%d 处补丁 → %s' % (applied, len(PATCHES), REL))
    return 0


if __name__ == '__main__':
    sys.exit(main())
