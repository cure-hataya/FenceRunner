# FenceRunner

**校园跑定位与围栏机制研究工具** · A Research Toolkit for Campus Running Apps' Positioning & Geofencing Mechanisms

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![Android](https://img.shields.io/badge/android-8.0%2B-green)

---

## ⚠️ 合规声明 / Compliance Notice

**本项目仅供安全研究与教学使用（For security research and educational purposes only）。**

使用本工具前，请务必阅读并遵守以下要求：

1. **仅在获得明确授权的环境中使用。** 本工具用于研究移动应用的位置可信度（Location Integrity）、
   电子围栏（Geofencing）与反作弊（Anti-Cheat）机制。分析目标应用必须是你自己拥有的，
   或已获得组织明确书面授权进行安全评估的。

2. **不得用于学术不端或成绩造假。** 将本工具用于伪造运动记录、篡改考核数据、
   绕过任何机构的诚信评估流程，属于学术不端与欺诈行为，在多数司法辖区均属违法。
   **本项目作者不为任何此类用途提供支持，并不对使用者的行为承担任何责任。**

3. **遵守当地法律与所在机构的规定。** 逆向工程、反调试、篡改第三方应用在许多司法辖区
   受版权法与计算机欺诈相关法规约束。请自行确认你的行为合法，且不违反你与目标应用
   所有者之间的任何协议。

4. **本工具不包含任何第三方应用的代码。** 仓库中不含目标 App 的反编译产物，
   仅包含本项目自身的注入器源码、补丁描述脚本与分析工具。
   目标应用请自行从官方渠道获取。

5. **使用者自负全部责任。** 使用、修改或分发本工具所导致的任何后果，由使用者自行承担。

> 如果你不确定自己的使用是否合规，请先停止并咨询所在机构的 IT/合规部门或法律顾问。

---

## 这是什么

FenceRunner 是一个**针对校园跑类应用的定位链路研究工具集**。它把目标 App 反编译后的
关键调用点替换为可观测的钩子，并实现一个「受控位置提供者」，用来回答这类问题：

- 应用如何判断一个位置是**真实定位**还是**模拟定位**？判定点在哪些 API 上？
- 电子围栏的「有效里程」是**如何计算**的？为什么 UI 显示的距离和服务端认可的有效距离
  可能不一致？
- 反作弊系统会采集哪些**行为特征**（步频、配速区间、传感器、人脸抽检、双开检测）？
  哪些特征是**强信号**，哪些只是**噪声**？
- 客户端与服务端之间的**信任边界**在哪里？

本仓库同时提供一个完整可运行的实现，用以**验证上述研究结论**——
在一个真实的 Android 设备上，构造一条完全落在电子围栏内、满足全部判据的运动轨迹，
观察客户端与服务端各自的反应。

> 详细的逆向分析见 [`docs/真机调试记录.md`](docs/真机调试记录.md) 与
> [`docs/功能审计报告.md`](docs/功能审计报告.md)。

---

## 核心发现（研究结论）

以下是本项目在 Android 14 / MIUI 真机上实测得到的**机制性结论**，
它们本身就是这个 App 位置可信度设计的薄弱点清单：

| # | 发现 | 影响 |
|---|---|---|
| 1 | 客户端的「模拟定位」判定集中在 `AppLocation.isMock()`，且**字段被 8 处直接读取**（不止 getter） | 单一字段即可触发 `setError(-1002)` 中止定位、作弊事件记录、以及 `markAntiCheatViolation` 直接判成绩违规 |
| 2 | 「有效里程」取自 `routeDistance.getCreditedMeters()`，**只统计落在服务端围栏多边形内的部分**，与 UI 显示的原始轨迹长度是两个量 | 两者可以相差极大：UI 显示 2.219 km 而有效里程为 0 米 |
| 3 | 服务端下发的 `displayConfigs` 会被 `mergeFenceConfigs()` **合并成一份**，客户端围栏点因此可能横跨上百公里 | 任何「按围栏点生成轨迹」的实现都会跑出围栏 |
| 4 | 反作弊判据包含**步频**、**200m 分段配速**、**最低里程**、**打卡点数量**、**途中人脸抽检**、**双开检测** | 其中真正难以伪造的只有人脸与传感器一致性 |
| 5 | 系统定位总开关 `location_providers_allowed` 需要包含 `fused`/`passive` 才会让 `isLocationEnabled()` 返回 true | 注入 mock provider 后需额外处理，否则应用直接拒绝定位 |
| 6 | v1.7.16 新增越界距离判据 `OUTSIDE_DISTANCE_POLICY`：**越界累计距离 > 目标里程 × 0.3 判违规**（4 个新类 `OutsideFenceDistance*`） | 只要轨迹全程在围栏内且计分闸门常开，该判据永不触发；但它说明服务端开始关注「围栏外溜达再回来」的模式 |
| 7 | v1.7.16 围栏列表接口 `activeAreasList` **只在开跑后或离线配置同步时请求**；非开放时段 App 从不拉取围栏（HTTP 实证） | 「围栏无下发」是调用时机设计而非故障；离线配置同步链是唯一可在开跑前捕获服务端围栏的挂载点 |
| 8 | v1.7.16 开跑定位门槛改为 `isUsableForRunStart()`：`isRunLocationSource && !isMock && 时间戳合法 && 坐标合法`，且 App 同时订阅 `gps`/`fused`/`network` | 单点覆盖 `isMock` 后该门槛恒通过；`fused` 也必须被 mock provider 覆盖，否则真实坐标会混入 |

完整清单与复现细节见 [`docs/功能审计报告.md`](docs/功能审计报告.md)。
v1.7.15 → v1.7.16 的完整 diff 结论、围栏下发根因、官方更新分发链路核实与
22 个补丁的兼容性分析见 [`docs/逆向结论-v1.7.16.md`](docs/逆向结论-v1.7.16.md)。

---

## 技术原理

### 定位链路的三层结构

```
系统 GPS / network provider
        │
        │   ① Android LocationManager（系统层）
        ▼
┌───────────────────────────────────────┐
│  mock provider（替换系统的 gps/network）│  ← 位置从这里进入
│  位置 = 围栏轨迹上的点（WGS-84）        │
└───────────────────────────────────────┘
        │   ② App 的 LocationManager 回调
        ▼
┌───────────────────────────────────────┐
│  AppLocation（App 自己的位置模型）        │  ← isMock 判定点
│  GPS → GCJ-02 坐标转换                   │
└───────────────────────────────────────┘
        │   ③ TrackRecorder / RunRouteDistance
        ▼
┌───────────────────────────────────────┐
│  里程累计 · 围栏判定 · 配速分段 · 人脸调度  │  ← creditedMeters 在这里
└───────────────────────────────────────┘
```

### 轨迹是怎么生成的

不是「随便画一条线」，而是要同时满足客户端与服务端的全部判据：

1. **围栏聚类**：服务端把多个校区/场地的围栏合并下发（实测 21 个虚拟打卡点
   横跨约 50 公里）。用 2.2 km 邻域聚类挑出**属于当前围栏的那一簇**（21 → 20），
   否则轨迹会跑进别的校区。
2. **沿围栏环插值**：以 1 m 间距沿打卡点环插值，每个打卡点**精确落在轨迹上**
   （误差 0 m），保证打卡判定命中。
3. **时间轴与速度一致**：相邻点的时间戳按 `距离 / 速度` 计算，保证
   「位移 / 时间」比值等于目标配速（默认 330 s/km）。
4. **坐标系**：围栏坐标为 GCJ-02，推送前转换到 WGS-84；
   应用收到后再转回 GCJ-02，误差 < 1 m。

算法实现见 [`injector/src/com/autobrush/inject/AutoBrushFence.java`](injector/src/com/autobrush/inject/AutoBrushFence.java)，
单元测试见 [`tools/test_fence_algo.py`](tools/test_fence_algo.py)（17 项）。

---

## 仓库结构

```
FenceRunner/
├── README.md                   ← 本文件
├── LICENSE
├── injector/                   ← 注入器源码（Java）
│   ├── src/com/autobrush/inject/
│   │   ├── AutoBrush.java          核心状态机：轨迹推进、喂点、开关
│   │   ├── AutoBrushFence.java     围栏捕获、聚类、轨迹生成
│   │   ├── AutoBrushPolicy.java    捕获服务端下发的判据（配速/里程/打卡）
│   │   ├── AutoBrushSpoof.java     定位坐标改写
│   │   ├── AutoBrushUi.java        应用内悬浮控制面板
│   │   ├── AutoBrushReceiver.java  ADB 广播入口
│   │   ├── CoordTransform.java      GCJ-02 ⇄ WGS-84
│   │   └── MockLocation.java       系统级 mock provider
│   └── stub/android/           Android API 桩（仅供 PC 端编译）
├── patches/                    ← smali 补丁描述脚本（可重复应用）
│   ├── apply_all.py            批量应用入口
│   ├── patch_*.py               16 个文件、22 个插入点
│   └── README.md               各插入点对应的「被绕过的信任边界」对照表
├── tools/                      ← 构建 / 分析 / 调试 / 测试工具
│   ├── package.sh               打包流程（apktool → 编译注入器 → 注入 → 签名）
│   ├── config.py                目标包名等配置（换同类应用改这里）
│   ├── gen_patches.py           从打过补丁的 smali 提取补丁点
│   ├── patch_bounds.py          补丁点边界的人工校对表
│   ├── dev.sh                   设备调试脚本（doctor/setup/run/verify/…）
│   ├── run_flow.py              一键开跑状态机（按页面文本决策）
│   ├── ui.py                    uiautomator 精确点击工具
│   ├── func_test.py             核心算法功能测试（16 项）
│   ├── test_fence_algo.py       围栏轨迹算法测试（17 项）
│   ├── dex_link_check.py        跨 dex 链接完整性检查
│   ├── stub_signature_check.py  桩签名 vs 真机 framework 一致性校验
│   └── e2e_test.py              端到端冒烟测试
├── docs/                       ← 分析报告与操作手册
│   ├── 真机调试记录.md            完整调试过程与根因分析
│   ├── 功能审计报告.md            定位/围栏/反作弊机制审计
│   ├── 跑步规则对照.md            目标 App 规则逐条对照
│   ├── 使用手册.md                操作说明
│   ├── 验证报告.md                实测验证数据
│   ├── v9自检清单.md              自检清单
│   ├── 逆向结论-v1.7.16.md        v1.7.15→v1.7.16 diff 与更新分发链路核实
│   └── 进度存档.md                完整工作日志与踩坑记录
└── research/NOTES.md           ← 反作弊机制面清单与设计缺陷分析
```

---

## 在线展示 / Live Demo

研究过程中发现，目标平台厂商在同一腾讯云账号（COS APPID `1301487603`，与官方
APK 分发桶 `app.gscakids.com` 同属一个账号）上部署了一个 Web 端演示站点：

> **[燃动青春Pro · 校园阳光跑](https://zxx2023-1301487603.cos.ap-guangzhou.myqcloud.com/xyp-pro/index.html)**
> <https://zxx2023-1301487603.cos.ap-guangzhou.myqcloud.com/xyp-pro/index.html>

**此网址并非本仓库作者构建的页面，也不是本项目的逆向构建 Demo。** 它是目标 App
厂商自行部署的 Web 端演示（`xyp-pro` 与其 API 域名 `xyp.gscakids.com` 同源），
本仓库仅在研究中将其作为「被分析平台的界面与功能展示」收录引用，收录行为不代表
作者参与其构建、部署或维护，也不代表对其内容与服务的任何认可。该站点的可用性、
内容变更与下线均由其部署方决定，与本仓库无关。

---

## 构建

### 前置条件

| 依赖 | 版本 | 说明 |
|---|---|---|
| JDK | 8+ | 编译注入器 |
| Android Build Tools | 任意 | `d8`、`zipalign`、`apksigner` |
| apktool | 2.x | 反编译/回编译目标 App |
| Python | 3.8+ | 分析与测试脚本 |
| adb | 任意 | 真机调试 |

### 步骤

```bash
# 0. 获取构建工具链（JDK / apktool / build-tools，全部走国内镜像）
bash tools/fetch_toolchain.sh

# 1. 获取目标应用（自行从官方渠道获取，本仓库不提供）
#    将其放到 work/ 目录，命名为 app.apk

# 2. 反编译
apktool d -f work/app.apk -o work/smali_out

# 3. 应用补丁（三层：插入式 8 个 + 方法级替换 8 个 + AndroidManifest）
export SMALI_DIR=$PWD/work/smali_out
python3 patches/apply_all.py

# 4. 编译注入器 → classes6.dex
bash tools/package.sh

# 5. 签名并安装
bash tools/dev.sh install
```

> `tools/package.sh` 会完成：apktool build → javac + d8 编译注入器 →
> 注入 `classes6.dex` → zipalign → apksigner 签名。
> 签名密钥请自行生成（**不要提交到仓库**）。

### 验证构建

```bash
python3 tools/func_test.py             # 16 项核心算法测试
python3 tools/test_fence_algo.py       # 17 项围栏轨迹算法测试
python3 tools/dex_link_check.py out/app.apk   # 跨 dex 引用完整性
```

### 验证「重新构建 == 已发布版本」

这是最关键的自检 —— 补丁集的价值全在于它能否复现已发布 APK：

```bash
# 全新反编译 → 打补丁 → 与已发布 APK 反解结果做 CFG 归一化比对
python3 tools/verify_patches.py --apk 原版.apk --truth 发布版.apk

# 只比对语义（消解注释 / .line / 标签重编号噪声）
python3 tools/cmp_smali.py <补丁后的smali根> <基准smali根>
```

实测结果：

| 层级 | 结果 |
|---|---|
| smali 语义（CFG 归一化） | **38250 / 38251 个文件一致** |
| manifest 语义（权限 / 接收器 / 广播 action） | **三项完全一致** |
| dex 指令级（classes3.dex 全量方法） | **55339 / 55341 个方法指令完全一致** |

剩余差异：1 个高德 SDK 第三方文件 `com/autonavi/.../b.smali` 的 apktool 往返产物
（`.catchall` 结构重建时重排，与本项目补丁无关）；2 个方法仅**物理寄存器分配不同**
（`v6↔v3`、`v50/v51↔v48/v49`），操作与取值完全相同，语义等价。

---

## 设备准备

```bash
bash tools/dev.sh setup     # 配置系统级 mock 授权与运行时权限
bash tools/dev.sh doctor    # 一键自检 10 项前置条件
```

`setup` 会设置四项缺一不可的系统配置：

```bash
appops set <pkg> android:mock_location allow          # 真正的开关
settings put secure mock_location 1
settings put secure mock_location_app <pkg>
settings put secure location_providers_allowed +gps,+network,+fused,+passive
```

> 最后一项的 `fused`/`passive` 容易被忽略：缺了它们，
> `LocationManagerCompat.isLocationEnabled()` 会返回 false，应用直接拒绝定位。

---

## 使用

```bash
bash tools/dev.sh run       # 自动走到「开始跑步」
bash tools/dev.sh verify    # 跑动中体检：状态面板 / 位置 / 里程 / 防作弊
bash tools/dev.sh toggle    # 关闭，恢复设备真实定位
```

详细操作（含手动流程）见 [`docs/使用手册.md`](docs/使用手册.md)。

---

## 已知限制

- **人脸核验无法自动化**：本工具只强制「核验结果」，摄像头界面照常弹出，
  仍需真人在设备前完成。这是刻意保留的设计。
- **mock provider 的副作用**：Android 不会在应用进程被杀时自动移除 test provider，
  直接杀进程会让设备真实定位失效直到下次打开该应用。
  工具已实现启动时清理，但仍建议用完显式关闭。
- **服务端仍可能拒绝**：客户端侧全部判据满足并不保证服务端认可，
  服务端可能另有速率曲线、传感器一致性、账号历史行为等校验。

---

## 自行构建

本仓库**不提供预编译安装包**（构建产物含第三方应用内容，不适合随源码分发）。
请自行从官方渠道取得目标应用后按下面的流程构建：

```bash
# 1. 反编译目标应用
apktool d -f work/app.apk -o work/smali_out

# 2. 应用补丁（22 个插入点）
export SMALI_DIR=$PWD/work/smali_out
python3 patches/apply_all.py

# 3. 编译注入器 → classes6.dex 并注入
bash tools/package.sh

# 4. 签名并安装
bash tools/dev.sh install
```

构建完成后即可得到可运行安装包。实测产物的 SHA-256 为
`dbd0af18e32d7dad311e892cc43daf50b2350b55c52666e9c086254907f13db1`
（用于核对构建是否一致；不同 apktool / 编译环境可能产生字节差异，
此时以功能验证为准，见 [`docs/验证报告.md`](docs/验证报告.md)）。

| | |
|---|---|
| 包名 | `com.gscakids.campusrun.a8fe61b7491164303a149007e9fc18d05` |
| 桌面图标 | `燃动青春·刷圈v24` |
| 系统要求 | Android 8.0+（实测 Android 14 / MIUI） |

安装后必须先执行 `bash tools/dev.sh setup` 配置系统级 mock 授权，否则应用会拒绝定位。

> **构建产物说明**：生成的 APK 是对目标应用的研究性重打包版本，
> 内含该应用的代码与资源，仅用于**经授权环境下的安全研究**。
> 本仓库分发的源码、补丁描述脚本与分析工具**不包含该应用的任何代码**。

---

## 引用

如果你在论文、课程作业或安全研究中使用了本项目的分析结论，请引用：

```bibtex
@software{fencerunner,
  title  = {FenceRunner: A Research Toolkit for Campus Running Apps'
            Positioning and Geofencing Mechanisms},
  note   = {Reverse engineering notes on location integrity and
            anti-cheat detection surfaces in campus fitness applications},
  year   = {2026},
  url    = {https://github.com/cure-hataya/FenceRunner}
}
```

---

## License

MIT License — 见 [LICENSE](LICENSE)。

**再次提醒**：本工具仅供安全研究与教学使用，不得用于学术不端或违反任何机构规则的行为。
