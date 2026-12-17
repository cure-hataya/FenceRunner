"""
自动生成：对 smali_classes3/com/example/xyp/network/campus/run/CampusRunCoreManager.smali 的补丁
共 1 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/example/xyp/network/campus/run/CampusRunCoreManager.smali'

PATCHES = [
    (
        # 插入内容
        [
            '    # [AutoBrush] 捕获反作弊策略（步频/检测/人脸/中断）',
            '    invoke-static {v0}, Lcom/autobrush/inject/AutoBrushPolicy;->captureAntiCheatPolicy(Ljava/lang/Object;)V',
            '',
        ],
        # 锚点（插入到这一行之前）
        ['    if-eqz v0, :cond_7', '', '    invoke-static {v2}, Lcom/example/xyp/network/campus/offline/OfflineRunLifecycleKt;->asOfflineSession(Lcom/example/xyp/network/campus/run/CampusPersistedRunState;)Lcom/example/xyp/network/campus/repository/CampusRunSession;', ''],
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
