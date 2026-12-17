"""
自动生成：对 smali_classes3/com/campus/run/MainActivity.smali 的补丁
共 2 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/campus/run/MainActivity.smali'

PATCHES = [
    (
        # 插入内容
        '    # [AutoBrush] 挂载应用内一键启停悬浮按钮',
        '    invoke-static {p0}, Lcom/autobrush/inject/AutoBrushUi;->attachButton(Landroid/app/Activity;)V',
        # 锚点（插入到这一行之前）
        '',
    ),
    (
        # 插入内容
        '    # [AutoBrush] 诊断：确认 smali 补丁确实生效（不依赖注入器任何其他逻辑）',
        # 锚点（插入到这一行之前）
        '    const-string v0, "AutoBrush-patched"',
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
