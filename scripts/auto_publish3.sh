#!/bin/bash
# v3：正确 client_id + body scope → 拿到带 repo/workflow scope 的令牌
# 顺序：令牌 → 简介/topics → Release + 4 卷资产 → 推送工作流 → 校验
set -u
export PATH="$HOME/bin:$PATH"
REPO_DIR=/Users/cure/WorkBuddy/2026-12-14-10-07-21/FenceRunner
cd "$REPO_DIR" || exit 1
LOG=/tmp/auto_publish3.log
: > "$LOG"
say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }

CID="Iv1.b231c327f1eaa229"

# ── 1. 轮询设备码 ────────────────────────────────────────
TOKEN=""
for i in $(seq 1 160); do
  DC=$(python3 -c "import json;print(json.load(open('/tmp/gh_device3.json'))['device_code'])" 2>/dev/null)
  [ -z "$DC" ] && { say "设备码文件丢失"; exit 1; }
  R=$(curl -s --max-time 25 -X POST "https://github.com/login/oauth/access_token" \
        -H "Accept: application/json" -d "client_id=$CID" -d "device_code=$DC" \
        -d "grant_type=urn:ietf:params:oauth:grant-type:device_code")
  ERR=$(echo "$R" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('error',''))" 2>/dev/null)
  SCOPE=$(echo "$R" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('scope',''))" 2>/dev/null)
  if [ -z "$ERR" ]; then
    TOKEN=$(echo "$R" | python3 -c "import sys,json;print(json.load(sys.stdin).get('access_token',''))" 2>/dev/null)
    if [ -n "$TOKEN" ]; then
      printf '%s' "$TOKEN" > /tmp/gh_token3; chmod 600 /tmp/gh_token3
      say "✓ 授权完成（第 $i 次轮询），scope = [${SCOPE:-空}]"
      break
    fi
  fi
  case "$ERR" in
    expired_token) say "✗ 设备码已过期"; exit 1 ;;
  esac
  sleep 8
done
[ -z "$TOKEN" ] && { say "✗ 等待超时"; exit 1; }
export GH_TOKEN="$TOKEN"

say "→ 权限自检"
curl -s -D /tmp/h.txt -o /dev/null --max-time 25 -H "Authorization: Bearer $GH_TOKEN" https://api.github.com/user
say "   $(grep -i '^x-oauth-scopes' /tmp/h.txt | tr -d '\r')"
say "   $(grep -i '^x-accepted-oauth-scopes' /tmp/h.txt | tr -d '\r')"

# ── 2. 仓库简介与 topics ─────────────────────────────────
say "→ 设置仓库简介与 topics"
gh repo edit cure-hataya/FenceRunner \
  --description "校园跑定位与围栏机制研究工具 — A Research Toolkit for Campus Running Apps' Positioning & Geofencing Mechanisms" \
  --homepage "https://github.com/cure-hataya/FenceRunner" \
  --add-topic reverse-engineering --add-topic android --add-topic geofencing \
  --add-topic location-integrity --add-topic security-research \
  --add-topic campus-running --add-topic research-toolkit --add-topic python \
  --add-topic smali --add-topic mobile-security 2>&1 | tee -a "$LOG"
gh api repos/cure-hataya/FenceRunner --jq '"   描述: \(.description)\n   topics: \(.topics|join(", "))"' 2>&1 | tee -a "$LOG"

# ── 3. Release ──────────────────────────────────────────
if gh release view v1.0.0 --repo cure-hataya/FenceRunner >/dev/null 2>&1; then
  say "Release 已存在，删除重建"
  gh release delete v1.0.0 --repo cure-hataya/FenceRunner --yes 2>&1 | tee -a "$LOG"
fi
say "→ 创建 Release 并上传 4 卷分卷 + SHA256SUMS（353 MB，需要几分钟）"
gh release create v1.0.0 \
  --repo cure-hataya/FenceRunner --verify-tag \
  --title "FenceRunner v1.0.0 — 校园跑定位与围栏机制研究工具" \
  --notes-file release/RELEASE_NOTES.md \
  release/FenceRunner-v1.0.0.apk.part-aa \
  release/FenceRunner-v1.0.0.apk.part-ab \
  release/FenceRunner-v1.0.0.apk.part-ac \
  release/FenceRunner-v1.0.0.apk.part-ad \
  release/SHA256SUMS.txt 2>&1 | tee -a "$LOG"

# ── 4. 推送工作流（需要 workflow scope）──────────────────
say "→ 推送 main（含发布工作流）"
B64=$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 | tr -d '\n')
git -c "http.https://github.com/.extraheader=Authorization: Basic $B64" push origin main 2>&1 | tee -a "$LOG"

# ── 5. 校验 ──────────────────────────────────────────────
say "→ 校验"
gh api repos/cure-hataya/FenceRunner/releases/tags/v1.0.0 \
  --jq '"   Release: \(.name)\n   URL: \(.html_url)\n   资产:"' 2>&1 | tee -a "$LOG"
gh api repos/cure-hataya/FenceRunner/releases/tags/v1.0.0 \
  --jq '.assets[] | "     \(.name)  \(.size) bytes"' 2>&1 | tee -a "$LOG"
gh api repos/cure-hataya/FenceRunner --jq '"   描述: \(.description)\n   topics: \(.topics|join(", "))\n   默认分支: \(.default_branch)"' 2>&1 | tee -a "$LOG"
say "✓ 全流程完成"
