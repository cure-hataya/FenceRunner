"""
自动生成：对 smali_classes3/com/example/xyp/location/LocationForegroundService$startForegroundLocation$1.smali 的补丁
共 1 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/example/xyp/location/LocationForegroundService$startForegroundLocation$1.smali'

PATCHES = [
    (
        # 插入内容
        [
            '    # [AutoBrush] 捕获服务端下发的有效性规则（配速上下限/最低里程/需打卡数）',
            '    invoke-static {v6}, Lcom/autobrush/inject/AutoBrushPolicy;->captureValidityRule(Ljava/lang/Object;)V',
            '',
        ],
        # 锚点（插入到这一行之前）
        ['    if-eqz v6, :cond_2c', '', '    invoke-virtual {v6}, Lcom/example/xyp/network/campus/repository/CampusRunValidityRule;->getMinimumDistanceMeters()Ljava/lang/Double;', ''],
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
