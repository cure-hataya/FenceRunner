"""
自动生成：对 smali_classes3/com/campus/run/OfflineFaceVerifierKt.smali 的补丁
共 2 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/campus/run/OfflineFaceVerifierKt.smali'

PATCHES = [
    (
        # 插入内容
        [
            '    # [AutoBrush] 注入模式跳过"至少 2 帧"检查（否则直接抛异常）。',
            '    # 注意：注入路径必须继续走完后面的匹配循环再汇合到构造点，',
            '    # 直接 goto 到构造点会让 v2/v3/v4/v5 在汇合处变成 Undefined，',
            "    # dex verifier 会拒绝整个类（args to 'if' (Undefined,Imprecise Constant: N)）。",
            '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->isEnabled()Z',
            '    move-result v7',
            '    if-eqz v7, :autobrush_face_check_frames',
            '',
            '    goto :autobrush_face_loop_entry',
            '',
            '    :autobrush_face_check_frames',
            '    if-lt v0, v1, :cond_7',
            '',
        ],
        # 锚点（插入到这一行之前）
        ['    :autobrush_face_loop_entry', '', '    move-object v0, p0', ''],
    ),
    (
        # 插入内容
        [
            '    # [AutoBrush] 注入模式：直接返回 passed=true 的 decision。',
            '    # 由 Java 侧构造，避免在 smali 里写浮点字面量（const 浮点会产生',
            '    # imprecise constant，导致 dex verifier 拒绝整个类）。',
            '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->isEnabled()Z',
            '    move-result v8',
            '    if-eqz v8, :autobrush_face_orig',
            '',
            '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->buildPassedDecision()Ljava/lang/Object;',
            '    move-result-object v0',
            '    check-cast v0, Lcom/campus/run/OfflineIdentityDecision;',
            '    return-object v0',
            '',
            '    :autobrush_face_orig',
        ],
        # 锚点（插入到这一行之前）
        ['    if-lt v3, v1, :cond_6', '', '    goto :goto_5', ''],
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
