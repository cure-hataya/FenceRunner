#!/bin/bash
# v2：使用 gh CLI 真正的 OAuth client_id（Iv1.b231c327f1eaa229）换取带 scope 的令牌
# 拿到令牌后自动完成：设置简介/topics → 创建 Release → 上传分卷资产 → 校验
set -u
export PATH="$HOME/bin:$PATH"
REPO_DIR=/Users/cure/WorkBuddy/2026-12-14-10-07-21/FenceRunner
cd "$REPO_DIR" || exit 1
LOG=/tmp/auto_publish2.log
: > "$LOG"
say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }

CID="Iv1.b231c327f1eaa229"

# ── 1. 轮询设备码 ────────────────────────────────────────
TOKEN=""
for i in $(seq 1 160); do
  DC=$(python3 -c "import json;print(json.load(open('/tmp/gh_device2.json'))['device_code'])" 2>/dev/null)
  [ -z "$DC" ] && { say "设备码文件丢失"; exit 1; }
  R=$(curl -s --max-time 25 -X POST "https://github.com/login/oauth/access_token" \
        -H "Accept: application/json" -d "client_id=$CID" -d "device_code=$DC" \
        -d "grant_type=urn:ietf:params:oauth:grant-type:device_code")
  ERR=$(echo "$R" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('error',''))" 2>/dev/null)
  SCOPE=$(echo "$R" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('scope',''))" 2>/dev/null)
  if [ -z "$ERR" ]; then
    TOKEN=$(echo "$R" | python3 -c "import sys,json;print(json.load(sys.stdin).get('access_token',''))" 2>/dev/null)
    if [ -n "$TOKEN" ]; then
      printf '%s' "$TOKEN" > /tmp/gh_token2; chmod 600 /tmp/gh_token2
      say "✓ 授权完成，第 $i 次轮询拿到令牌（scope: ${SCOPE:-未返回}）"
      break
    fi
  fi
  case "$ERR" in
    expired_token) say "✗ 设备码已过期"; exit 1 ;;
    slow_down) : ;;
  esac
  sleep 8
done
[ -z "$TOKEN" ] && { say "✗ 等待超时"; exit 1; }

export GH_TOKEN="$TOKEN"
say "令牌已写入 /tmp/gh_token2"

# 确认权限
say "→ 权限自检"
curl -s -o /dev/null -w "   GET /user → HTTP %{http_code}\n" --max-time 25 \
  -H "Authorization: Bearer $GH_TOKEN" https://api.github.com/user
SC=$(curl -s -D - -o /dev/null --max-time 25 -H "Authorization: Bearer $GH_TOKEN" \
  https://api.github.com/user | grep -i '^x-oauth-scopes' | tr -d '\r')
say "   $SC"

# ── 2. 仓库简介与 topics ─────────────────────────────────
say "→ 设置仓库简介与 topics"
gh repo edit cure-hataya/FenceRunner \
  --description "校园跑定位与围栏机制研究工具 — A Research Toolkit for Campus Running Apps' Positioning & Geofencing Mechanisms" \
  --homepage "https://github.com/cure-hataya/FenceRunner" \
  --add-topic reverse-engineering --add-topic android --add-topic geofencing \
  --add-topic location-integrity --add-topic security-research \
  --add-topic campus-running --add-topic research-toolkit --add-topic python \
  --add-topic smali --add-topic mobile-security 2>&1 | tee -a "$LOG" \
  && say "   ✓ 简介与 topics 已设置"

# ── 3. 创建 Release ──────────────────────────────────────
if gh release view v1.0.0 --repo cure-hataya/FenceRunner >/dev/null 2>&1; then
  say "Release 已存在，先删除"
  gh release delete v1.0.0 --repo cure-hataya/FenceRunner --yes 2>&1 | tee -a "$LOG"
fi
say "→ 创建 Release 并上传 4 卷分卷 + 校验文件"
gh release create v1.0.0 \
  --repo cure-hataya/FenceRunner --verify-tag \
  --title "FenceRunner v1.0.0 — 校园跑定位与围栏机制研究工具" \
  --notes-file release/RELEASE_NOTES.md \
  release/FenceRunner-v1.0.0.apk.part-aa \
  release/FenceRunner-v1.0.0.apk.part-ab \
  release/FenceRunner-v1.0.0.apk.part-ac \
  release/FenceRunner-v1.0.0.apk.part-ad \
  release/SHA256SUMS.txt 2>&1 | tee -a "$LOG"

# ── 4. 校验 ──────────────────────────────────────────────
say "→ 校验"
gh release view v1.0.0 --repo cure-hataya/FenceRunner 2>&1 | head -20 | tee -a "$LOG"
say "资产清单："
gh api repos/cure-hataya/FenceRunner/releases/tags/v1.0.0 \
  --jq '.assets[] | "   \(.name)  \(.size) bytes"' 2>&1 | tee -a "$LOG"
gh api repos/cure-hataya/FenceRunner --jq '"   描述: \(.description)\n   topics: \(.topics|join(", "))"' 2>&1 | tee -a "$LOG"
say "✓ 全流程完成"
