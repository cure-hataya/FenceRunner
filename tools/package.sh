#!/bin/bash
# 把注入器 dex 并入重建 APK → 对齐 → 签名 → 验证
set -e
BASE=/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify
TOOLS=$BASE/tools
JH=$(find "$TOOLS/jdk" -name java -type f | head -1)
JHDIR=$(dirname "$JH")
export JAVA_HOME=$(dirname "$JHDIR")
export PATH="$JHDIR:$PATH"
BT=$(find "$TOOLS/bt" -name apksigner | head -1 | xargs dirname)

cd "$BASE"

# 先重建 smali → APK（改了 smali 或 res 必须先做这一步）
echo "[0/4] apktool build"
JH_ABS=$(find "$TOOLS/jdk" -name java -type f | head -1)
if [ -z "$JH_ABS" ]; then echo "找不到 java"; exit 1; fi
( cd "$TOOLS" && "$JH_ABS" -jar apktool-cli.jar build ../smali_out -o ../autobrush_unsigned.apk ) || {
  echo "apktool build 失败，中止打包（否则会用到旧 APK）"; exit 1; }
if [ ! -f autobrush_unsigned.apk ]; then echo "autobrush_unsigned.apk 未生成"; exit 1; fi
ls -lh autobrush_unsigned.apk | awk '{print "  unsigned apk:", $5}'

echo "[1/4] 编译注入器 → dex"
JH_ABS2=$(find "$TOOLS/jdk" -name javac -type f | head -1)
J_ABS=$(find "$TOOLS/jdk" -name java -type f | head -1)
BT_DIR=$(find "$TOOLS/bt" -name d8 | head -1 | xargs dirname)
cd "$BASE/injector"
rm -f out/classes.dex
find classes/com -name '*.class' -delete 2>/dev/null || true
mkdir -p classes out
"$JH_ABS2" -source 8 -target 8 -nowarn -d classes -cp stub \
    $(find stub -name '*.java') src/com/autobrush/inject/*.java 2>&1 | grep -v 警告 || true
"$J_ABS" -cp "$BT_DIR/lib/d8.jar" com.android.tools.r8.D8 --min-api 21 --output out \
    $(find classes -name '*.class') 2>&1 | grep -v -E 'Warning|not found|required|^$' || true
if [ ! -f "$BASE/injector/out/classes.dex" ]; then
  echo "注入器编译失败，中止打包"; exit 1; fi
echo "  injector/out/classes.dex $(stat -f%z "$BASE/injector/out/classes.dex") 字节"
cd "$BASE"

echo "[2/4] 注入 classes6.dex"
python3 - <<'PY'
import zipfile, shutil, os
base='/Users/cure/WorkBuddy/2026-12-14-10-07-21/rdxq_verify'
src=base+'/autobrush_unsigned.apk'
dst=base+'/autobrush_withdex.apk'
inject=base+'/injector/out/classes.dex'
zin=zipfile.ZipFile(src,'r')
names=zin.namelist()
assert 'classes6.dex' not in names, 'classes6.dex 已存在，需换名'
zout=zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED)
for it in zin.infolist():
    data=zin.read(it.filename)
    zout.writestr(it, data)
zout.write(inject, 'classes6.dex')
zout.close(); zin.close()
print('  写入 classes6.dex', os.path.getsize(inject),'字节')
print('  总 dex:', sorted(n for n in zipfile.ZipFile(dst).namelist() if n.endswith('.dex')))
PY

echo "[3/4] zipalign"
"$BT/zipalign" -f -p 4 autobrush_withdex.apk autobrush_aligned.apk
"$BT/zipalign" -c -p 4 autobrush_aligned.apk && echo "  对齐 OK"

echo "[4/4] apksigner 签名"
"$BT/apksigner" sign \
  --ks autobrush.jks \
  --ks-key-alias autobrush \
  --ks-pass pass:autobrush123 \
  --key-pass pass:autobrush123 \
  --v1-signing-enabled true \
  --v2-signing-enabled true \
  --v3-signing-enabled true \
  --out autobrush_signed.apk autobrush_aligned.apk

echo "[4/4] 验证签名"
"$BT/apksigner" verify --print-certs autobrush_signed.apk 2>&1 | grep -E 'Signer|DN:|SHA-1|SHA-256|verified' | head -12
echo "=== 最终产物 ==="
ls -lh autobrush_signed.apk
shasum -a 256 autobrush_signed.apk
