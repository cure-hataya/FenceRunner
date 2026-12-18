"""
方法级替换补丁：对 smali_classes3/com/example/xyp/location/AppLocation.smali 的方法
    public final isMock()Z

由 gen_method_patches.py 从基准版本生成，请勿手工编辑。

与插入式补丁的区别：smali 标签是方法内作用域，整段替换后方法内标签自洽，
因此不依赖任何跨方法的标签编号，可直接作用于干净的原始反编译产物。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')
REL = 'smali_classes3/com/example/xyp/location/AppLocation.smali'

METHOD_PATCHES = [
    (
        'public final isMock()Z',
        [
            '    .locals 1',
            '',
            '    .line 19',
            '    const/4 v0, 0x0',
            '',
            '    return v0',
        ],
    ),
]


def main():
    path = os.path.join(TARGET, REL)
    if not os.path.exists(path):
        print('找不到 %s' % path)
        return 1
    with open(path, encoding='utf-8') as f:
        lines = f.read().split('\n')

    applied = 0
    for sig, body in METHOD_PATCHES:
        # 定位 .method 行
        start = None
        for idx, L in enumerate(lines):
            if L.strip().startswith('.method') and sig in L:
                start = idx
                break
        if start is None:
            print('方法未找到: %s' % sig)
            return 1
        end = None
        for idx in range(start + 1, len(lines)):
            if lines[idx].strip().startswith('.end method'):
                end = idx
                break
        if end is None:
            print('方法结束未找到: %s' % sig)
            return 1
        # 替换方法体（保留 .method 行与 .end method 行）
        new = lines[:start + 1] + list(body) + lines[end:]
        if new == lines:
            continue                       # 已经是目标状态
        lines = new
        applied += 1

    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print('已替换 %d/%d 个方法 → %s' % (applied, len(METHOD_PATCHES), REL))
    return 0


if __name__ == '__main__':
    sys.exit(main())
