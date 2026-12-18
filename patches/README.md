# 自动生成的补丁脚本

共 16 个文件、22 处插入点。

用法：

```bash
export SMALI_DIR=/path/to/smali_out
python3 apply_all.py
```

这些脚本由 `gen_patches.py` 从打过补丁的 smali 中自动提取，
锚点为插入位置处的原始代码片段，可重复执行（已打过补丁的会跳过）。

| 文件 | 补丁脚本 | 插入点数 |
|---|---|---|
| `smali_classes3/com/example/xyp/XypApplication.smali` | `patch_smali_classes3_com_example_xyp_XypApplication.py` | 1 |
| `smali_classes3/com/example/xyp/util/StepSensorManager.smali` | `patch_smali_classes3_com_example_xyp_util_StepSensorManager.py` | 1 |
| `smali_classes3/com/example/xyp/location/LocationForegroundService$startForegroundLocation$1.smali` | `patch_smali_classes3_com_example_xyp_location_LocationForegroundService_startForegroundLocation_1.py` | 1 |
| `smali_classes3/com/example/xyp/location/LocationManager$locationListener$1.smali` | `patch_smali_classes3_com_example_xyp_location_LocationManager_locationListener_1.py` | 1 |
| `smali_classes3/com/example/xyp/location/TrackRecorder.smali` | `patch_smali_classes3_com_example_xyp_location_TrackRecorder.py` | 2 |
| `smali_classes3/com/example/xyp/location/LocationForegroundService.smali` | `patch_smali_classes3_com_example_xyp_location_LocationForegroundService.py` | 2 |
| `smali_classes3/com/example/xyp/location/LocationManager.smali` | `patch_smali_classes3_com_example_xyp_location_LocationManager.py` | 3 |
| `smali_classes3/com/example/xyp/location/AppLocation.smali` | `patch_smali_classes3_com_example_xyp_location_AppLocation.py` | 2 |
| `smali_classes3/com/example/xyp/network/campus/run/CampusRunCoreManager.smali` | `patch_smali_classes3_com_example_xyp_network_campus_run_CampusRunCoreManager.py` | 1 |
| `smali_classes3/com/example/xyp/fence/FenceManager.smali` | `patch_smali_classes3_com_example_xyp_fence_FenceManager.py` | 1 |
| `smali_classes3/com/campus/run/MainActivity.smali` | `patch_smali_classes3_com_campus_run_MainActivity.py` | 1 |
| `smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2$verifyResult$1$1.smali` | `patch_smali_classes3_com_campus_run_SunshineRunFeatureKt_RunTrackingFeature_12_13_1_2_verifyResult_1_1.py` | 1 |
| `smali_classes3/com/campus/run/OfflineFaceVerifierKt.smali` | `patch_smali_classes3_com_campus_run_OfflineFaceVerifierKt.py` | 2 |
| `smali_classes3/com/campus/run/SunshineRunFeatureKt$PreRunFaceGate$5$1$1$2$identityResult$1$1.smali` | `patch_smali_classes3_com_campus_run_SunshineRunFeatureKt_PreRunFaceGate_5_1_1_2_identityResult_1_1.py` | 1 |
| `smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$10$1$1$identityResult$1$1.smali` | `patch_smali_classes3_com_campus_run_SunshineRunFeatureKt_RunTrackingFeature_12_10_1_1_identityResult_1_1.py` | 1 |
| `smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2.smali` | `patch_smali_classes3_com_campus_run_SunshineRunFeatureKt_RunTrackingFeature_12_13_1_2.py` | 1 |

---

## ⚠️ 两层补丁模型（2026-12-18 修正）

补丁分两层，`apply_all.py` 会依次应用：

| 层 | 目录 | 机制 | 文件数 |
|---|---|---|---|
| 插入式 | `patches/` | 在原代码锚点前**插入**代码 | 8 |
| 方法级 | `patches/method/` | **整体替换**某个方法的方法体 | 8 |

### 为什么需要方法级替换

插入式补丁无法表达「替换」语义，而这些改动是必需的：

| 改动 | 例子 | 缺失后果 |
|---|---|---|
| 寄存器声明递增 | `.locals 7` → `.locals 9` | dex verifier 拒绝整个类（用了越界寄存器） |
| 常量替换字段读取 | `iget-boolean v0, p0, ...->isMock:Z` → `const/4 v0, 0x0` | 模拟定位判定仍会触发 |
| 分支反转 + 改写 | `if-eqz v0, :cond_12` → `if-nez v0, :autobrush_running_ok` + 标签 | **running 前置门禁仍生效，注入会被拦掉** |
| check-cast 替换为判定块 | `check-cast p1, ...OfflineIdentityDecision;` → isEnabled 块 | 人脸核验仍走原判定 |

### 为什么方法级替换不会踩标签编号的坑

smali 的标签是**方法内作用域**。把整个方法体换成基准版本后，
方法内的 `:cond_N` / `:goto_N` 自洽，与文件中其他方法互不干扰，
因此补丁可以直接作用于干净的原始反编译产物，无需关心汇编器的标签重编号。

### 曾经的坑：锚点自引用

v1 的补丁里，`OfflineFaceVerifierKt` 的锚点写成了 `:autobrush_face_loop_entry`
——那是我自己插入的标签，干净文件里根本不存在，导致该补丁**只对已经打过
补丁的文件生效**，对全新反编译产物直接失败。
现在改为方法级替换后不再有这个问题。

---

## 可复现性验证

```bash
# 一键自检：全新反编译 → 打补丁 → 与已发布 APK 反解结果比对
python3 tools/verify_patches.py --apk 原版.apk --truth 发布版.apk

# 只比对语义（消解注释 / .line / 标签重编号噪声）
python3 tools/cmp_smali.py <补丁后的smali根> <基准smali根>
```

实测结果：**语义一致 38250 / 38251 个文件**。
唯一差异是高德 SDK 第三方文件 `com/autonavi/aps/amapapi/utils/b.smali` 的
apktool 往返产物（`.catchall` 结构在重建时重排），与本项目补丁无关；
「仅在基准中」多出的 64 个文件是构建期注入的 `classes6.dex`，原始 APK 中不存在。

---

## 补丁点的技术含义

每个插入点都对应目标 App 中一个具体的**信任边界**，下表列出这些边界
及其被绕开的方式（这本身是本项目最有研究价值的部分）：

| 目标类 | 插入点作用 | 绕过的机制 |
|---|---|---|
| `XypApplication.onCreate` | 启动注入器 + 诊断 Toast | — |
| `StepSensorManager` | 注入步数（>=0 覆盖原值） | 步频一致性检查 |
| `AppLocation.<init>` | 强制 `isMock = false` | 客户端的模拟定位判定（8 处字段读取） |
| `AppLocation.isMock()` | 恒返回 false | 同上（getter 路径） |
| `LocationManager$locationListener$1.onLocationChanged` | 定位欺骗入口 | 系统定位 → App 位置模型的转换链路 |
| `LocationManager`（3 处） | 放行 running / 权限 / GPS 可用性检查 | 定位前置门禁 |
| `TrackRecorder.onLocationReceived` | 拦截真实定位 | 位置点入库前的过滤 |
| `TrackRecorder`（结束回调） | 同步停止喂点 | — |
| `LocationForegroundService`（3 处） | 捕获有效性规则 / 捕获 LocationManager 实例 | 配速上下限、最低里程、需打卡数 |
| `CampusRunCoreManager` | 捕获反作弊策略 | 步频 / 人脸 / 中断检测策略 |
| `FenceManager.applyConfigs` | 捕获围栏配置（多边形 + 打卡点） | 电子围栏范围与打卡点判定 |
| `MainActivity.onCreate` | 挂载悬浮控制面板 | — |
| `OfflineFaceVerifierKt`（2 处） | 跳过帧数检查 / 直接返回 passed | 人脸核验结果判定 |
| `SunshineRunFeatureKt$*`（4 处） | 强制 `decision = passed` | 开跑前核验 + 途中抽检的结果判定 |

## 可复现性验证

补丁脚本的插入内容与锚点均由人工逐点核对（见 `tools/patch_bounds.py` 的
`MANUAL_BOUNDS` 表），并做过**往返一致性验证**：

1. 从打过补丁的 smali 中删除每个插入块 → 得到「未打补丁」版本
2. 运行 `apply_all.py` 重新应用
3. 与原始打补丁版本**逐字节比对**

**22/22 个插入点往返完全一致**。

```bash
# 验证脚本会打印每个插入点的插入内容与锚点，人工核对用
python3 tools/gen_patches.py <smali_out> /tmp/patches
```

> 换用其它目标应用时，`patches/` 中的类路径需要重新定位
> （类名与包名属于目标应用自身）；注入器源码与工具链可直接复用。
