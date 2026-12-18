#!/bin/bash
# ==============================================================================
# FenceRunner 构建工具链一键获取（全部走国内镜像）
#
#   bash tools/fetch_toolchain.sh [目标目录]
#
# 目标目录默认是当前目录，最终布局：
#   <目标>/tools/jdk/                 OpenJDK 17
#   <目标>/tools/bt/                  Android build-tools（含 d8 / zipalign / apksigner）
#   <目标>/tools/apktool-cli.jar      apktool 2.9.3（fat jar，自带依赖）
#
# 为什么需要这个脚本：apktool 与 Android SDK 在官方渠道常年需要访问境外站点，
# 而 Maven Central / dl.google.com 在部分网络下极慢甚至不可达。
# 本脚本为每个组件准备了 2~3 个国内镜像，逐个尝试直到成功。
# ==============================================================================
set -u

DEST_ROOT="${1:-$PWD}"
TOOLS="$DEST_ROOT/tools"
mkdir -p "$TOOLS"

JDK_VER="17.0.2"
BT_VER="r34"
APKTOOL_VER="2.9.3"

say()  { printf '  %s\n' "$*"; }
step() { printf '\n\033[1m%s\033[0m\n' "$*"; }
have() { [ -s "$1" ]; }

# 依次尝试多个 URL，直到有一个成功下载（-f 遇 HTTP 错误即失败）
fetch() {   # fetch <输出文件> <描述> <url...>
  local out="$1"; shift
  local desc="$1"; shift
  for url in "$@"; do
    say "  尝试: $(echo "$url" | cut -c1-96)"
    if curl -fsL --retry 3 --retry-delay 3 --retry-all-errors \
              --connect-timeout 20 --max-time 1800 \
              -o "$out" "$url" && have "$out"; then
      say "  ✓ 下载成功 ($(du -h "$out" | cut -f1))"
      return 0
    fi
    rm -f "$out"
  done
  say "  ✗ 所有源都失败：$desc"
  return 1
}

# ── 1. JDK ────────────────────────────────────────────────────────────────────
step "[1/3] OpenJDK $JDK_VER"
if [ -n "$(find "$TOOLS/jdk" -name java -type f 2>/dev/null | head -1)" ]; then
  say "  已存在，跳过"
else
  ARCH=$(uname -m)
  case "$ARCH" in
    arm64) JARCH="aarch64" ;;
    *)     JARCH="x64" ;;
  esac
  TARBALL="$TOOLS/.jdk.tar.gz"
  if fetch "$TARBALL" "OpenJDK" \
      "https://mirrors.huaweicloud.com/openjdk/$JDK_VER/openjdk-$JDK_VER_macos-$JARCH_bin.tar.gz" \
      "https://mirrors.huaweicloud.com/openjdk/17.0.1/openjdk-17.0.1_macos-$JARCH_bin.tar.gz" \
      "https://mirrors.tuna.tsinghua.edu.cn/Adoptium/17/jdk/$JARCH/macOS/OpenJDK17U-jdk_${JARCH}_mac_hotspot_17.0.2.tar.gz"; then
    mkdir -p "$TOOLS/jdk"
    tar xzf "$TARBALL" -C "$TOOLS/jdk"
    rm -f "$TARBALL"
  fi
fi
JAVA_BIN=$(find "$TOOLS/jdk" -name java -type f 2>/dev/null | head -1)
if [ -z "$JAVA_BIN" ]; then
  say "  ✗ JDK 安装失败，终止"; exit 1
fi
say "  java: $JAVA_BIN"
"$JAVA_BIN" -version 2>&1 | head -1 | sed 's/^/  /'

# ── 2. apktool ───────────────────────────────────────────────────────────────
step "[2/3] apktool $APKTOOL_VER（fat jar）"
if have "$TOOLS/apktool-cli.jar" && \
   "$JAVA_BIN" -jar "$TOOLS/apktool-cli.jar" --version >/dev/null 2>&1; then
  say "  已存在且可用，跳过"
else
  fetch "$TOOLS/apktool-cli.jar" "apktool" \
    "https://mirrors.cloud.tencent.com/nexus/repository/maven-public/org/apktool/apktool-cli/$APKTOOL_VER/apktool-cli-$APKTOOL_VER-all.jar" \
    "https://maven.aliyun.com/repository/public/org/apktool/apktool-cli/$APKTOOL_VER/apktool-cli-$APKTOOL_VER-all.jar" \
    "https://repo.huaweicloud.com/repository/maven/org/apktool/apktool-cli/$APKTOOL_VER/apktool-cli-$APKTOOL_VER-all.jar" || exit 1
fi
say "  apktool: $("$JAVA_BIN" -jar "$TOOLS/apktool-cli.jar" --version 2>&1 | head -1)"

# ── 3. build-tools ────────────────────────────────────────────────────────────
step "[3/3] Android build-tools $BT_VER"
if [ -n "$(find "$TOOLS/bt" -name d8 -type f 2>/dev/null | head -1)" ]; then
  say "  已存在，跳过"
else
  ZIP="$TOOLS/.bt.zip"
  if fetch "$ZIP" "build-tools" \
      "https://mirrors.cloud.tencent.com/AndroidSDK/build-tools_${BT_VER}-macosx.zip" \
      "https://mirrors.cloud.tencent.com/AndroidSDK/build-tools_r33-macosx.zip" \
      "https://mirrors.huaweicloud.com/android/repository/build-tools_r30-rc2-macosx.zip"; then
    mkdir -p "$TOOLS/bt"
    unzip -q -o "$ZIP" -d "$TOOLS/bt"
    rm -f "$ZIP"
    # 解压后多一层版本目录，展开它
    inner=$(find "$TOOLS/bt" -mindepth 1 -maxdepth 1 -type d | head -1)
    if [ -n "$inner" ]; then
      ( cd "$inner" && for f in *; do
          [ -e "$f" ] && mv "$f" "$TOOLS/bt/" 2>/dev/null
        done )
      rmdir "$inner" 2>/dev/null
    fi
  fi
fi
D8=$(find "$TOOLS/bt" -name d8 -type f 2>/dev/null | head -1)
ZIPALIGN=$(find "$TOOLS/bt" -name zipalign -type f 2>/dev/null | head -1)
APKSIGNER=$(find "$TOOLS/bt" -name apksigner -type f 2>/dev/null | head -1)
say "  d8        : ${D8:-缺失}"
say "  zipalign  : ${ZIPALIGN:-缺失}"
say "  apksigner : ${APKSIGNER:-缺失}"

if [ -z "$D8" ] || [ -z "$ZIPALIGN" ] || [ -z "$APKSIGNER" ]; then
  say "  ✗ build-tools 不完整"; exit 1
fi
chmod +x "$ZIPALIGN" "$APKSIGNER" 2>/dev/null

# ── 4. 校验 ───────────────────────────────────────────────────────────────────
step "校验"
"$JAVA_BIN" -jar "$TOOLS/apktool-cli.jar" --version >/dev/null 2>&1 \
  && say "  ✓ apktool 可运行" || say "  ✗ apktool 异常"
[ -n "$D8" ] && say "  ✓ d8 就绪"
[ -n "$ZIPALIGN" ] && say "  ✓ zipalign 就绪"
[ -n "$APKSIGNER" ] && say "  ✓ apksigner 就绪"

# ── 5. 可选：androguard（纯 Python DEX 反汇编，受限网络下替代 apktool）──────
step "可选组件：androguard（tools/dexdis.py 依赖）"
if python3 -c "import androguard" 2>/dev/null; then
  say "  ✓ androguard 已安装"
else
  say "  安装中（清华源）…"
  pip3 install -q androguard -i https://pypi.tuna.tsinghua.edu.cn/simple \
    || pip3 install -q androguard -i https://mirrors.aliyun.com/pypi/simple/ || true
  python3 -c "import androguard;print('  ✓ androguard', androguard.__version__)" 2>/dev/null \
    || say "  ✗ androguard 安装失败（不影响打包流程，仅影响 dexdis.py）"
fi

step "完成"
say "  工具链目录：$TOOLS"
say "  下一步：bash tools/package.sh"
