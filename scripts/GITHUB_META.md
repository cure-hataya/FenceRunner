# GitHub 仓库元信息

发布到 https://github.com/cure-hataya/FenceRunner 时使用以下内容。

---

## 仓库名称（Repository name）

```
empty
```

（沿用你已创建的仓库名。若想改用项目名，需在 GitHub 上重命名仓库：
Settings → General → Repository name。）

## 简介（Description）— 100 字符以内

```
Research toolkit for analyzing location integrity & anti-cheat in campus running apps
```

中文版（若希望简介为中文）：

```
校园跑类应用的定位可信度与反作弊机制研究工具（仅供安全研究与教学）
```

## Topics（标签）

```
location-integrity
geofencing
reverse-engineering
android
security-research
anti-cheat-analysis
mobile-security
academic-research
```

在 GitHub 上添加：仓库主页右侧「About」→ 齿轮图标 → Topics。

---

## 可见性

**Public** —— 研究工具需要被公开才能发挥价值。

⚠️ 发布前请再次确认：

- [ ] 仓库内**不含**目标应用的任何代码（当前已确认：无 `.smali`、无原 APK）
- [ ] 仓库内**不含**签名密钥（`.jks` / `.keystore` 已在 `.gitignore` 中）
- [ ] README 顶部的**合规声明**完整保留
- [ ] Release 说明里包含**下载合并步骤**与**合规提示**

---

## Release 说明

用 `release/RELEASE_NOTES.md` 的内容，已包含：

- 合规提示（置顶）
- 资产清单表
- 下载与合并命令（`cat` 合并 + SHA 校验）
- Windows / macOS GUI 用户的替代方案
- 设备准备（`dev.sh setup` / `doctor`）
- 使用方法与注意事项
- 实测数据
- 本版本修复的关键问题

---

## 一键发布

```bash
bash scripts/publish.sh
```

脚本会完成：前置检查（含密钥扫描）→ 配置 remote → 推送 main →
创建并推送 tag `v1.0.0` → 校验 release 资产均在 2 GB 以内（GitHub Release 资产上限）→
创建 Release 并上传 5 个资产。

**认证三选一**：

| 方案 | 做法 |
|---|---|
| A. gh CLI（推荐） | `brew install gh && gh auth login` |
| B. HTTPS + PAT | `export GITHUB_TOKEN=ghp_xxx`（需 `repo` 权限） |
| C. 手动 | 见脚本输出的方案 C 三条命令 |

### 手动发布（方案 C）

```bash
cd FenceRunner
git remote add origin https://github.com/cure-hataya/FenceRunner.git
git push -u origin main
git tag -a v1.0.0 -m "FenceRunner v1.0.0"
git push origin v1.0.0

gh release create v1.0.0 \
  release/FenceRunner-v1.0.0.apk \
  release/FenceRunner-v1.0.0.apk.part-ab \
  release/FenceRunner-v1.0.0.apk.part-ac \
  release/FenceRunner-v1.0.0.apk.part-ad \
  release/SHA256SUMS.txt \
  --title "FenceRunner v1.0.0" \
  --notes-file release/RELEASE_NOTES.md
```
