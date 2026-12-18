#!/usr/bin/env python3
"""
AndroidManifest.xml 补丁
========================

发布版 APK 的 manifest 比原始 APK 多两处声明，缺任何一处都会让工具失效：

1. `<uses-permission android:name="android.permission.ACCESS_MOCK_LOCATION"/>`
   —— Android 14 起系统级 mock location 必须显式申请该权限，否则
      `addTestProvider` 失败，模拟定位根本接管不了系统 provider。

2. 静态 `<receiver android:name="com.autobrush.inject.AutoBrushReceiver">`
   —— Android 14 **移除了** `Context.registerReceiver(receiver, filter)` 两参重载，
      运行期动态注册会抛 `NoSuchMethodError`；静态声明是广播控制的唯一通路。

**这两处改动不在 smali 补丁体系内**（改的是 manifest 而非代码），
所以必须单独作为一个补丁步骤，否则「重新构建出来的 APK 装上后广播开关无效」。

用法：
  SMALI_DIR=<apktool 反编译目录> python3 patches/manifest_patch.py
"""
import os
import re
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_out')

PERM = 'android.permission.ACCESS_MOCK_LOCATION'

RECEIVER_BLOCK = '''        <receiver android:directBootAware="false" android:enabled="true" android:exported="true" android:name="com.autobrush.inject.AutoBrushReceiver">
            <intent-filter>
                <action android:name="com.autobrush.inject.CONTROL"/>
            </intent-filter>
        </receiver>
'''


def main():
    path = os.path.join(TARGET, 'AndroidManifest.xml')
    if not os.path.exists(path):
        print('找不到 %s' % path)
        return 1
    with open(path, encoding='utf-8') as f:
        text = f.read()

    changed = []

    # ① 权限声明：紧跟最后一条 <uses-permission/>（与发布版一致）
    if PERM not in text:
        last = None
        for m in re.finditer(r'[ \t]*<uses-permission\b[^>]*/>\n', text):
            last = m
        if last is not None:
            ins = '    <uses-permission android:name="%s"/>\n' % PERM
            text = text[:last.end()] + ins + text[last.end():]
        else:
            m = re.search(r'(<manifest\b[^>]*>\s*)', text)
            if not m:
                print('未找到 <manifest> 标签')
                return 1
            ins = '    <uses-permission android:name="%s"/>\n' % PERM
            text = text[:m.end()] + ins + text[m.end():]
        changed.append('权限 ' + PERM)

    # ② 静态接收器：放在 </application> 之前（与发布版一致）
    if 'com.autobrush.inject.AutoBrushReceiver' not in text:
        m = re.search(r'[ \t]*</application>\s*', text)
        if not m:
            print('未找到 </application> 标签')
            return 1
        text = text[:m.start()] + RECEIVER_BLOCK + text[m.start():]
        changed.append('静态接收器 AutoBrushReceiver')

    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)

    if changed:
        print('manifest 已补充: %s' % '、'.join(changed))
    else:
        print('manifest 无需修改')
    return 0


if __name__ == '__main__':
    sys.exit(main())
