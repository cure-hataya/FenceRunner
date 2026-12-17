#!/bin/bash
# 一键开关刷圈（需要连接已开启 USB 调试的手机）
#
# 用法：
#   ./toggle.sh          切换开关状态
#   ./toggle.sh on       开启
#   ./toggle.sh off      关闭
#   ./toggle.sh status   查看状态
#
# 前提：手机已开启「开发者选项 → USB 调试」，
#      并在「开发者选项 → 选择模拟位置信息应用」中选中「燃动青春·刷圈v13」
#      （系统级定位接管需要这一步）。

PKG=${FR_TARGET_PKG:-$(python3 -c "import sys,os;sys.path.insert(0,os.path.dirname('$0'));import config;print(config.TARGET_PKG)" 2>/dev/null || echo com.gscakids.campusrun.a8fe61b7491164303a149007e9fc18d05)}
RCV=com.autobrush.inject.AutoBrushReceiver
ACT=com.autobrush.inject.CONTROL

ADB=${ADB:-adb}
if ! command -v "$ADB" >/dev/null 2>&1; then
  echo "找不到 adb。请安装 Android Platform Tools，或用 ADB=/path/to/adb ./toggle.sh 指定路径。"
  exit 1
fi

CMD=${1:-toggle}
case "$CMD" in
  on|off|toggle|status) ;;
  *) echo "用法: $0 [on|off|toggle|status]"; exit 1 ;;
esac

echo "→ 发送广播 cmd=$CMD ..."
"$ADB" shell am broadcast -n "$PKG/$RCV" -a "$ACT" --es cmd "$CMD" >/dev/null

sleep 1
echo "→ 当前状态："
"$ADB" logcat -d -s AutoBrush | tail -25 | grep -A20 'RECEIVED cmd' || \
  "$ADB" logcat -d -s AutoBrush | tail -12
