#!/bin/bash
# 等待 GitHub 设备码授权完成 → 自动执行 推送 / 打 tag / 建 Release / 上传资产 / 设置简介与 topics
# 由后台任务启动；用户在 Safari 点一次 Authorize 即触发后续全部动作。
set -u
export PATH="$HOME/bin:$PATH"
REPO_DIR=/Users/cure/WorkBuddy/2026-12-14-10-07-21/FenceRunner
cd "$REPO_DIR" || exit 1
LOG=/tmp/auto_publish.log
: > "$LOG"
say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$LOG"; }

CID="Iv1.b507a08c87ecfe98"

# ── 1. 轮询设备码授权 ─────────────────────────────────────
TOKEN=""
for i in $(seq 1 170); do
  DC=$(python3 -c "import json;print(json.load(open('/tmp/gh_device.json'))['device_code'])" 2>/dev/null)
  if [ -z "$DC" ]; then say "设备码文件丢失，放弃"; exit 1; fi
  R=$(curl -s --max-time 20 -X POST "https://github.com/login/oauth/access_token" \
        -H "Accept: application/json" \
        -d "client_id=$CID" -d "device_code=$DC" \
        -d "grant_type=urn:ietf:params:oauth:grant-type:device_code")
  ERR=$(echo "$R" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('error',''))" 2>/dev/null)
  case "$ERR" in
    "")
      TOKEN=$(echo "$R" | python3 -c "import sys,json;print(json.load(sys.stdin).get('access_token',''))" 2>/dev/null)
      if [ -n "$TOKEN" ]; then say "✓ 授权完成，已拿到 token"; break; fi
      ;;
    authorization_pending) : ;;
    expired_token) say "✗ 设备码已过期"; exit 1 ;;
    slow_down) : ;;
    *) say "✗ 授权失败: $ERR"; exit 1 ;;
  esac
  sleep 5
done
if [ -z "$TOKEN" ]; then say "✗ 等待超时，未拿到 token"; exit 1; fi
printf '%s' "$TOKEN" > /tmp/gh_token
chmod 600 /tmp/gh_token
export GH_TOKEN="$TOKEN"
say "token 已写入 /tmp/gh_token"

# ── 2. 用 token 配置 git（非交互）────────────────────────
B64=$(printf 'x-access-token:%s' "$TOKEN" | base64 | tr -d '\n')
GIT_AUTH=(-c "http.https://github.com/.extraheader=Authorization: Basic $B64")
say "git 认证已配置"

# ── 3. 推送 main ──────────────────────────────────────────
say "→ 推送 main 分支"
if git "${GIT_AUTH[@]}" push -u origin main 2>&1 | tee -a "$LOG"; then
  say "✓ main 已推送"
else
  say "✗ main 推送失败"; exit 1
fi

# ── 4. 打 tag 并推送 ──────────────────────────────────────
if git rev-parse v1.0.0 >/dev/null 2>&1; then
  say "tag v1.0.0 已存在，跳过创建"
else
  git tag -a v1.0.0 -m "FenceRunner v1.0.0 — 校园跑定位与围栏机制研究工具" 2>&1 | tee -a "$LOG"
fi
say "→ 推送 tag v1.0.0"
git "${GIT_AUTH[@]}" push origin v1.0.0 2>&1 | tee -a "$LOG" && say "✓ tag 已推送"

# ── 5. 设置仓库简介与 topics ─────────────────────────────
say "→ 设置仓库简介与 topics"
gh repo edit cure-hataya/FenceRunner \
  --description "校园跑定位与围栏机制研究工具 — A Research Toolkit for Campus Running Apps' Positioning & Geofencing Mechanisms" \
  --homepage "https://github.com/cure-hataya/FenceRunner" \
  --add-topic reverse-engineering --add-topic android --add-topic geofencing \
  --add-topic location-spoofing --add-topic security-research \
  --add-topic campus-running --add-topic research-toolkit --add-topic python \
  --add-topic smali 2>&1 | tee -a "$LOG" && say "✓ 简介与 topics 已设置"

# ── 6. 创建 Release 并上传资产 ───────────────────────────
ASSETS=()
while IFS= read -r f; do ASSETS+=("$f"); done < <(find release -type f \( -name '*.part-*' -o -name 'SHA256SUMS.txt' \) | sort)
say "→ 上传资产 ${#ASSETS[@]} 个："
for a in "${ASSETS[@]}"; do say "    $a"; done

if gh release view v1.0.0 --repo cure-hataya/FenceRunner >/dev/null 2>&1; then
  say "Release 已存在，删除后重建"
  gh release delete v1.0.0 --repo cure-hataya/FenceRunner --yes 2>&1 | tee -a "$LOG"
fi

say "→ 创建 Release"
gh release create v1.0.0 \
  --repo cure-hataya/FenceRunner \
  --title "FenceRunner v1.0.0 — 校园跑定位与围栏机制研究工具" \
  --notes-file release/RELEASE_NOTES.md \
  "${ASSETS[@]}" 2>&1 | tee -a "$LOG"

# ── 7. 校验 ───────────────────────────────────────────────
say "→ 校验"
gh release view v1.0.0 --repo cure-hataya/FenceRunner 2>&1 | tee -a "$LOG"
say "资产列表："
gh api repos/cure-hataya/FenceRunner/releases/tags/v1.0.0 --jq '.assets[] | "  \(.name)  \(.size) bytes  \(.browser_download_url)"' 2>&1 | tee -a "$LOG"
say "✓ 全部完成"
