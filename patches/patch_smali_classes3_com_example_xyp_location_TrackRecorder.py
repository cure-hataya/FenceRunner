"""
自动生成：对 smali_classes3/com/example/xyp/location/TrackRecorder.smali 的补丁
共 2 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/example/xyp/location/TrackRecorder.smali'

PATCHES = [
    (
        # 插入内容
        [
            '    # [AutoBrush] 拦截真实定位：吞掉并返回 true',
            '    # 寄存器说明：invoke/return 只支持 v0-v15，故参数走 v48/v49（/range 形式），',
            '    # 返回值走 v0（此时方法尚未使用 v0，不与原代码冲突）。',
            '    move-object/from16 v48, p0',
            '    move-object/from16 v49, p1',
            '    invoke-static/range {v48 .. v49}, Lcom/autobrush/inject/AutoBrush;->intercept(Ljava/lang/Object;Ljava/lang/Object;)Z',
            '    move-result v0',
            '    if-eqz v0, :autobrush_skip_label',
            '    const/4 v0, 0x1',
            '    return v0',
            '    :autobrush_skip_label',
            '',
        ],
        # 锚点（插入到这一行之前）
        ['    move-object/from16 v1, p0', '', '    move-object/from16 v0, p2', ''],
    ),
    (
        # 插入内容
        [
            '    # [AutoBrush] 用户在 App 内结束跑步时，同步停止喂点',
            '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->onRunStopped()V',
            '',
        ],
        # 锚点（插入到这一行之前）
        ['    move-object/from16 v1, p0', '', '    const-string v0, "\\u8dd1\\u6b65\\u7ed3\\u675f\\uff0c\\u603b\\u8ddd\\u79bb: "', ''],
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
