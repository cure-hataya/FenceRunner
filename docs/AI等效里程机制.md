# AI 等效里程机制分析

> 分析对象：校园跑客户端 v1.7.11（com.gscakids.campusrun）
> 方法：DEX 静态分析（androguard 反汇编）+ 真机界面核对
> 日期：2026-12-18

---

## 结论先行

1. **AI 等效里程不参与跑步数据上传，不会导致上传数据被判不合规。**
   上传体（结算 + 轨迹点）里没有任何等效/抵扣字段；等效记录本身在本版本
   是纯本地数据，无法上传。

2. **AI 等效里程与有效里程是两个并列、独立的字段。**
   客户端从服务端读两个数、各自格式化显示，全程不做任何合并运算。
   语义上等效里程是「**抵扣**」（`aiOffsetDistance` / `aiOffsetTimes`），
   方向是用等效里程去补目标缺口，而不是反向污染有效里程。

3. **本版本的 AI 等效功能处于「演示模式」**——训练页明示
   `AI等效运动 · 演示模式`，且 App 内只有人脸/帽子/姿态模型，
   **没有运动识别模型**；等效记录仅存本地。

---

## 一、数据模型：三个字段名的对应关系

服务端进度接口返回 `CampusRunProgressDto`，经
`CampusRunSummaryRiskRepositoryKt.toDomain` 映射为领域模型
`CampusRunProgress`，再由 `MainActivityKt.toSunshineSemesterProgress`
格式化为界面文案。三层各自独立取数：

```
CampusRunProgressDto (JSON 响应)
  ├─ actualDistance    → validDistanceMeters     ← 有效里程
  ├─ aiOffsetDistance  → equivalentDistanceMeters ← AI等效里程
  ├─ totalDistance     → totalDistanceMeters
  ├─ rewardDistance    → rewardDistanceMeters     ← 奖励距离
  ├─ aiOffsetTimes     → aiOffsetTimes            ← AI抵扣次数
  ├─ qualifiedTimes    → qualifiedCount           ← 达标次数
  ├─ planDistance      → targetDistanceMeters     ← 目标距离
  └─ progressPercent   → progressPercent          ← 进度百分比（服务端算）
```

### 界面渲染（`toSunshineSemesterProgress` 反汇编摘要）

```java
validDistanceText        = format("%.2f",     p.getValidDistanceMeters()/1000);
targetDistanceText       = format("%.2f",     p.getTargetDistanceMeters()/1000);
fraction                 = (float)(p.getProgressPercent()/100.0);
validRunCountText        = p.getValidRunCount() + " 次";
qualifiedRunCountText    = p.getQualifiedCount() + " 次";
aiEquivalentDistanceText = format("%.2f km", p.getEquivalentDistanceMeters()/1000);
```

**六个字段各自独立读取、独立格式化，没有任何一个把等效里程加进有效里程。**

### 映射层无算术

`toDomain` 的反汇编中**浮点运算指令数为 0**（`add-double`/`sub-double`/
`mul-double`/`div-double` 全部不存在）——它只是把服务端返回的
`JsonElement` 逐个转成数值搬进构造函数。

---

## 二、上传链路：等效里程完全不参与

### 跑步结算请求体 `CampusRunSettlementRequest`（18 个字段，全量）

```
avgCadence  avgPace  avgSpeed  avgStride  calories
cheatFlag   checkpointPassCount  clientSubmissionId
distance    duration  lastSequence  maxSpeed
recordId    riskScore  sessionId  stepCount
```

**无 equivalent / aiOffset / offset 任何字段。**

### 轨迹点上传 `CampusTrackBatchRequest` / `CampusTrackPointDto`

```
批次：batchId  deviceId  points  recordId  sequenceStart  sessionId
单点：accuracyMeters  cadenceSpm  eventType
      latitude  longitude  sequence  speedMps  timestamp
```

只有定位点、步频、事件类型。**无等效字段。**

### 反作弊判据 `CampusCheatBundleDto`（服务端下发）

```
cadence（步频） detect（检测） face（人脸）
interrupt（中断） multi（双开） whitelistApplied
```

**无 AI / 等效相关判据。**

### 链路分离

| 用途 | 接口 / 仓库 |
|---|---|
| 进度查询（只读） | `CampusRunSummaryRiskService`：`currentProgress` / `progressByPlan` / `progressList` / `refreshProgress` |
| 轨迹上传 | `CampusRunUploadRepository` |
| 跑步结算 | `CampusRunSettlementRepository` |
| 反作弊 | `CampusAntiCheatRepository` |

进度查询与上传/结算是**两条完全独立的链路**。

---

## 三、这个功能在本版本是「演示模式」

| 证据 | 说明 |
|---|---|
| 训练页标题 | `AI等效运动 · 演示模式`（位于 `AiEquivalentFeatureKt.EquivalentTrainingScreen`） |
| 模型文件 | APK 内只有 `mlkit_pose`（姿态）、`hat_classifier.onnx`、`mlkit_label_default_model`（人脸）——**没有运动识别模型** |
| 网络层 | `network/campus/model` 包内**没有任何** Ai / Equivalent / Offset 类型 |
| 仓库层 | `network/campus/repository` 包内**没有任何** Ai / Equivalent / Offset 仓库 |
| 本地记录 | `EquivalentExerciseRecord`、`AiTrainingRecord` 只被 `AiEquivalentFeatureKt`（UI）引用 |

即：**等效运动记录（运动类型、时长、相似度分、折算距离）只存在本机，
既不进入上传体，也不进入任何网络请求。**

### 折算算法（客户端可见部分）

`EquivalentSport` 枚举每个运动类型带一组参数：

| 字段 | 含义 |
|---|---|
| `baseMetersPerMinute` | **每分钟折算米数**（换算系数，按运动类型查表） |
| `targetSeconds` | 目标时长 |
| `name` / `subtitle` / `icon` / `accent` | 展示用 |

`EquivalentExerciseRecord` 记录：`sportType`、`actualDurationMillis`、
`equivalentDurationMillis`、`equivalentDistanceMeters`、`similarityScore`
（AI 相似度分）、`createdAt`、`studentId`。

推算：**等效距离 = 运动时长 × baseMetersPerMinute**。

---

## 四、与有效里程的关系

### 已证实的部分

- 有效里程（`validDistanceMeters`）来自服务端对**跑步轨迹**的结算，
  与围栏内 creditedMeters 是同一条链路（见《真机调试记录》）。
- AI 等效里程（`equivalentDistanceMeters`）来自服务端的 `aiOffsetDistance`，
  与跑步轨迹**无关**。
- 二者**没有数值上的加减关系**（客户端零运算，字段并列）。

### 字段命名指向的语义

服务端字段叫 `aiOffsetDistance` / `aiOffsetTimes`（**抵扣**），
而不是 `aiEquivalentDistance` 单独计奖，说明其设计意图是：

> AI 识别出的等效运动，用来**抵扣**目标缺口（次数或里程），
> 而不是产生一条新的「有效跑步」。

它不产生新的有效跑步记录，因此：
- 不影响打卡点命中判定
- 不影响围栏内 creditedMeters
- 不影响配速、步频、人脸、双开等任何反作弊判据

### 客户端无法证明的部分（诚实标注）

**服务端计算 `progressPercent` 与达标判定时，是否把等效里程计入其中，
无法从客户端确定。** 进度百分比是服务端算好的单个数值，客户端只做
`progressPercent/100` 后直接画进度条。

不过从 App 自带的规则页可作如下推断（属推断，非实证）：

```
目标统计方式    按跑步次数
计划目标        45.00 次
单次最低里程    2.00 公里
单次最高里程    2.00 公里
每日最多计入    1 次
要求打卡点      4 个
打卡达标方式    仅按总数达标
打卡顺序        无序（任意点位）
跑中人脸校验    2次 · 随机里程
```

达标以**次数**为准，而 `aiOffsetTimes`（抵扣次数）与 `qualifiedTimes`
（达标次数）是两个独立字段——最合理的解释是：
等效运动可抵扣「次数」，其折算里程同时进入 km 口径展示，
但**不新增有效跑步次数，也不产生轨迹**。

---

## 五、真机界面核对（2026-12-18 16:35）

```
本学期目标进度          4.00 km ━━━━━●━━━━━━ 2.00 km
👟 2 次     📅 2 次     🏃 0.00 km
有效跑步    达标次数    AI等效里程
```

- 刷圈状态：OFF，mock provider 数为 0（真实定位已恢复）
- AI 等效里程 `0.00 km` 与「演示模式 + 无记录」的现状一致
- `getEquivalentDistanceMeters` 在全包内只有 5 处引用，
  **全部是展示用途**（阳光跑页、历史页学期小结、个人页、AI 功能自身界面），
  无一处参与有效里程的计算或上报

> 一处待澄清：`有效跑步 2 次` 与 `有效里程 2.00 km` 在单次 2.00 km 的规则下
> 并不自洽（2 × 2.00 = 4.00）。这说明 `validDistanceMeters` 的服务端口径
> 与「有效次数 × 单次里程」不同（可能是按周期而非全学期统计），
> 属服务端口径问题，与本主题无关。

---

## 六、对使用者的实际影响

| 问题 | 答案 |
|---|---|
| AI 等效里程为 0 会让跑步成绩不合规吗？ | **不会**。它与跑步记录的上传和合规判定完全无关 |
| 需不需要手动去凑 AI 等效里程？ | **不需要**，且在本版本也无法上传 |
| 它会影响有效里程/达标次数吗？ | 不会。客户端不合并；服务端若把它计入目标抵扣，也只影响「抵扣次数」这一独立口径 |
| 唯一实际影响 | 它是一个**展示位**：显示服务端算出的等效里程总数，当前恒为 0.00 km |

---

## 附：本轮新增工具

`tools/dexdis.py` —— 基于 androguard 的纯 Python DEX 反汇编工具，
**不依赖 Java / apktool**（在受限网络环境下尤其有用）：

```bash
DEX_DIR=/path/to/dexs python3 tools/dexdis.py classes <子串>        # 找类
DEX_DIR=/path/to/dexs python3 tools/dexdis.py fields  <类名>         # 列字段
DEX_DIR=/path/to/dexs python3 tools/dexdis.py methods <类名>         # 列方法
DEX_DIR=/path/to/dexs python3 tools/dexdis.py method  <类名> <方法>  # 反汇编
DEX_DIR=/path/to/dexs python3 tools/dexdis.py findstr <字符串>       # 反查引用该字符串的方法
DEX_DIR=/path/to/dexs python3 tools/dexdis.py grep   <字符串>       # 全包搜字符串
```

安装：`pip3 install androguard -i https://pypi.tuna.tsinghua.edu.cn/simple`
（国内镜像；apktool 可从 `https://mirrors.cloud.tencent.com/nexus/repository/maven-public/org/apktool/apktool-cli/` 取）
