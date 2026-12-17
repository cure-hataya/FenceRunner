# 发布物料（直接复制粘贴）

## ① Release 设置

| 字段 | 值 |
|---|---|
| Tag | **v1.0.0**（已在远程，选这个已有 tag，不要新建） |
| Release title | `FenceRunner v1.0.0 — 校园跑定位与围栏机制研究工具` |
| Release body | 见下方 ②（整段复制 `release/RELEASE_NOTES.md` 的内容） |
| 设为 latest release | ✅ |

## ② Release body

> 直接复制 `release/RELEASE_NOTES.md` 的全文（含标题行）。
> 该文件已改为单文件下载流程（无需分卷合并），并写明 APK 为研究性重打包版本。

## ③ 上传的资产（2 个）

| 文件 | 绝对路径 | 大小 |
|---|---|---|
| 可运行安装包 | `/Users/cure/WorkBuddy/2026-12-14-10-07-21/FenceRunner/release/FenceRunner-v1.0.0.apk` | 353 MB |
| 校验和 | `/Users/cure/WorkBuddy/2026-12-14-10-07-21/FenceRunner/release/SHA256SUMS.txt` | 1 KB |

> Release 资产单文件上限 2 GB，**直接传完整 APK，不要传 .part-* 分卷**。
> SHA-256：`dbd0af18e32d7dad311e892cc43daf50b2350b55c52666e9c086254907f13db1`

## ④ 仓库简介（About → Description）

```
校园跑定位与围栏机制研究工具 — A Research Toolkit for Campus Running Apps' Positioning & Geofencing Mechanisms
```

## ⑤ 仓库 Topics

```
reverse-engineering
android
geofencing
location-integrity
security-research
campus-running
research-toolkit
python
smali
mobile-security
```

## ⑥ 验证（发布后）

```bash
# Release 页面
https://github.com/cure-hataya/FenceRunner/releases/tag/v1.0.0

# 资产列表
gh release view v1.0.0 --repo cure-hataya/FenceRunner

# 下载校验
curl -LO https://github.com/cure-hataya/FenceRunner/releases/download/v1.0.0/SHA256SUMS.txt
curl -LO https://github.com/cure-hataya/FenceRunner/releases/download/v1.0.0/FenceRunner-v1.0.0.apk
shasum -a 256 -c SHA256SUMS.txt
```
