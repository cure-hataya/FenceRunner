"""
自动生成：对 smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2$verifyResult$1$1.smali 的补丁
共 1 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2$verifyResult$1$1.smali'

PATCHES = [
    (
        # 插入内容
        [
            '    # [AutoBrush] 注入模式强制 decision=passed(true)；未启用时仅做 null 兜底',
            '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->isEnabled()Z',
            '    move-result v8',
            '    if-eqz v8, :autobrush_dec_keep',
            '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->passedDecision()Ljava/lang/Object;',
            '    move-result-object p1',
            '    :autobrush_dec_keep',
            '    if-nez p1, :autobrush_dec_ok2',
            '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->passedDecision()Ljava/lang/Object;',
            '    move-result-object p1',
            '    :autobrush_dec_ok2',
            '    check-cast p1, Lcom/campus/run/OfflineIdentityDecision;',
            '',
        ],
        # 锚点（插入到这一行之前）
        ['    .line 1056', '    iget-object v1, p0, Lcom/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2$verifyResult$1$1;->$faceFailureTracker:Lcom/campus/run/FaceVerificationFailureTracker;', '', '    invoke-virtual {v0}, Lcom/campus/run/OfflineFaceIdentity;->getPersonId()Ljava/lang/String;'],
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
