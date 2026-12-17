"""
自动生成：对 smali_classes3/com/example/xyp/location/LocationManager$locationListener$1.smali 的补丁
共 1 处插入。

由 gen_patches.py 从打过补丁的 smali 中提取，请勿手工编辑。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/example/xyp/location/LocationManager$locationListener$1.smali'

PATCHES = [
    (
        # 插入内容
        '    # [AutoBrush] 定位欺骗入口：把系统 GPS 坐标改写成轨迹上的伪造坐标。',
        '    # 改写后继续走原生链路（handlePlatformLocation 会做 GPS→GCJ02 转换），',
        '    # 这样地图显示、轨迹记录、围栏判定拿到的都是同一个伪造位置。',
        '    invoke-static {p1}, Lcom/autobrush/inject/AutoBrushSpoof;->spoof(Landroid/location/Location;)Z',
        # 锚点（插入到这一行之前）
        '',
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
