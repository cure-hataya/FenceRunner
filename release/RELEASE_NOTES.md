# FenceRunner v1.0.0

**校园跑定位与围栏机制研究工具** — A Research Toolkit for Campus Running Apps' Positioning & Geofencing Mechanisms

---

## ⚠️ 使用前必读 / Read Before Use

本工具**仅用于安全研究与教学**。使用前请确认：

- ✅ 你拥有目标应用，或已获得**明确的书面授权**进行安全评估
- ✅ 你的使用行为**符合当地法律**与所在机构的规定
- ❌ **不得**用于学术不端、伪造运动记录、绕过任何机构的诚信评估流程

完整合规声明见 [README](https://github.com/cure-hataya/FenceRunner/blob/main/README.md)。

> **关于本 Release 附带的 APK**：它是对目标应用的研究性重打包版本，
> 内含该应用的代码与资源，仅用于**经授权环境下的安全研究**。
> 若该应用的权利人提出异议，请直接删除本 Release 中的 APK 资产 ——
> 仓库中的源码、补丁描述脚本与分析工具不包含该应用的任何代码，可独立使用。

---

## 资产

| 资产 | 大小 | 说明 |
|---|---|---|
| `FenceRunner-v1.0.0.apk` | 353 MB | 可直接安装的运行包（Android 14 / MIUI 实测） |
| `SHA256SUMS.txt` | 1 KB | SHA-256 校验和 |

> GitHub Release 资产单文件上限为 2 GB，因此**直接提供完整 APK，无需分卷合并**。

### 下载与安装

```bash
# 1. 下载 FenceRunner-v1.0.0.apk 与 SHA256SUMS.txt

# 2. 校验（推荐）
shasum -a 256 -c SHA256SUMS.txt
# 期望：FenceRunner-v1.0.0.apk: OK

# 3. 安装
adb install -r FenceRunner-v1.0.0.apk
```

- SHA-256：`dbd0af18e32d7dad311e892cc43daf50b2350b55c52666e9c086254907f13db1`
- 包名：`com.gscakids.campusrun.a8fe61b7491164303a149007e9fc18d05`
- 桌面图标名称：`燃动青春·刷圈v24`
- 系统要求：Android 8.0+（实测 Android 14 / MIUI）

---

## 设备准备（安装后必做）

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

完整根因分析见 [`docs/真机调试记录.md`](https://github.com/cure-hataya/FenceRunner/blob/main/docs/真机调试记录.md)。

---

## 研究结论摘要

| # | 发现 | 影响 |
|---|---|---|
| 1 | 客户端「模拟定位」判定集中在 `AppLocation.isMock()`，且**字段被 8 处直接读取**（不止 getter） | 单一字段即可触发定位中止 + 作弊事件记录 + 直接判成绩违规 |
| 2 | 「有效里程」取自 `routeDistance.getCreditedMeters()`，只统计落在服务端围栏多边形内的部分 | 与 UI 显示的原始轨迹长度是两个量（实测 2.219 km vs 0 m） |
| 3 | 服务端下发的多校区围栏会被 `mergeFenceConfigs()` 合并成一份 | 围栏点可能横跨上百公里，任何「按围栏点生成轨迹」的实现都会跑出围栏 |
| 4 | 反作弊判据含步频、200 m 分段配速、最低里程、打卡点数量、途中人脸抽检、双开检测 | 真正难伪造的是人脸与传感器一致性 |

---

## 源码结构

```
injector/   注入器源码（Java）
patches/    smali 补丁描述脚本（自动生成，可重复应用）
tools/      构建 / 分析 / 调试 / 测试脚本
docs/       逆向分析报告与操作手册
research/   研究笔记与机制面清单
```

## 许可

MIT，见 [LICENSE](https://github.com/cure-hataya/FenceRunner/blob/main/LICENSE)。
