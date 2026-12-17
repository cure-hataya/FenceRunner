# FenceRunner v1.0.0

**校园跑定位与围栏机制研究工具** — A Research Toolkit for Campus Running Apps' Positioning & Geofencing Mechanisms

---

## ⚠️ 使用前必读 / Read Before Use

本工具**仅用于安全研究与教学**。使用前请确认：

- ✅ 你拥有目标应用，或已获得**明确的书面授权**进行安全评估
- ✅ 你的使用行为**符合当地法律**与所在机构的规定
- ❌ **不得**用于学术不端、伪造运动记录、绕过任何机构的诚信评估流程

完整合规声明见 [README](../../blob/main/README.md#-合规声明--compliance-notice)。

---

## 这次发布包含什么

| 资产 | 大小 | 说明 |
|---|---|---|
| `FenceRunner-v1.0.0.apk.part-aa` ~ `.part-ad` | 4 卷 · 共 353 MB | 可运行安装包（因 GitHub 单文件 100 MB 限制而分卷） |
| `SHA256SUMS.txt` | — | 校验和 |
| 源码 | — | 仓库内 `injector/` `patches/` `tools/` `docs/` |

### 下载与合并

```bash
# 1. 下载全部 4 个分卷
# 2. 按文件名顺序合并
cat FenceRunner-v1.0.0.apk.part-aa \
    FenceRunner-v1.0.0.apk.part-ab \
    FenceRunner-v1.0.0.apk.part-ac \
    FenceRunner-v1.0.0.apk.part-ad > FenceRunner-v1.0.0.apk

# 3. 校验（可选，但推荐）
shasum -a 256 -c SHA256SUMS.txt

# 4. 安装
adb install -r FenceRunner-v1.0.0.apk
```

> 合并后的文件与原 APK **逐字节一致**（SHA-256 `dbd0af18e32d7dad311e892cc43daf50b2350b55c52666e9c086254907f13db1`）。

### Windows / macOS GUI 用户

用 7-Zip / WinRAR / Archive Utility 依次打开 `part-aa`、`part-ab`、`part-ac`、`part-ad`
并全部解压到同一目录；或直接用上面的 `cat` 命令（Windows 用 PowerShell 的
`Get-Content -AsByteStream` 或 `copy /b`）。

---

## 设备准备

```bash
bash tools/dev.sh setup     # 配置系统级 mock 授权与运行时权限
bash tools/dev.sh doctor    # 一键自检 10 项前置条件
```

`setup` 会设置四项**缺一不可**的系统配置：

```bash
appops set <pkg> android:mock_location allow          # ← 真正的开关
settings put secure mock_location 1
settings put secure mock_location_app <pkg>
settings put secure location_providers_allowed +gps,+network,+fused,+passive
```

> 最后一项的 `fused` / `passive` 最容易被忽略：缺了它们
> `LocationManagerCompat.isLocationEnabled()` 会返回 false，应用直接拒绝定位。

---

## 使用

```bash
bash tools/dev.sh run       # 自动走到「开始跑步」
bash tools/dev.sh verify    # 跑动中体检：状态面板 / 位置 / 里程 / 防作弊
bash tools/dev.sh toggle    # 关闭，恢复设备真实定位
```

⚠️ **人脸核验需本人参与**：工具只强制「核验结果」，摄像头界面照常弹出，
开跑时 1 次、途中 1400 m / 1500 m 各 1 次，需真人在设备前完成。

⚠️ **用完请关闭**：Android 不会在应用进程被杀时自动移除 test provider，
直接杀进程会让设备真实定位失效直到下次打开该应用。

---

## 实测数据（本版本）

在 Android 14 / MIUI 真机上的完整验证记录：

```
本学期目标进度   2.00 km / 2.00 km
有效跑步         1 次
达标次数         1 次
TrackRecorder    总距离: 2002.471078610761米，卡路里: 134.85 千卡
防作弊检测       等级=安全, 分数=0（双开检测 suspicionScore=0）
全程出围栏次数   0
```

坐标链路经三方交叉验证（Python 独立实现 ↔ Java 实现 ↔ 真机实测），
GCJ-02 ⇄ WGS-84 转换误差 < 30 m。

---

## 本版本修复的关键问题

| # | 问题 | 影响 |
|---|---|---|
| 1 | 服务端把多个校区的围栏合并下发（21 个虚拟打卡点横跨约 50 km） | 轨迹跑出围栏 → 有效里程恒为 0 |
| 2 | `computeShift()` 排在早退分支之后 | 轨迹被整体平移 600 m |
| 3 | `AppLocation.isMock()` 字段被 8 处直接读取 | 单点触发即判成绩违规 |
| 4 | `TrackRecorder.onLocationReceived` 吞掉定位 | recorder 里程恒为 0 |
| 5 | `location_providers_allowed` 缺 `fused`/`passive` | 应用拒绝定位 |
| 6 | 定位回调被二次坐标转换 | 位置偏出围栏数百米 |

完整根因分析见仓库 [`docs/真机调试记录.md`](../../blob/main/docs/真机调试记录.md)。

---

## 源码结构

```
injector/   注入器源码（Java）
patches/    smali 补丁描述脚本（自动生成，可重复应用）
tools/      构建 / 分析 / 调试 / 测试脚本
docs/       逆向分析报告与操作手册
```

## 许可

MIT，见 [LICENSE](../../blob/main/LICENSE)。
