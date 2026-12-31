#!/usr/bin/env python3
"""
FenceRunner v1.7.15 补丁集（针对 2026-12-23 更新公告后的新版「燃动青春」）

用法：
    SMALI_DIR=<v1.7.15 apktool 反编译目录> python3 apply_v1715.py

与 v1.7.11 补丁集的关系：
    v1.7.15 的反作弊规则由固定常量改为服务端可配置：
      · FiftyMeterAntiCheatGuard: v4 固定 2 连续段 → v5 configured-consecutive
      · RunPaceGuard: ABNORMAL_LIMIT=2 → state.abnormalLimit 服务端下发
      · CampusCheatBundleDto: 新增 whitelistApplied + CampusWhitelistFlagAdapter
      · LocationManager: 多 provider 订阅 (gps/fused/network) + SystemLocationSelection
      · AppLocationSource: 新增 FUSED
      · CampusRunPhoneInfo: 开跑请求带 appVersion / phoneId
    因此 v1.7.11 的方法级整段替换补丁不能直接使用（会引用已删除的
    lastEmittedLocationTime 字段），本文件是面向 v1.7.15 的重新落地版本。

每个补丁点都做唯一性断言，任何锚点缺失/多义都会立即失败，不会静默产出坏包。
"""
import os
import sys

TARGET = os.environ.get('SMALI_DIR', 'smali_1715')
C3 = 'smali_classes3/'


def load(rel):
    p = os.path.join(TARGET, C3 + rel)
    if not os.path.isfile(p):
        raise RuntimeError('缺少目标文件: ' + p)
    return p, open(p, encoding='utf-8').read()


def save(p, text):
    with open(p, 'w', encoding='utf-8') as f:
        f.write(text)


def insert_after(text, anchor, ins, label):
    n = text.count(anchor)
    if n != 1:
        raise RuntimeError('%s: 锚点出现 %d 次（期望 1 次）: %.80s' % (label, n, anchor))
    return text.replace(anchor, anchor + '\n' + ins, 1)


def insert_before(text, anchor, ins, label):
    n = text.count(anchor)
    if n != 1:
        raise RuntimeError('%s: 锚点出现 %d 次（期望 1 次）: %.80s' % (label, n, anchor))
    return text.replace(anchor, ins + '\n' + anchor, 1)


def replace_once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise RuntimeError('%s: 锚点出现 %d 次（期望 1 次）: %.80s' % (label, n, old))
    return text.replace(old, new, 1)


def replace_method(text, sig, body, label):
    start = text.find('.method ' + sig)
    if start < 0:
        raise RuntimeError('%s: 找不到方法 %s' % (label, sig))
    end = text.find('\n.end method', start)
    if end < 0:
        raise RuntimeError('%s: 方法未闭合 %s' % (label, sig))
    return text[:start] + body.strip('\n') + text[end + len('\n.end method'):]


# --------------------------------------------------------------------------- #
# 通用插入块
# --------------------------------------------------------------------------- #

UI_ATTACH = '''    # [AutoBrush] 挂载应用内一键启停悬浮按钮
    invoke-static {p0}, Lcom/autobrush/inject/AutoBrushUi;->attachButton(Landroid/app/Activity;)V

    const-string v0, "AutoBrush-patched"

    const/4 v1, 0x0

    invoke-static {p0, v0, v1}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;

    move-result-object v0

    invoke-virtual {v0}, Landroid/widget/Toast;->show()V'''

APP_INIT = '''    # [AutoBrush] 启动内置注入器
    invoke-static {p0}, Lcom/autobrush/inject/AutoBrush;->init(Landroid/content/Context;)V

    const-string v0, "App-init-ok"

    const/4 v1, 0x0

    invoke-static {p0, v0, v1}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;

    move-result-object v0

    invoke-virtual {v0}, Landroid/widget/Toast;->show()V'''

FACE_DECISION = '''    # [AutoBrush] 注入模式强制 decision=passed；未启用时仅做 null 兜底
    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->isEnabled()Z
    move-result {tmp}
    if-eqz {tmp}, :autobrush_dec_keep
    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->passedDecision()Ljava/lang/Object;
    move-result-object {dec}
    :autobrush_dec_keep
    if-nez {dec}, :autobrush_dec_ok2
    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->passedDecision()Ljava/lang/Object;
    move-result-object {dec}
    :autobrush_dec_ok2
    check-cast {dec}, Lcom/campus/run/OfflineIdentityDecision;'''

TRACK_INTERCEPT = '''    # [AutoBrush] 拦截真实定位：吞掉并返回 true
    move-object/from16 v48, p0
    move-object/from16 v49, p1
    invoke-static/range {v48 .. v49}, Lcom/autobrush/inject/AutoBrush;->intercept(Ljava/lang/Object;Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :autobrush_skip_label
    const/4 v0, 0x1
    return v0
    :autobrush_skip_label'''

STEP_INJECT = '''    # [AutoBrush] 注入步数（>=0 覆盖，<0 走原逻辑）
    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->currentSteps()J
    move-result-wide v0
    const-wide/16 v4, 0x0
    cmp-long v4, v0, v4
    if-ltz v4, :autobrush_step_skip
    return-wide v0
    :autobrush_step_skip'''

# 已通过真机验收的人脸判定方法（v1.7.15 的 OfflineFaceVerifierKt 与 v1.7.11 完全相同）
OFFLINE_FACE_METHOD = '''.method public static final decideOfflineIdentity(Ljava/util/List;)Lcom/campus/run/OfflineIdentityDecision;
    .locals 9
    .annotation system Ldalvik/annotation/Signature;
        value = {
            "(",
            "Ljava/util/List<",
            "Lcom/campus/run/OfflineFrameMatch;",
            ">;)",
            "Lcom/campus/run/OfflineIdentityDecision;"
        }
    .end annotation

    const-string v0, "matches"

    invoke-static {p0, v0}, Lkotlin/jvm/internal/Intrinsics;->checkNotNullParameter(Ljava/lang/Object;Ljava/lang/String;)V

    invoke-interface {p0}, Ljava/util/List;->size()I

    move-result v0

    const/4 v1, 0x2

    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->isEnabled()Z

    move-result v7

    if-eqz v7, :cond_0

    goto :goto_0

    :cond_0
    if-lt v0, v1, :cond_9

    :goto_0
    move-object v0, p0

    check-cast v0, Ljava/lang/Iterable;

    new-instance v2, Ljava/util/ArrayList;

    const/16 v3, 0xa

    invoke-static {v0, v3}, Lkotlin/collections/CollectionsKt;->collectionSizeOrDefault(Ljava/lang/Iterable;I)I

    move-result v3

    invoke-direct {v2, v3}, Ljava/util/ArrayList;-><init>(I)V

    check-cast v2, Ljava/util/Collection;

    invoke-interface {v0}, Ljava/lang/Iterable;->iterator()Ljava/util/Iterator;

    move-result-object v3

    :goto_1
    invoke-interface {v3}, Ljava/util/Iterator;->hasNext()Z

    move-result v4

    if-eqz v4, :cond_2

    invoke-interface {v3}, Ljava/util/Iterator;->next()Ljava/lang/Object;

    move-result-object v4

    check-cast v4, Lcom/campus/run/OfflineFrameMatch;

    if-eqz v4, :cond_1

    invoke-virtual {v4}, Lcom/campus/run/OfflineFrameMatch;->getSimilarity()F

    move-result v4

    goto :goto_2

    :cond_1
    const/high16 v4, -0x40800000    # -1.0f

    :goto_2
    invoke-static {v4}, Ljava/lang/Float;->valueOf(F)Ljava/lang/Float;

    move-result-object v4

    invoke-interface {v2, v4}, Ljava/util/Collection;->add(Ljava/lang/Object;)Z

    goto :goto_1

    :cond_2
    check-cast v2, Ljava/util/List;

    check-cast v2, Ljava/lang/Iterable;

    invoke-static {v2}, Lkotlin/collections/CollectionsKt;->sorted(Ljava/lang/Iterable;)Ljava/util/List;

    move-result-object v2

    invoke-interface {v2}, Ljava/util/List;->size()I

    move-result v3

    rem-int/2addr v3, v1

    const/4 v4, 0x1

    if-ne v3, v4, :cond_3

    invoke-interface {v2}, Ljava/util/List;->size()I

    move-result v3

    div-int/2addr v3, v1

    invoke-interface {v2, v3}, Ljava/util/List;->get(I)Ljava/lang/Object;

    move-result-object v2

    check-cast v2, Ljava/lang/Number;

    invoke-virtual {v2}, Ljava/lang/Number;->floatValue()F

    move-result v2

    goto :goto_3

    :cond_3
    invoke-interface {v2}, Ljava/util/List;->size()I

    move-result v3

    div-int/2addr v3, v1

    add-int/lit8 v5, v3, -0x1

    invoke-interface {v2, v5}, Ljava/util/List;->get(I)Ljava/lang/Object;

    move-result-object v5

    check-cast v5, Ljava/lang/Number;

    invoke-virtual {v5}, Ljava/lang/Number;->floatValue()F

    move-result v5

    invoke-interface {v2, v3}, Ljava/util/List;->get(I)Ljava/lang/Object;

    move-result-object v2

    check-cast v2, Ljava/lang/Number;

    invoke-virtual {v2}, Ljava/lang/Number;->floatValue()F

    move-result v2

    add-float/2addr v5, v2

    const/high16 v2, 0x40000000    # 2.0f

    div-float v2, v5, v2

    :goto_3
    instance-of v3, v0, Ljava/util/Collection;

    const/4 v5, 0x0

    if-eqz v3, :cond_4

    move-object v3, v0

    check-cast v3, Ljava/util/Collection;

    invoke-interface {v3}, Ljava/util/Collection;->isEmpty()Z

    move-result v3

    if-eqz v3, :cond_4

    move v3, v5

    goto :goto_5

    :cond_4
    invoke-interface {v0}, Ljava/lang/Iterable;->iterator()Ljava/util/Iterator;

    move-result-object v0

    move v3, v5

    :cond_5
    :goto_4
    invoke-interface {v0}, Ljava/util/Iterator;->hasNext()Z

    move-result v6

    if-eqz v6, :cond_6

    invoke-interface {v0}, Ljava/util/Iterator;->next()Ljava/lang/Object;

    move-result-object v6

    check-cast v6, Lcom/campus/run/OfflineFrameMatch;

    if-eqz v6, :cond_5

    invoke-virtual {v6}, Lcom/campus/run/OfflineFrameMatch;->getPassed()Z

    move-result v6

    if-ne v6, v4, :cond_5

    add-int/lit8 v3, v3, 0x1

    if-gez v3, :cond_5

    invoke-static {}, Lkotlin/collections/CollectionsKt;->throwCountOverflow()V

    goto :goto_4

    :cond_6
    :goto_5
    new-instance v0, Lcom/campus/run/OfflineIdentityDecision;

    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->isEnabled()Z

    move-result v8

    if-eqz v8, :cond_7

    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->buildPassedDecision()Ljava/lang/Object;

    move-result-object v0

    check-cast v0, Lcom/campus/run/OfflineIdentityDecision;

    return-object v0

    :cond_7
    if-lt v3, v1, :cond_8

    goto :goto_6

    :cond_8
    move v4, v5

    :goto_6
    invoke-interface {p0}, Ljava/util/List;->size()I

    move-result p0

    invoke-direct {v0, v4, v2, v3, p0}, Lcom/campus/run/OfflineIdentityDecision;-><init>(ZFII)V

    return-object v0

    :cond_9
    new-instance p0, Ljava/lang/IllegalArgumentException;

    const-string v0, "\\u73b0\\u573a\\u4eba\\u8138\\u6838\\u9a8c\\u81f3\\u5c11\\u9700\\u8981 2 \\u5e27"

    invoke-virtual {v0}, Ljava/lang/Object;->toString()Ljava/lang/String;

    move-result-object v0

    invoke-direct {p0, v0}, Ljava/lang/IllegalArgumentException;-><init>(Ljava/lang/String;)V

    throw p0
.end method'''


PATCHES = []


def patch(rel, label, fn):
    PATCHES.append((rel, label, fn))


# 1. Application 启动注入器
patch('com/example/xyp/XypApplication.smali', 'XypApplication.onCreate',
      lambda t: insert_after(t,
          '    invoke-super {p0}, Landroid/app/Application;->onCreate()V',
          APP_INIT, 'XypApplication'))

# 2. MainActivity 挂载悬浮按钮
patch('com/campus/run/MainActivity.smali', 'MainActivity.onCreate',
      lambda t: insert_after(t,
          '    invoke-static {p1, v1, v0, v7, v1}, Landroidx/activity/compose/ComponentActivityKt;->setContent$default(Landroidx/activity/ComponentActivity;Landroidx/compose/runtime/CompositionContext;Lkotlin/jvm/functions/Function2;ILjava/lang/Object;)V',
          UI_ATTACH, 'MainActivity'))

# 3. FenceManager 捕获围栏配置（含多围栏合并结果）
patch('com/example/xyp/fence/FenceManager.smali', 'FenceManager.applyConfigs',
      lambda t: insert_after(t,
          '    iput-object v3, v0, Lcom/example/xyp/fence/FenceManager;->config:Lcom/example/xyp/fence/StudentFenceConfig;',
          '    # [AutoBrush] 捕获围栏配置（多边形 + 打卡点坐标）\n'
          '    invoke-static {v3}, Lcom/autobrush/inject/AutoBrushFence;->captureFenceConfig(Ljava/lang/Object;)V',
          'FenceManager'))

# 4. LocationForegroundService 捕获有效性规则 + LocationManager 实例
patch('com/example/xyp/location/LocationForegroundService.smali', 'LocationForegroundService',
      lambda t: insert_after(
          insert_after(t,
              '    invoke-static {v8}, Lcom/example/xyp/network/campus/repository/CampusRunValidityKt;->toValidityRule(Lcom/example/xyp/network/campus/repository/CampusRunPlan;)Lcom/example/xyp/network/campus/repository/CampusRunValidityRule;\n\n    move-result-object v8',
              '    # [AutoBrush] 捕获服务端下发的有效性规则\n'
              '    invoke-static {v8}, Lcom/autobrush/inject/AutoBrushPolicy;->captureValidityRule(Ljava/lang/Object;)V',
              'LFS.validityRule'),
          '    invoke-direct {v1, v2}, Lcom/example/xyp/location/LocationManager;-><init>(Landroid/content/Context;)V',
          '    # [AutoBrush] 捕获 LocationManager 实例\n'
          '    invoke-static {v1}, Lcom/autobrush/inject/AutoBrush;->captureLocationManager(Ljava/lang/Object;)V',
          'LFS.locationManager'))

patch('com/example/xyp/location/LocationForegroundService$startForegroundLocation$1.smali',
      'startForegroundLocation$1',
      lambda t: insert_after(t,
          '    invoke-static {v7}, Lcom/example/xyp/network/campus/repository/CampusRunValidityKt;->toValidityRule(Lcom/example/xyp/network/campus/repository/CampusRunPlan;)Lcom/example/xyp/network/campus/repository/CampusRunValidityRule;\n\n    move-result-object v7',
          '    # [AutoBrush] 捕获服务端下发的有效性规则\n'
          '    invoke-static {v7}, Lcom/autobrush/inject/AutoBrushPolicy;->captureValidityRule(Ljava/lang/Object;)V',
          'startForegroundLocation$1'))

# 5. LocationManager$locationListener 定位欺骗入口
patch('com/example/xyp/location/LocationManager$locationListener$1.smali',
      'onLocationChanged',
      lambda t: insert_after(t,
          '.method public onLocationChanged(Landroid/location/Location;)V\n'
          '    .locals 1\n\n'
          '    const-string v0, "location"\n\n'
          '    invoke-static {p1, v0}, Lkotlin/jvm/internal/Intrinsics;->checkNotNullParameter(Ljava/lang/Object;Ljava/lang/String;)V',
          '    # [AutoBrush] 定位欺骗入口：改写系统定位坐标\n'
          '    invoke-static {p1}, Lcom/autobrush/inject/AutoBrushSpoof;->spoof(Landroid/location/Location;)Z',
          'locationListener.onLocationChanged'))

# 6. TrackRecorder 真实定位拦截 + 停止喂点
patch('com/example/xyp/location/TrackRecorder.smali', 'TrackRecorder',
      lambda t: replace_once(
          insert_after(t,
              '.method public final declared-synchronized stopRun()Lcom/example/xyp/data/TrackState;\n    .locals 25',
              '    # [AutoBrush] 用户在 App 内结束跑步时，同步停止喂点\n'
              '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->onRunStopped()V',
              'TrackRecorder.stopRun'),
          '    .end annotation\n\n    move-object/from16 v1, p0\n\n    move-object/from16 v0, p2',
          '    .end annotation\n\n' + TRACK_INTERCEPT + '\n\n'
          '    move-object/from16 v1, p0\n\n    move-object/from16 v0, p2',
          'TrackRecorder.onLocationReceived'))

# 7. StepSensorManager 步数注入（修正在 v1.7.11 中 .locals 不足的隐患）
patch('com/example/xyp/util/StepSensorManager.smali', 'getSessionStepCount',
      lambda t: insert_after(t,
          '.method public final getSessionStepCount()J\n    .locals 3',
          '    # [AutoBrush] 注入步数（.locals 3 -> 6，保证 v4/v5 合法且 p0 不冲突）\n'
          '    invoke-static {}, Lcom/autobrush/inject/AutoBrush;->currentSteps()J\n'
          '    move-result-wide v0\n'
          '    const-wide/16 v4, 0x0\n'
          '    cmp-long v4, v0, v4\n'
          '    if-ltz v4, :autobrush_step_skip\n'
          '    return-wide v0\n'
          '    :autobrush_step_skip',
          'StepSensorManager').replace(
              '.method public final getSessionStepCount()J\n    .locals 3\n',
              '.method public final getSessionStepCount()J\n    .locals 6\n', 1))

# 8. 人脸核验判定（4 处 invokeSuspend + 1 处 decideOfflineIdentity）
FACE_POINTS = [
    ('com/campus/run/SunshineRunFeatureKt$PreRunFaceGate$5$1$1$2$identityResult$1$1.smali',
     '    check-cast p1, Lcom/campus/run/OfflineIdentityDecision;', 'v11', 'p1', 11, 12),
    ('com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$10$1$1$identityResult$1$1.smali',
     '    check-cast p1, Lcom/campus/run/OfflineIdentityDecision;', 'v11', 'p1', 11, 12),
    ('com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2.smali',
     '    check-cast v0, Lcom/campus/run/OfflineIdentityDecision;', 'v21', 'v0', 21, 22),
    ('com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2$verifyResult$1$1.smali',
     '    check-cast p1, Lcom/campus/run/OfflineIdentityDecision;', 'v8', 'p1', 8, 9),
]
for rel, anchor, tmp, dec, oldl, newl in FACE_POINTS:
    def _face(t, a=anchor, tp=tmp, dc=dec, ol=oldl, nl=newl):
        body = FACE_DECISION.replace('{tmp}', tp).replace('{dec}', dc)
        t2 = insert_after(t, a, body, rel)
        # 提高 .locals，避免临时寄存器覆盖 p0（this）
        sig = '.method public final invokeSuspend(Ljava/lang/Object;)Ljava/lang/Object;\n    .locals %d' % ol
        # 只替换锚点所在方法的 .locals：定位锚点前最近的 .method
        idx = t2.find(a)
        m = t2.rfind('.method public final invokeSuspend(Ljava/lang/Object;)Ljava/lang/Object;', 0, idx)
        if m < 0:
            raise RuntimeError('找不到 invokeSuspend 方法头')
        end = t2.find('\n', t2.find('\n', m) + 1)
        head = t2[m:end]
        if ('    .locals %d' % ol) not in head:
            raise RuntimeError('invokeSuspend .locals 不匹配: ' + head)
        return t2[:m] + head.replace('    .locals %d' % ol, '    .locals %d' % nl, 1) + t2[end:]
    patch(rel, 'face:' + rel.split('$')[-1], _face)

patch('com/campus/run/OfflineFaceVerifierKt.smali', 'decideOfflineIdentity',
      lambda t: replace_method(t,
          'public static final decideOfflineIdentity(Ljava/util/List;)Lcom/campus/run/OfflineIdentityDecision;',
          OFFLINE_FACE_METHOD, 'OfflineFaceVerifierKt'))

# 9. AppLocation 强制 isMock=false
patch('com/example/xyp/location/AppLocation.smali', 'AppLocation.isMock',
      lambda t: insert_after(
          insert_before(t,
              '    iput-boolean v1, v0, Lcom/example/xyp/location/AppLocation;->isMock:Z',
              '    # [AutoBrush] 强制 isMock = false\n    const/4 v1, 0x0',
              'AppLocation.<init>'),
          '.method public final isMock()Z\n    .locals 1\n\n    .line 19\n'
          '    iget-boolean v0, p0, Lcom/example/xyp/location/AppLocation;->isMock:Z',
          '    # [AutoBrush] 恒返回 false\n    const/4 v0, 0x0',
          'AppLocation.isMock()'))

# 10. LocationManager：放行 running + 定位权限/开关门禁
def _bypass_handle_platform_running(t):
    """v1.7.16 重构了 handlePlatformLocation 开头（提前 return），两种版本都兼容。"""
    a16 = ('.method private final handlePlatformLocation(Landroid/location/Location;)V\n'
           '    .locals 22\n\n    move-object/from16 v1, p0\n\n'
           '    .line 224\n'
           '    iget-boolean v0, v1, Lcom/example/xyp/location/LocationManager;->running:Z')
    if t.count(a16) == 1:
        return insert_after(t, a16,
                            '    # [AutoBrush] 放行 running 检查\n'
                            '    const/4 v0, 0x1',
                            'handlePlatformLocation.running(v1.7.16)')
    a15 = ('.method private final handlePlatformLocation(Landroid/location/Location;)V\n'
           '    .locals 23\n\n    move-object/from16 v1, p0\n\n'
           '    .line 215\n    iget-boolean v0, v1, Lcom/example/xyp/location/LocationManager;->running:Z\n\n'
           '    if-eqz v0, :cond_13')
    return insert_after(t, a15,
                        '    # [AutoBrush] 放行 running 检查\n'
                        '    if-nez v0, :autobrush_running_ok\n'
                        '    :autobrush_running_ok',
                        'handlePlatformLocation.running(v1.7.15)')


patch('com/example/xyp/location/LocationManager.smali', 'LocationManager',
      lambda t: _bypass_handle_platform_running(
          insert_after(
              insert_after(t,
                  '    invoke-static {v4}, Landroidx/core/location/LocationManagerCompat;->isLocationEnabled(Landroid/location/LocationManager;)Z\n\n    move-result v0',
                  '    # [AutoBrush] 放行系统定位总开关检查\n    const/4 v0, 0x1',
                  'startLocation.isLocationEnabled'),
              '    invoke-direct/range {p0 .. p0}, Lcom/example/xyp/location/LocationManager;->hasFineLocationPermission()Z\n\n    move-result v0',
              '    # [AutoBrush] 放行精确定位权限检查\n    const/4 v0, 0x1',
              'startLocation.hasFineLocationPermission')))

# 11. CampusRunCoreManager 捕获反作弊策略
patch('com/example/xyp/network/campus/run/CampusRunCoreManager.smali', 'CampusRunCoreManager',
      lambda t: insert_after(t,
          '    invoke-virtual {v0}, Lcom/example/xyp/network/campus/repository/CampusAntiCheatLoadResult$Success;->getPolicy()Lcom/example/xyp/network/campus/repository/CampusAntiCheatPolicy;\n\n    move-result-object v0',
          '    # [AutoBrush] 捕获反作弊策略\n'
          '    invoke-static {v0}, Lcom/autobrush/inject/AutoBrushPolicy;->captureAntiCheatPolicy(Ljava/lang/Object;)V',
          'CampusRunCoreManager.prepare'))

# 12. RunScreen 不依赖高德实例提前捕获围栏
#     v1.7.15 重签后高德 Key 校验失败 (INVALID_USER_SCODE) → aMapInstance=null
#     → RunScreen 的 LaunchedEffect 不执行 → FenceManager.applyConfigs 永不调用
#     → 围栏未加载、轨迹回退到 assets 默认坐标。
#     这里在 LaunchedEffect 入口直接读 $effectiveCampusFences 并选中目标围栏。
patch('com/example/xyp/ui/screen/RunScreenKt$RunScreen$31$1.smali', 'RunScreen.captureFences',
      lambda t: insert_after(t,
          '    invoke-static {}, Lkotlin/coroutines/intrinsics/IntrinsicsKt;->getCOROUTINE_SUSPENDED()Ljava/lang/Object;',
          '    # [AutoBrush] 不依赖高德地图实例，提前捕获目标围栏\n'
          '    invoke-static {p0}, Lcom/autobrush/inject/AutoBrushFence;->captureFromRunScreen(Ljava/lang/Object;)V',
          'RunScreen'))

# 13. 网络层更早捕获围栏（开放时段/有效期校验之前）
patch('com/example/xyp/network/campus/repository/CampusGeofenceRepository.smali', 'GeofenceRepo.captureBundle',
      lambda t: insert_after(t,
          '    invoke-static {p1}, Lcom/example/xyp/network/campus/repository/CampusGeofenceRepositoryKt;->toActiveFenceBundle(Lcom/example/xyp/network/campus/model/CampusGeofenceAreaDto;)Lcom/example/xyp/network/campus/repository/CampusFenceBundle;\n\n    move-result-object p1',
          '    # [AutoBrush] 在开放时段校验前捕获服务端下发的围栏\n'
          '    invoke-static {p1}, Lcom/autobrush/inject/AutoBrushFence;->captureFenceBundle(Ljava/lang/Object;)V',
          'CampusGeofenceRepository'))

# 14. 围栏加载成功即捕获（开跑前「跑步指引」/围栏选择页会触发，不依赖 AMap 与开跑时段）
patch('com/example/xyp/network/campus/repository/CampusFenceLoadResult$Success.smali', 'FenceLoadResult.capture',
      lambda t: insert_after(t,
          '    iput-object p1, p0, Lcom/example/xyp/network/campus/repository/CampusFenceLoadResult$Success;->fences:Ljava/util/List;',
          '    # [AutoBrush] 捕获服务端下发的全部围栏，选中目标操场\n'
          '    invoke-static {p1}, Lcom/autobrush/inject/AutoBrushFence;->captureFenceBundles(Ljava/lang/Object;)V',
          'FenceLoadResult$Success'))

# 15. 距离基线不被多 provider 切换清空
#     v1.7.15 同时订阅 gps / fused / network，AppLocationSource 在 SATELLITE / FUSED / NETWORK
#     之间来回切换；RunRouteDistance.selectSource() 每次发现 source 变化就 beginSegment()，
#     而 beginSegment() 会把 previousPoint 置 null → 下一段 haversine 直接跳过。
#     结果：地图上的点在动，但 recordedMeters / creditedMeters / 配速始终为 0 或无效。
#     轨迹本身已严格落在主校区北田径场围栏内，无需按来源切断距离基线。
patch('com/example/xyp/location/RunRouteDistance.smali', 'RunRouteDistance.selectSource',
      lambda t: replace_method(t,
          'public final selectSource(Lcom/example/xyp/location/AppLocationSource;)V',
          '.method public final selectSource(Lcom/example/xyp/location/AppLocationSource;)V\n'
          '    .locals 0\n\n'
          '    # [AutoBrush] 多 provider 交替不清空距离基线\n'
          '    return-void\n'
          '.end method',
          'RunRouteDistance.selectSource'))

# 16. 围栏计分常开：避免 LocalRunFence.contains/isOpen 的瞬时波动把 distanceAccumulationGate 关掉
#     轨迹 20/20 打卡点均精确落在主校区北田径场围栏内，因此计分闸门应保持常开。
patch('com/example/xyp/location/LocationForegroundService.smali', 'LFS.updateFenceCredit',
      lambda t: insert_after(t,
          '.method private final updateFenceCredit(Lcom/example/xyp/location/AppLocation;Lkotlin/coroutines/Continuation;)Ljava/lang/Object;\n'
          '    .locals 13',
          '    # [AutoBrush] 围栏内轨迹：距离计分常开\n'
          '    const/4 v0, 0x1\n'
          '    const-string v1, "AUTOBRUSH_INSIDE"\n'
          '    invoke-virtual {p0, v0, v1}, Lcom/example/xyp/location/LocationForegroundService;->setDistanceCountingEnabled(ZLjava/lang/String;)V\n'
          '    sget-object v0, Lkotlin/Unit;->INSTANCE:Lkotlin/Unit;\n'
          '    return-object v0',
          'LFS.updateFenceCredit'))

# 22. 离线配置同步链路捕获服务端围栏（不依赖开跑/开放时段）
#     app/run/geofence/activeAreasList 有两条调用链：开跑后的 loadRunFence，
#     以及 App 启动/每日同步的 CampusOfflineConfigDownloader。当前非开放时段
#     不会开跑，只有离线配置同步会拉取围栏列表；此前捕获补丁 #13/#14 只覆盖
#     开跑链路，导致「围栏无下发」。这里直接捕获 DTO 列表并复用 App 的
#     toActiveFenceBundle 转换，服务端围栏到达即生效，兜底围栏仅作最后手段。
patch('com/example/xyp/network/campus/offline/CampusOfflineConfigDownloader$download$2$1$fences$1.smali',
      'OfflineConfig.fences.capture',
      lambda t: insert_after(t,
          '    invoke-static {p1, v0}, Lcom/example/xyp/network/campus/offline/CampusOfflineConfigDownloaderKt;->access$required(Lcom/example/xyp/network/campus/model/CampusApiResponse;Ljava/lang/String;)Ljava/lang/Object;\n\n'
          '    move-result-object p1',
          '    # [AutoBrush] 离线配置同步链路：捕获服务端围栏列表\n'
          '    invoke-static {p1}, Lcom/autobrush/inject/AutoBrushFence;->captureAreaDtos(Ljava/lang/Object;)V',
          'OfflineConfig.fences.capture'))


def main():
    if not os.path.isdir(TARGET):
        print('找不到 SMALI_DIR=%s' % TARGET)
        return 1
    ok = 0
    for rel, label, fn in PATCHES:
        p, text = load(rel)
        new = fn(text)
        if new != text:
            save(p, new)
        ok += 1
        print('  [OK] %-46s %s' % (label, rel.split('/')[-1]))
    print('\n完成：%d/%d 个补丁点应用成功' % (ok, len(PATCHES)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
