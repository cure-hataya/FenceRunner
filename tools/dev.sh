#!/bin/bash
# 真机调试脚本：安装 → 启动 → 抓日志 → 截图 → 状态查询
#
# 用法：
#   bash dev.sh install     卸载旧包并安装最新 APK
#   bash dev.sh launch      启动 App 并清空日志
#   bash dev.sh log         抓取注入器相关日志
#   bash dev.sh shot        截图存到 /tmp/shot.png
#   bash dev.sh status      查看刷圈状态
#   bash dev.sh toggle      切换开关
#   bash dev.sh mock        检查模拟位置应用设置
#   bash dev.sh all         一键：安装 → 启动 → 等 6 秒 → 抓日志 → 截图

set -e
cd "$(dirname "$0")"

ADB=${ADB:-"$(cd "$(dirname "$0")" && pwd)/tools/android/platform-tools/adb"}
# 目标配置（可在 tools/config.py 或环境变量中覆盖）
CFG_PKG=$(python3 -c "import sys;sys.path.insert(0,'$(dirname "$0")');import config;print(config.TARGET_PKG)" 2>/dev/null || echo com.gscakids.campusrun.a8fe61b7491164303a149007e9fc18d05)
PKG=${FR_TARGET_PKG:-$CFG_PKG}
RCV=com.autobrush.inject.AutoBrushReceiver
ACT=com.autobrush.inject.CONTROL
APK=autobrush_signed.apk
SHOT=/tmp/shot.png

if [ ! -x "$ADB" ]; then
  echo "找不到 adb：$ADB"
  echo "请设置 ADB=/path/to/adb 后重试"
  exit 1
fi

case "${1:-all}" in
  install)
    # 不卸载：卸载会清掉 App 数据（登录态、围栏配置、人脸底图），
    # 需要重装时用 install-clean 显式卸载。
    echo "→ 覆盖安装 $APK（保留数据）"
    "$ADB" install -r "$APK"
    ;;
  install-clean)
    echo "→ 卸载旧包（会清除数据）"
    "$ADB" uninstall "$PKG" || true
    echo "→ 安装 $APK"
    "$ADB" install -r "$APK"
    ;;
  launch)
    "$ADB" logcat -c
    "$ADB" shell am force-stop "$PKG"
    sleep 1
    "$ADB" shell am start -n "$PKG/com.campus.run.MainActivity"
    ;;
  log)
    "$ADB" logcat -d -s AutoBrush AutoBrushUi AutoBrushMock AutoBrushSpoof | tail -"${2:-60}"
    ;;
  shot)
    "$ADB" exec-out screencap -p > "$SHOT"
    echo "截图已存: $SHOT ($(ls -lh "$SHOT" | awk '{print $5}'))"
    ;;
  status)
    "$ADB" shell am broadcast -n "$PKG/$RCV" -a "$ACT" --es cmd status >/dev/null
    sleep 1
    "$ADB" logcat -d -s AutoBrush | grep -A22 'RECEIVED cmd=status' | tail -24
    ;;
  toggle)
    "$ADB" shell am broadcast -n "$PKG/$RCV" -a "$ACT" --es cmd toggle >/dev/null
    sleep 1
    "$ADB" logcat -d -s AutoBrush | grep -A22 'RECEIVED cmd' | tail -24
    ;;
  auto)
    "$ADB" shell am broadcast -n "$PKG/$RCV" -a "$ACT" --es cmd auto >/dev/null
    sleep 1
    "$ADB" logcat -d -s AutoBrush | tail -8
    ;;
  doctor)
    # 前置条件自检：跑之前先跑这个，输出 OK/FAIL 一目了然
    GRN=$'\033[32m'; RED=$'\033[31m'; YEL=$'\033[33m'; RST=$'\033[0m'
    echo "══════ 刷圈环境自检 ══════"
    fail=0
    chk() {  # chk <名称> <期望> <实际>
      if [ "$2" = "$3" ]; then
        printf "  ${GRN}✓${RST} %-34s %s\n" "$1" "$3"
      else
        printf "  ${RED}✗${RST} %-34s 期望:%s 实际:%s\n" "$1" "$2" "$3"
        fail=1
      fi
    }
    dev=$("$ADB" devices | awk 'NR==2{print $1}')
    [ -n "$dev" ] && echo "  设备: $dev" || { echo "  ✗ 未连接设备"; fail=1; }

    inst=$("$ADB" shell dumpsys package "$PKG" 2>/dev/null | grep -c 'lastUpdateTime' || true)
    chk "App 已安装" "1" "$([ "$inst" -ge 1 ] && echo 1 || echo 0)"

    op=$("$ADB" shell appops get "$PKG" android:mock_location 2>/dev/null | head -1)
    case "$op" in *allow*) chk "appops MOCK_LOCATION" "allow" "allow";;
      *) chk "appops MOCK_LOCATION" "allow" "${op:-none}";;
    esac

    ml=$("$ADB" shell settings get secure mock_location 2>/dev/null | tr -d '\r')
    chk "secure.mock_location" "1" "$ml"

    ma=$("$ADB" shell settings get secure mock_location_app 2>/dev/null | tr -d '\r')
    chk "secure.mock_location_app" "$PKG" "$ma"

    lp=$("$ADB" shell settings get secure location_providers_allowed 2>/dev/null | tr -d '\r')
    case "$lp" in *gps*network*fused*passive*) chk "location_providers_allowed" "+gps,+network,+fused,+passive" "$lp";;
      *) chk "location_providers_allowed" "+gps,+network,+fused,+passive" "$lp";;
    esac

    lm=$("$ADB" shell settings get secure location_mode 2>/dev/null | tr -d '\r')
    chk "location_mode" "3" "$lm"

    for p in ACCESS_FINE_LOCATION ACCESS_COARSE_LOCATION ACTIVITY_RECOGNITION CAMERA; do
      r=$("$ADB" shell dumpsys package "$PKG" 2>/dev/null | grep -c "android.permission.$p: granted=true" || true)
      chk "权限 $p" "1" "$([ "$r" -ge 1 ] && echo 1 || echo 0)"
    done

    mockn=$("$ADB" shell dumpsys location 2>/dev/null | grep -cE 'provider \[mock\]:' || true)
    if [ "$mockn" -gt 0 ]; then
      echo "  ${YEL}!${RST} mock provider 当前活跃 $mockn 个（刷圈已开启）"
    else
      echo "  · mock provider 未启用（刷圈关闭状态，正常）"
    fi
    echo
    if [ "$fail" = "0" ]; then
      echo "  ${GRN}全部通过，可以开跑：bash dev.sh run${RST}"
    else
      echo "  ${RED}有未通过项，执行 bash dev.sh setup 修复${RST}"
    fi
    ;;
  run)
    # 一键走到「开始跑步」为止（人脸核验仍需本人对着摄像头）
    echo "→ [1/2] 开启刷圈"
    "$ADB" shell am broadcast -n "$PKG/com.autobrush.inject.AutoBrushReceiver" \
        -a com.autobrush.inject.CONTROL --es cmd on >/dev/null
    sleep 3
    echo "→ [2/2] 启动 App 并按页面状态推进"
    "$ADB" shell am force-stop "$PKG"; sleep 1
    "$ADB" shell am start -n "$PKG/com.campus.run.MainActivity" >/dev/null 2>&1
    sleep 6
    python3 run_flow.py
    rc=$?
    echo
    if [ $rc -eq 0 ]; then
      echo "已开跑。注意："
      echo "  · 途中会弹人脸核验（开跑 1 次 + 1400m/1500m 各 1 次），需本人对着摄像头"
      echo "  · 跑满 2 公里后点「结束」→「结束并保存」提交"
      echo "  · 用完执行 bash dev.sh toggle 关闭刷圈，恢复真实定位"
    else
      echo "未能自动到达跑步页（见上方页面文本）。手动流程见 使用手册.md 第四节。"
    fi
    ;;
  verify)
    echo "=== 刷圈状态 ==="
    "$ADB" shell am broadcast -n "$PKG/com.autobrush.inject.AutoBrushReceiver" \
        -a com.autobrush.inject.CONTROL --es cmd status >/dev/null
    sleep 2
    "$ADB" logcat -d -s AutoBrush 2>&1 | grep -A12 'RECEIVED cmd=status' | tail -12
    echo
    echo "=== mock provider 位置（应落在 23.2034~23.2048 / 113.3787~113.3796）==="
    "$ADB" shell dumpsys location 2>/dev/null | grep -i 'last mock location' | head -2
    echo
    echo "=== recorder / 防作弊 ==="
    PID=$("$ADB" shell pidof "$PKG" | tr -d '\r')
    "$ADB" logcat --pid="$PID" -d 2>&1 | grep -iE 'TrackRecorder|AntiCheat' \
        | grep -v Gyroscope | tail -6
    ;;
  mock)
    echo "→ 当前模拟位置应用设置"
    for f in /data/system/secure /data/system/users/0/settings_secure.xml; do
      "$ADB" shell "cat $f 2>/dev/null | grep -i mock" || true
    done
    echo "→ mock location 权限授予情况"
    "$ADB" shell dumpsys package "$PKG" | grep -i mock
    echo "→ 已安装的 test provider"
    "$ADB" shell dumpsys location | grep -iA3 'test provider' | head -20
    ;;
  devices)
    "$ADB" devices -l
    ;;
  setup)
    # 系统级定位接管的完整配置（MIUI/HyperOS 实测有效）：
    # ① appops 的 MOCK_LOCATION 才是系统真正的开关（开发者选项写 secure settings 不够）
    # ② secure.mock_location / mock_location_app 也要设上
    # ③ 运行时权限
    echo "→ appops MOCK_LOCATION = allow"
    "$ADB" shell appops set "$PKG" android:mock_location allow
    echo "→ secure.mock_location = 1"
    "$ADB" shell settings put secure mock_location 1
    echo "→ secure.mock_location_app = $PKG"
    "$ADB" shell settings put secure mock_location_app "$PKG"
    # 系统定位总开关：必须把 fused/passive 也列进去！
    # 只写 +gps,+network 时，App 的 LocationManagerCompat.isLocationEnabled() 返回 false
    # → 弹「电子围栏校验未通过：系统定位服务未开启，请打开定位后重试」
    # （MIUI 上 gps/network 被 mock provider 替换后，fused/passive 不在允许列表
    #   会让整体定位服务判定为「未开启」）
    echo "→ 系统定位总开关（+gps,+network,+fused,+passive）"
    "$ADB" shell settings put secure location_providers_allowed +gps,+network,+fused,+passive
    "$ADB" shell settings put secure location_mode 3
    echo "→ 授予运行时权限"
    for p in ACCESS_FINE_LOCATION ACCESS_COARSE_LOCATION ACTIVITY_RECOGNITION CAMERA; do
      "$ADB" shell pm grant "$PKG" "android.permission.$p" 2>/dev/null || true
    done
    echo
    echo "→ 当前状态"
    echo "   appops:   $("$ADB" shell appops get "$PKG" android:mock_location | head -1)"
    echo "   mock_loc: $("$ADB" shell settings get secure mock_location)"
    echo "   mock_app: $("$ADB" shell settings get secure mock_location_app)"
    echo "   loc_prov: $("$ADB" shell settings get secure location_providers_allowed)"
    echo "   loc_mode: $("$ADB" shell settings get secure location_mode)"
    ;;
  all)
    bash "$0" install
    bash "$0" setup
    bash "$0" launch
    sleep 6
    echo
    echo "════ 注入器日志 ════"
    bash "$0" log 60
    bash "$0" shot
    ;;
  *)
    echo "用法: $0 {doctor|setup|run|verify|install|install-clean|launch|log|shot|status|toggle|auto|mock|devices|all}"
    ;;
esac
