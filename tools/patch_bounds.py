#!/usr/bin/env python3
"""
人工校对的补丁边界表。

自动提取器（gen_patches.py）用启发式规则判断插入块的结束位置，
对控制流复杂的插入点不可靠（例如一个插入块跨越多个空行、
或以 `return v0` 这种无 `->` 的语句结尾）。

这张表按「结束标志」精确指定每个插入块的边界 —— 每个补丁点用
(文件相对路径, 补丁注释里的特征串, 结束标志串) 三元组描述：

  · 结束标志串 = 插入块最后一行之后的第一条**原始代码**
    （它就是补丁的锚点，插入内容会插到它之前）
  · 结束标志为空串表示该插入块一直延伸到下一个补丁点

表格由人工逐点核对生成，权威性高于启发式规则。
"""

# (文件相对路径, 注释特征串, 结束标志)
MANUAL_BOUNDS = [
    # ── Application 启动：启动注入器 + 诊断 Toast（两段相邻，合并为一个插入块）──
    ('smali_classes3/com/example/xyp/XypApplication.smali',
     '# [AutoBrush] 启动内置注入器',
     '    .line 26'),

    # ── 步数注入：命中则直接返回，标签后接原逻辑 ──
    ('smali_classes3/com/example/xyp/util/StepSensorManager.smali',
     '# [AutoBrush] 注入步数',
     '    .line 237'),

    # ── isMock 恒 false：构造函数内强制写 0 ──
    ('smali_classes3/com/example/xyp/location/AppLocation.smali',
     '# [AutoBrush] 强制 isMock = false',
     '    iput-boolean v1, v0, Lcom/example/xyp/location/AppLocation;->isMock:Z'),
    ('smali_classes3/com/example/xyp/location/AppLocation.smali',
     '# [AutoBrush] 恒返回 false',
     '    return v0'),

    # ── 捕获服务端有效性规则（两处）──
    ('smali_classes3/com/example/xyp/location/LocationForegroundService$startForegroundLocation$1.smali',
     '# [AutoBrush] 捕获服务端下发的有效性规则',
     '    if-eqz v6, :cond_2c'),
    ('smali_classes3/com/example/xyp/location/LocationForegroundService.smali',
     '# [AutoBrush] 捕获服务端下发的有效性规则',
     '    if-eqz v8, :cond_1d'),
    ('smali_classes3/com/example/xyp/location/LocationForegroundService.smali',
     '# [AutoBrush] 捕获 LocationManager 实例',
     '    iput-object v1, p0, Lcom/example/xyp/location/LocationForegroundService;->locationManager:Lcom/example/xyp/location/LocationManager;'),

    # ── 系统定位回调改写 ──
    ('smali_classes3/com/example/xyp/location/LocationManager$locationListener$1.smali',
     '# [AutoBrush] 定位欺骗入口',
     '    .line 75'),

    # ── 放行三处定位前置检查 ──
    ('smali_classes3/com/example/xyp/location/LocationManager.smali',
     '# [AutoBrush] 去掉 running 检查',
     '    invoke-direct/range {p0 .. p1}, Lcom/example/xyp/location/LocationManager;->isValidPlatformLocation(Landroid/location/Location;)Z'),
    ('smali_classes3/com/example/xyp/location/LocationManager.smali',
     '# [AutoBrush] 放行定位权限检查',
     '    .line 138'),
    ('smali_classes3/com/example/xyp/location/LocationManager.smali',
     '# [AutoBrush] 放行 GPS 可用性检查',
     '    .line 142'),

    # ── TrackRecorder：拦截真实定位 / 结束时停喂点 ──
    ('smali_classes3/com/example/xyp/location/TrackRecorder.smali',
     '# [AutoBrush] 拦截真实定位',
     '    move-object/from16 v1, p0'),
    ('smali_classes3/com/example/xyp/location/TrackRecorder.smali',
     '# [AutoBrush] 用户在 App 内结束跑步时',
     '    move-object/from16 v1, p0'),

    # ── 捕获反作弊策略 ──
    ('smali_classes3/com/example/xyp/network/campus/run/CampusRunCoreManager.smali',
     '# [AutoBrush] 捕获反作弊策略',
     '    if-eqz v0, :cond_7'),

    # ── 捕获围栏配置 ──
    ('smali_classes3/com/example/xyp/fence/FenceManager.smali',
     '# [AutoBrush] 捕获围栏配置',
     '    .line 71'),

    # ── 主 Activity：挂载悬浮球 + 诊断 Toast（两段相邻，合并）──
    ('smali_classes3/com/campus/run/MainActivity.smali',
     '# [AutoBrush] 挂载应用内一键启停悬浮按钮',
     '    return-void'),

    # ── 离线人脸校验：跳过帧数检查 / 直接返回 passed ──
    ('smali_classes3/com/campus/run/OfflineFaceVerifierKt.smali',
     '# [AutoBrush] 注入模式跳过"至少 2 帧"检查',
     '    :autobrush_face_loop_entry'),
    ('smali_classes3/com/campus/run/OfflineFaceVerifierKt.smali',
     '# [AutoBrush] 注入模式：直接返回 passed=true',
     '    if-lt v3, v1, :cond_6'),

    # ── 四处人脸判定结果：强制 passed=true ──
    ('smali_classes3/com/campus/run/SunshineRunFeatureKt$PreRunFaceGate$5$1$1$2$identityResult$1$1.smali',
     '# [AutoBrush] 注入模式强制 decision=passed(true)',
     '    .line 292'),
    ('smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$10$1$1$identityResult$1$1.smali',
     '# [AutoBrush] 注入模式强制 decision=passed(true)',
     '    .line 979'),
    ('smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2$verifyResult$1$1.smali',
     '# [AutoBrush] 注入模式强制 decision=passed(true)',
     '    .line 1056'),
    ('smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2.smali',
     '# [AutoBrush] 注入模式强制 decision=passed(true)',
     '    goto :goto_6'),
]


def lookup(rel_path, comment_line):
    """返回该补丁点的结束标志；找不到返回 None。"""
    for path, feat, end in MANUAL_BOUNDS:
        if path != rel_path:
            continue
        if feat in comment_line:
            return end
    return None
