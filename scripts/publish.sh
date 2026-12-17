#!/usr/bin/env bash
# FenceRunner 发布到 GitHub 的一键流程
#
# 前置：
#   · 已在仓库目录执行过 git commit（本地提交已完成）
#   · 已配置好 GitHub 认证（二选一）：
#       A) SSH:  git remote 已指向 git@github.com:<user>/<repo>.git
#       B) HTTPS + PAT：export GITHUB_TOKEN=ghp_xxx
#   · 已安装 gh CLI（推荐）或 curl
#
# 用法：
#   bash scripts/publish.sh            # 推 main + 打 tag + 建 release
#   bash scripts/publish.sh --dry-run  # 只打印要执行什么
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"

REPO_URL="${REPO_URL:-https://github.com/cure-hataya/FenceRunner.git}"
REPO_NAME="${REPO_NAME:-empty}"
OWNER="${OWNER:-cure-hataya}"
TAG="${TAG:-v1.0.0}"
TITLE="${TITLE:-FenceRunner v1.0.0}"
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1

say() { printf '\n\033[36m▸ %s\033[0m\n' "$*"; }
ok()  { printf '\033[32m  ✓ %s\033[0m\n' "$*"; }
err() { printf '\033[31m  ✗ %s\033[0m\n' "$*" >&2; exit 1; }

# ── 0. 前置检查 ────────────────────────────────────────────────
say "前置检查"
git rev-parse --git-dir >/dev/null 2>&1 || err "不在 git 仓库中"
[ -f README.md ] || err "缺少 README.md"
[ -f LICENSE ] || err "缺少 LICENSE"
command -v git >/dev/null || err "缺少 git"
ok "仓库就绪：$(git log --oneline -1)"

# 确认没有敏感文件被纳入版本控制
if git ls-files | grep -qiE '\.(jks|keystore|p12|pem)$'; then
  err "版本库里存在密钥文件！请先移除"
fi
ok "无密钥文件入库"

# ── 1. remote ─────────────────────────────────────────────────
say "配置 remote"
if git remote get-url origin >/dev/null 2>&1; then
  ok "origin 已存在：$(git remote get-url origin)"
else
  git remote add origin "$REPO_URL"
  ok "已添加 origin：$REPO_URL"
fi

# ── 2. 推送 main ──────────────────────────────────────────────
say "推送 main 分支"
if [ "$DRY" = "1" ]; then
  echo "  would run: git push -u origin main"
else
  git push -u origin main
  ok "main 已推送"
fi

# ── 3. 打 tag ─────────────────────────────────────────────────
say "创建 tag $TAG"
if git rev-parse "$TAG" >/dev/null 2>&1; then
  ok "tag 已存在"
else
  if [ "$DRY" = "1" ]; then
    echo "  would run: git tag -a $TAG -m '...'"
  else
    git tag -a "$TAG" -m "$TITLE"
    ok "tag 已创建"
  fi
fi
if [ "$DRY" != "1" ]; then
  git push origin "$TAG"
  ok "tag 已推送"
fi

# ── 4. Release 资产 ───────────────────────────────────────────
say "准备 release 资产"
# 只上传分卷与校验文件；未分卷的原 APK 超过 GitHub 单资产 100 MB 上限，不上传
ASSETS=()
if [ -d release ]; then
  while IFS= read -r f; do ASSETS+=("$f"); done < <(find release -type f \( -name '*.part-*' -o -name 'SHA256SUMS.txt' \) | sort)
fi
if [ "${#ASSETS[@]}" -eq 0 ]; then
  err "release/ 下没有可上传的资产"
fi
for a in "${ASSETS[@]}"; do
  sz=$(du -h "$a" | cut -f1)
  printf '  · %s (%s)\n' "$(basename "$a")" "$sz"
  # GitHub 单个资产上限 100 MB
  bytes=$(stat -f%z "$a" 2>/dev/null || stat -c%s "$a")
  if [ "$bytes" -gt 104857600 ]; then
    err "  $(basename "$a") 超过 100 MB，GitHub 无法上传"
  fi
done
ok "${#ASSETS[@]} 个资产，均在 100 MB 以内"

# ── 5. 创建 Release ───────────────────────────────────────────
say "创建 GitHub Release"
BODY_FILE="release/RELEASE_NOTES.md"
[ -f "$BODY_FILE" ] || BODY_FILE=""

if command -v gh >/dev/null 2>&1; then
  if [ "$DRY" = "1" ]; then
    echo "  would run: gh release create $TAG <assets> --title ... --notes-file ..."
  else
    gh release create "$TAG" "${ASSETS[@]}" \
      --repo "$OWNER/$REPO_NAME" \
      --title "$TITLE" \
      ${BODY_FILE:+--notes-file "$BODY_FILE"}
    ok "Release 已创建"
  fi
elif [ -n "${GITHUB_TOKEN:-}" ]; then
  if [ "$DRY" = "1" ]; then
    echo "  would run: curl POST https://api.github.com/repos/$OWNER/$REPO_NAME/releases"
  else
    API="https://api.github.com/repos/$OWNER/$REPO_NAME"
    payload=$(python3 - "$TAG" "$TITLE" "$BODY_FILE" <<'PY'
import json, sys
tag, title, body_file = sys.argv[1], sys.argv[2], sys.argv[3]
body = open(body_file, encoding='utf-8').read() if body_file else ''
print(json.dumps({'tag_name': tag, 'name': title, 'body': body,
                  'draft': False, 'prerelease': False}))
PY
)
    resp=$(curl -sS -X POST "$API/releases" \
      -H "Authorization: Bearer $GITHUB_TOKEN" \
      -H "Accept: application/vnd.github+json" \
      -d "$payload")
    rid=$(printf '%s' "$resp" | python3 -c "import json,sys; print(json.load(sys.stdin).get('id',''))" 2>/dev/null || true)
    [ -n "$rid" ] || err "创建 release 失败：$resp"
    ok "Release 已创建 (id=$rid)"
    for a in "${ASSETS[@]}"; do
      say "上传 $(basename "$a")"
      curl -sS -X POST \
        "https://uploads.github.com/repos/$OWNER/$REPO_NAME/releases/$rid/assets?name=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" "$(basename "$a")")" \
        -H "Authorization: Bearer $GITHUB_TOKEN" \
        -H "Content-Type: application/octet-stream" \
        --data-binary "@$a" -o /dev/null
      ok "已上传 $(basename "$a")"
    done
  fi
else
  err "未找到 gh CLI，也没有设置 GITHUB_TOKEN。
  方案 A：安装 gh 并执行  gh auth login
  方案 B：export GITHUB_TOKEN=<PAT>（需 repo 权限）
  方案 C：手动执行：
    git push -u origin main
    git push origin $TAG
    gh release create $TAG release/*.part-* --title \"$TITLE\" --notes-file release/RELEASE_NOTES.md"
fi

echo
ok "发布流程完成"
echo "  仓库: https://github.com/$OWNER/$REPO_NAME"
echo "  Release: https://github.com/$OWNER/$REPO_NAME/releases/tag/$TAG"
