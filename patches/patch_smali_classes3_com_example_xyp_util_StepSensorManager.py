"""
自动生成：对 smali_classes3/com/example/xyp/util/StepSensorManager.smali 的补丁
共 1 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/example/xyp/util/StepSensorManager.smali'

PATCHES = [
    (
        # 插入内容
        '    # [AutoBrush] 注入步数（>=0 覆盖，<0 走原逻辑）',
        '    # 比较用的 wide 寄存器对必须用 v4/v5：本方法 .locals 较小，',
        '    # v2 会被 const-wide 连带覆盖 v3（= p0/this），导致未启用时 NPE。',
        '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->currentSteps()J',
        # 锚点（插入到这一行之前）
        '    move-result-wide v0',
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
        if anchor and anchor in text:
            text = text.replace(anchor, blob + '\n' + anchor, 1)
            applied += 1
        else:
            print('锚点未找到，补丁未应用: %s' % anchor[:70])
            return 1
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    print('已应用 %d/%d 处补丁 → %s' % (applied, len(PATCHES), REL))
    return 0


if __name__ == '__main__':
    sys.exit(main())
