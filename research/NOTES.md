# 研究笔记

## 反作弊机制面（客户端可观测部分）

| 检测 | 实现位置 | 强度 | 备注 |
|---|---|---|---|
| 模拟定位 | `AppLocation.isMock` 字段 + getter，**8 处直接读字段** | 弱 | 系统级 mock 必然置位，单点即可触发多种处置 |
| 定位前置门禁 | `LocationManager` 的 running / 权限 / GPS 可用性三处检查 | 弱 | mock provider 替换后 GPS 可用性检查失真 |
| 步频 | `StepSensorManager` → `RunStepTracker` | 中 | 可由步数注入伪造，但需与距离/时间自洽 |
| 200m 分段配速 | `RunLocationMetrics` | 中 | 分段离散化波动约 ±3 s/km |
| 最低里程 | 服务端 `CampusRunValidityRule` | 中 | 客户端捕获后可用于轨迹规划 |
| 需打卡数 | 服务端 `CampusRunValidityRule.requiredCheckpointCount` | 中 | 轨迹必须精确经过打卡点 |
| 围栏有效里程 | `RunRouteDistance.getCreditedMeters()` | **强** | 只统计落在服务端多边形内的部分 |
| 人脸核验 | `OfflineFaceVerifierKt` + 途中抽检 | **强** | 开跑 1 次 + 途中按里程抽检 |
| 双开检测 | `RuntimeCheatMonitor` | 弱 | 与模拟定位无关，独立通道 |

## 有价值的设计缺陷

1. **单一布尔字段承担全部检测职责**
   `isMock` 被 8 处直接读取而非统一走 getter，任何一处为 true 都会同时触发
   「中止定位 + 记作弊 + 判成绩违规」三重后果。**但这也意味着单点覆盖即可全解**。

2. **有效里程与 UI 里程是两个量**
   UI 显示原始轨迹长度，服务端认可的是多边形内的 creditedMeters。
   二者可以相差极大（实测 2.219 km vs 0 m），而用户完全看不出区别。

3. **围栏配置被无条件合并**
   `mergeFenceConfigs(displayConfigs)` 把多个校区/场地的围栏合并成一份，
   合并后的多边形与打卡点横跨上百公里。客户端若按「当前选中围栏」判定，
   而配置里混入了别的校区，就必然判错。

4. **mock provider 替换后 GPS 可用性检查失真**
   `isProviderEnabled("gps")` 与 `isLocationEnabled()` 的语义在 provider 被替换后
   不再可靠，而应用把它当作安全门禁使用。

## 坐标体系

围栏坐标为 **GCJ-02**。推送给系统需转 WGS-84，应用收到后再转回 GCJ-02。
广州一带 GCJ-02 相对 WGS-84 的偏移约 `(lat +0.0035, lon -0.0056)`。

本项目用**独立 Python 实现复刻**该转换，算出的坐标与真机实测值误差 **< 30 m**
（见 `tools/test_fence_algo.py` 第 5 组断言），三方交叉验证一致。
