"""
自动生成：对 smali_classes3/com/example/xyp/location/AppLocation.smali 的补丁
共 2 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/example/xyp/location/AppLocation.smali'

PATCHES = [
    (
        # 插入内容
        '    # [AutoBrush] 强制 isMock = false。',
        '    # App 里有多处直接读这个字段（含 getter），任一处为 true 都会：',
        '    #   · LocationManager.setError(-0x3ee, "检测到模拟定位") → 定位流程中止，里程不累计',
        '    #   · AppLocationWarmup 报同错',
        '    #   · RuntimeCheatMonitor 记 MOCK_LOCATION 作弊事件',
        '    #   · LocationForegroundService.markAntiCheatViolation → 直接判定成绩违规',
        '    # 我们用的是系统级 mock location（provider 已替换），系统必然标记 isMock，',
        '    # 所以在这里统一抹平。',
        # 锚点（插入到这一行之前）
        '    const/4 v1, 0x0',
    ),
    (
        # 插入内容
        '    # [AutoBrush] 恒返回 false：见构造函数处的说明',
        # 锚点（插入到这一行之前）
        '    const/4 v0, 0x0',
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
