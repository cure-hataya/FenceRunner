#!/bin/bash
# 清理构建中间产物与可再生缓存。
#
# 只删「删了能重新生成」的东西，绝不碰：
#   · autobrush_signed.apk      最终交付物
#   · smali_out/                重建 APK 必需的源文件（lib/smali/res/assets）
#   · tools/                    工具链（jdk / bt / apktool-cli.jar）
#   · injector/src, injector/stub  注入器源码与 Android stub
#   · injector/out/classes.dex  package.sh 的输入
#   · autobrush.jks             签名密钥
#
# 用法：bash cleanup.sh [--keep-intermediates]

set -e
cd "$(dirname "$0")"
KEEP_MID=0
[ "$1" = "--keep-intermediates" ] && KEEP_MID=1

freed=0
before=$(du -sk . | cut -f1)

drop() {
  for p in "$@"; do
    if [ -e "$p" ]; then
      sz=$(du -sk "$p" 2>/dev/null | cut -f1)
      rm -rf "$p"
      freed=$((freed + sz))
      echo "  removed $p ($(( sz / 1024 ))M)"
    fi
  done
}

if [ "$KEEP_MID" = "0" ]; then
  echo "[1/4] 构建中间 APK"
  drop autobrush_unsigned.apk autobrush_withdex.apk autobrush_aligned.apk autobrush_signed.apk.idsig
  echo "[2/4] apktool build 缓存"
  drop smali_out/build
  echo "[3/4] 编译中间产物"
  drop injector/classes
else
  echo "[1-3/4] 保留中间产物"
fi

echo "[4/4] 安装包残留与废弃方案"
drop tools/jdk21.tar.gz tools/bt.zip tools/apktool.jar tools/apktool2.jar autobrush dex

after=$(du -sk . | cut -f1)
echo
echo "清理完成：$(( before / 1024 ))M → $(( after / 1024 ))M，释放 $(( (before-after) / 1024 ))M"
