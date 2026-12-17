"""
FenceRunner 目标配置。

换用其他校园跑类应用时，改这里即可（脚本会读取）。
patches/ 里的补丁点指向具体类名，换应用时需要重新定位这些类。

配置优先级：环境变量 > 本文件 > 默认值
"""
import os

# ── 目标应用 ────────────────────────────────────────────────
# 应用包名（用 adb shell pm list packages 确认）
TARGET_PKG = os.environ.get(
    'FR_TARGET_PKG', 'com.gscakids.campusrun.a8fe61b7491164303a149007e9fc18d05')

# 主 Activity（完整类名）
TARGET_ACTIVITY = os.environ.get(
    'FR_TARGET_ACTIVITY',
    TARGET_PKG + '.com.campus.run.MainActivity')

# 主 Activity 的简写（相对包名，用于 am start -n）
TARGET_ACTIVITY_SHORT = os.environ.get(
    'FR_TARGET_ACTIVITY_SHORT', 'com.campus.run.MainActivity')

# ── 注入器自身（打进目标 APK 内部）────────────────────────────
INJECTOR_PKG = 'com.autobrush.inject'

# ── 设备上的可见名称 ───────────────────────────────────────
APP_LABEL = os.environ.get('FR_APP_LABEL', '燃动青春·刷圈v24')

# ── 广播控制协议 ────────────────────────────────────────────
BROADCAST_ACTION = os.environ.get(
    'FR_BROADCAST_ACTION', 'com.autobrush.inject.CONTROL')


def receiver():
    """注入器广播接收器的完整组件名"""
    return f'{TARGET_PKG}/{INJECTOR_PKG}.AutoBrushReceiver'


if __name__ == '__main__':
    print('目标包名    :', TARGET_PKG)
    print('主 Activity :', TARGET_ACTIVITY)
    print('注入器包名  :', INJECTOR_PKG)
    print('广播接收器  :', receiver())
