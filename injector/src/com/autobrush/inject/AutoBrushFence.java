package com.autobrush.inject;

import android.util.Log;

import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;

/**
 * 围栏感知：从 App 运行时拿到的 StudentFenceConfig 中读取
 * 围栏多边形与虚拟打卡点坐标，在围栏内生成经过所选打卡点的跑步轨迹。
 *
 * 依赖 FenceManager.applyConfigs 把合并后的 config 交给本类。
 */
public final class AutoBrushFence {

    private static final String TAG = "AutoBrushFence";
    private static final double EARTH_R = 6371000.0;

    // 捕获到的围栏信息
    private static volatile Object fenceConfig = null;          // StudentFenceConfig
    private static final List<double[]> checkpointList = new ArrayList<double[]>(); // {lat, lon, radius}
    private static final List<double[]> polygonList = new ArrayList<double[]>();    // {lat, lon}
    private static double centerLat = 0, centerLon = 0;
    /** 打卡点模式：NONE / FREE（无序）/ ORDERED（有序）。 */
    private static String checkpointMode = "FREE";
    private static int requiredCount = 4;

    /**
     * 已验证的「主校区北田径场」兜底围栏（GCJ-02，2026-12-24 从服务端捕获）。
     * 仅当服务端围栏列表尚未下发时启用，避免刷圈回退到 assets 的默认上海坐标；
     * 服务端围栏一旦到达即优先使用服务端数据。
     */
    private static final double[][] FALLBACK_CHECKPOINTS = {
        {23.204600, 113.378754}, {23.204721, 113.378799}, {23.204432, 113.378745},
        {23.204247, 113.378753}, {23.204058, 113.378740}, {23.203846, 113.378742},
        {23.203647, 113.378782}, {23.203477, 113.378903}, {23.203399, 113.379070},
        {23.203387, 113.379285}, {23.203513, 113.379471}, {23.203657, 113.379559},
        {23.203781, 113.379586}, {23.203972, 113.379588}, {23.204171, 113.379590},
        {23.204370, 113.379588}, {23.204668, 113.379540}, {23.204795, 113.379333},
        {23.204844, 113.379128}, {23.204814, 113.378965},
    };

    private AutoBrushFence() {}

    /** 服务端围栏未下发时启用已验证的目标围栏兜底（服务端优先，绝不覆盖）。 */
    public static synchronized void ensureFallbackFence() {
        if (hasFence()) return;
        checkpointList.clear();
        for (double[] cp : FALLBACK_CHECKPOINTS) {
            checkpointList.add(new double[]{cp[0], cp[1], 30.0});
        }
        centerLat = 23.203363;
        centerLon = 113.378270;
        checkpointMode = "FREE";
        requiredCount = 4;
        Log.i(TAG, "using bundled fallback fence: 主校区北田径场 ("
                + checkpointList.size() + " checkpoints)");
        try { AutoBrush.onFenceCaptured(); } catch (Throwable ignore) {}
    }

    /**
     * 直接写入围栏数据（供自检与测试使用）。
     * 参数：polygon 为 List<double[]{lat,lon}>，checkpoints 为 List<double[]{lat,lon,radius}>
     */
    public static void setFenceData(List<double[]> polygon, List<double[]> checkpoints,
                                    double cLat, double cLon, int required) {
        polygonList.clear();
        checkpointList.clear();
        if (polygon != null) polygonList.addAll(polygon);
        if (checkpoints != null) checkpointList.addAll(checkpoints);
        centerLat = cLat;
        centerLon = cLon;
        requiredCount = required;
        Log.i(TAG, "fence set: checkpoints=" + checkpointList.size()
                + " polygon=" + polygonList.size());
    }

    /** 由 FenceManager.applyConfigs 调用：保存合并后的围栏配置。 */
    public static void captureFenceConfig(Object config) {
        try {
            if (config == null) return;
            fenceConfig = config;

            checkpointList.clear();
            polygonList.clear();

            // checkpoints: List<CheckpointConfig>
            Object cps = callGetter(config, "getCheckpoints");
            if (cps instanceof List) {
                for (Object cp : (List<?>) cps) {
                    Object coord = callGetter(cp, "getCoordinate");
                    if (coord == null) continue;
                    Double la = (Double) callGetter(coord, "getLatitude");
                    Double lo = (Double) callGetter(coord, "getLongitude");
                    if (la == null || lo == null) continue;
                    double radius = 15.0;
                    Object r = callGetter(cp, "getTriggerRadiusMeters");
                    if (r instanceof Number) radius = ((Number) r).doubleValue();
                    checkpointList.add(new double[]{la, lo, radius});
                }
            }

            // checkpointMode: NONE / FREE / ORDERED
            try {
                Object cm = callGetter(config, "getCheckpointMode");
                if (cm != null) {
                    checkpointMode = String.valueOf(cm);
                    Log.i(TAG, "checkpointMode=" + checkpointMode);
                }
            } catch (Throwable t) {
                Log.e(TAG, "read checkpointMode: " + t);
            }

            // polygon: List<FenceCoordinate>
            Object poly = callGetter(config, "getPolygon");
            if (poly instanceof List) {
                for (Object c : (List<?>) poly) {
                    Double la = (Double) callGetter(c, "getLatitude");
                    Double lo = (Double) callGetter(c, "getLongitude");
                    if (la == null || lo == null) continue;
                    polygonList.add(new double[]{la, lo});
                }
            }

            // center
            Object cen = callGetter(config, "getCenter");
            if (cen != null) {
                Double la = (Double) callGetter(cen, "getLatitude");
                Double lo = (Double) callGetter(cen, "getLongitude");
                if (la != null && lo != null) { centerLat = la; centerLon = lo; }
            } else if (!polygonList.isEmpty()) {
                centerLat = polygonList.get(0)[0];
                centerLon = polygonList.get(0)[1];
            }

            Object rc = callGetter(config, "getRequiredCheckpointCount");
            if (rc instanceof Number) requiredCount = ((Number) rc).intValue();

            Log.i(TAG, "fence captured: checkpoints=" + checkpointList.size()
                    + " polygon=" + polygonList.size()
                    + " center=" + centerLat + "," + centerLon
                    + " required=" + requiredCount);

            // 若刷圈已开启但轨迹还是「先开开关、后选围栏」时用的 assets 默认轨迹，
            // 这里重建为围栏轨迹——否则会用错误坐标跑完全程。
            try {
                AutoBrush.onFenceCaptured();
            } catch (Throwable ignore) {}
        } catch (Throwable t) {
            Log.e(TAG, "captureFenceConfig: " + t);
        }
    }

    /**
     * v1.7.15 兼容入口：不依赖高德地图实例提前捕获围栏。
     *
     * v1.7.15 起 RunScreen 只有在 aMapInstance != null 时才会调用
     * FenceManager.applyConfigs；重签 APK 的高德 Key 校验失败
     * (INVALID_USER_SCODE) 会导致 aMapInstance 为 null，进而 applyConfigs
     * 永不执行、围栏永不加载、轨迹回退到 assets 默认坐标。
     *
     * 这里在 RunScreenKt$RunScreen$31$1.invokeSuspend 入口处直接读取
     * $effectiveCampusFences，用 App 自己的 CampusFenceMappingKt 把
     * CampusFenceBundle 转成 StudentFenceConfig，再选中目标围栏
     * （广州天河区主校区北部操场 / 主校区北田径场）交给 captureFenceConfig。
     */
    public static void captureFromRunScreen(Object runScreenLambda) {
        try {
            Log.i(TAG, "captureFromRunScreen called");
            if (runScreenLambda == null) return;
            Field f = runScreenLambda.getClass().getDeclaredField("$effectiveCampusFences");
            f.setAccessible(true);
            captureFenceBundles(f.get(runScreenLambda));
            if (!hasFence()) ensureFallbackFence();
        } catch (Throwable t) {
            Log.e(TAG, "captureFromRunScreen: " + t);
        }
    }

    /**
     * 离线配置同步链路捕获：app/run/geofence/activeAreasList 返回
     * List&lt;CampusGeofenceAreaDto&gt;。这条链路在 App 启动/每日同步时执行，
     * 不依赖「运动跑」开放时段，也不依赖开跑，是围栏列表最稳定的来源。
     *
     * 复用 App 自身的 CampusGeofenceRepositoryKt.toActiveFenceBundle 将 DTO
     * 转成 CampusFenceBundle，再交给 captureFenceBundles 按名称/坐标选目标操场。
     */
    public static void captureAreaDtos(Object dtos) {
        try {
            if (!(dtos instanceof List)) return;
            List<?> list = (List<?>) dtos;
            Log.i(TAG, "captureAreaDtos: server activeAreasList count=" + list.size());
            Class<?> repoKt = Class.forName(
                    "com.example.xyp.network.campus.repository.CampusGeofenceRepositoryKt");
            Method toBundle = repoKt.getDeclaredMethod("toActiveFenceBundle",
                    Class.forName("com.example.xyp.network.campus.model.CampusGeofenceAreaDto"));
            toBundle.setAccessible(true);
            List<Object> bundles = new ArrayList<Object>();
            for (Object dto : list) {
                if (dto == null) continue;
                String name = String.valueOf(callGetter(dto, "getFenceName"));
                String status = String.valueOf(callGetter(dto, "getStatus"));
                Object cps = callGetter(dto, "getCheckpoints");
                int n = cps instanceof List ? ((List<?>) cps).size() : 0;
                Log.i(TAG, "  area: " + name + " status=" + status + " checkpoints=" + n);
                try {
                    Object b = toBundle.invoke(null, dto);
                    if (b != null) bundles.add(b);
                } catch (Throwable t) {
                    Log.e(TAG, "  toActiveFenceBundle(" + name + "): " + t);
                }
            }
            if (!bundles.isEmpty()) captureFenceBundles(bundles);
        } catch (Throwable t) {
            Log.e(TAG, "captureAreaDtos: " + t);
        }
    }

    /**
     * 从服务端加载成功的 List&lt;CampusFenceBundle&gt; 中按名称/坐标选中
     * 「广州天河区主校区北部操场 / 主校区北田径场」，交给 captureFenceConfig。
     * 在开跑前的「跑步指引」与围栏选择页就会被调用，不依赖高德地图实例、
     * 也不依赖是否已进入开跑时段。
     */
    public static void captureFenceBundles(Object bundles) {
        try {
            Log.i(TAG, "captureFenceBundles called");
            if (!(bundles instanceof List)) return;
            List<?> list = (List<?>) bundles;
            if (list.isEmpty()) return;

            Class<?> mapping;
            try {
                mapping = Class.forName("com.example.xyp.fence.CampusFenceMappingKt");
            } catch (Throwable t) {
                Log.e(TAG, "CampusFenceMappingKt not found");
                return;
            }
            Method toConfig = mapping.getDeclaredMethod("toStudentFenceConfig",
                    Class.forName("com.example.xyp.network.campus.repository.CampusFenceBundle"));
            toConfig.setAccessible(true);

            Object best = null;
            int bestScore = -1;
            for (Object b : list) {
                if (b == null) continue;
                Object cfg;
                try {
                    cfg = toConfig.invoke(null, b);
                } catch (Throwable t) {
                    Log.e(TAG, "toStudentFenceConfig: " + t);
                    continue;
                }
                if (cfg == null) continue;
                String name = String.valueOf(callGetter(cfg, "getName"));
                int score = 0;
                if (name.contains("北田径场") || name.contains("北部操场")
                        || name.contains("北操场")) score += 100;
                else if (name.contains("主校区")) score += 20;
                // 天河区主校区北部操场约 23.2034,113.3783（GCJ-02）
                Object cen = callGetter(cfg, "getCenter");
                Double la = cen == null ? null : (Double) callGetter(cen, "getLatitude");
                Double lo = cen == null ? null : (Double) callGetter(cen, "getLongitude");
                if (la != null && lo != null) {
                    double d = Math.sqrt(Math.pow((la - 23.2034) * 111320.0, 2)
                            + Math.pow((lo - 113.3783) * 95400.0, 2));
                    if (d < 1500) score += 50;
                }
                Object cps = callGetter(cfg, "getCheckpoints");
                if (cps instanceof List) score += ((List<?>) cps).size();
                Log.i(TAG, "candidate fence: " + name + " score=" + score);
                if (score > bestScore) {
                    bestScore = score;
                    best = cfg;
                }
            }
            if (best != null) {
                Log.i(TAG, "captureFenceBundles: selected score=" + bestScore);
                captureFenceConfig(best);
            }
        } catch (Throwable t) {
            Log.e(TAG, "captureFenceBundles: " + t);
        }
    }

    /**
     * 更早的围栏捕获入口：CampusGeofenceRepository 刚把服务端
     * CampusGeofenceAreaDto 转成 CampusFenceBundle 时就调用，
     * 位于开放时段 / 有效期校验之前。这样即使当前不在开跑时段，
     * 也能在真机上直接验证围栏解析与轨迹生成是否正确。
     */
    public static void captureFenceBundle(Object bundle) {
        try {
            if (bundle == null) return;
            Log.i(TAG, "captureFenceBundle called");
            Class<?> mapping = Class.forName("com.example.xyp.fence.CampusFenceMappingKt");
            Method toConfig = mapping.getDeclaredMethod("toStudentFenceConfig",
                    Class.forName("com.example.xyp.network.campus.repository.CampusFenceBundle"));
            toConfig.setAccessible(true);
            Object cfg = toConfig.invoke(null, bundle);
            if (cfg != null) captureFenceConfig(cfg);
        } catch (Throwable t) {
            Log.e(TAG, "captureFenceBundle: " + t);
        }
    }

    private static Object callGetter(Object o, String name) {
        try {
            Method m = o.getClass().getMethod(name);
            return m.invoke(o);
        } catch (Throwable t) {
            return null;
        }
    }

    public static boolean hasFence() {
        return !checkpointList.isEmpty();
    }

    public static int checkpointCount() { return checkpointList.size(); }

    /**
     * 生成经过所选打卡点的轨迹点。
     * 点的格式与 track.txt 一致：t,lat,lon,speed,bearing,acc,steps
     * 返回 null 表示无法生成（围栏数据缺失）。
     */
    public static double[] buildTrack(double targetPaceSecPerKm, int cadenceSpm, int distanceMeters) {
        try {
            if (!hasFence()) return null;
            List<double[]> sel = selectCheckpoints(requiredCount());
            if (sel.isEmpty()) return null;

            // 【关键】服务端下发的 displayConfigs 里包含**多个校区/场地的围栏**
            // （实测：主校区北田径场、主校区南田径场、清远校区田径场、肇庆校区田径场），
            // App 的 applyConfigs 会用 mergeFenceConfigs 把它们**合并**成一个配置。
            // 我们捕获到的就是合并结果 —— 打卡点因此散布上百公里，
            // 轨迹跟着它们跑，自然落在用户实际选中的那个围栏之外，
            // 服务端的「有效里程」(creditedMeters) 恒为 0。
            //
            // 修复：只用**距中心最近的那一簇**点（即用户所在校区/场地的围栏）来生成轨迹。
            List<double[]> primary = selectPrimaryCluster(sel);
            Log.i(TAG, "cluster select: " + sel.size() + " -> " + primary.size());
            if (!primary.isEmpty()) {
                for (double[] p : primary) {
                    Log.i(TAG, "  cp " + p[0] + "," + p[1] + " r=" + p[2]);
                }
                sel = primary;
            }

            // 路径顺序（v1.7.15 绕圈修复）：
            // 主校区北田径场的 20 个打卡点沿跑道一圈均匀分布，服务端
            // getCheckpoints() 的原始顺序本身就是「绕圈一圈」的顺序。
            // 旧版用 center=(23.203363,113.37827) 做极点按方位角重排，
            // 而 center 并不在跑道中心（偏西南），会把绕圈顺序打乱；
            // 再叠加上「向中心收缩 85%」的内部点，轨迹变成往返中心的星形折线，
            // 即「点对点直线跑」而非「绕圈过点跑」。
            // 修复：严格保持服务端顺序 + 闭合 Catmull-Rom 平滑曲线绕圈，
            // 每个打卡点精确落在轨迹上，不再插入任何向中心折返的点。
            List<double[]> ring = new ArrayList<double[]>(sel);
            Log.i(TAG, "keep server checkpoint order for lap track ("
                    + ring.size() + " pts, mode=" + checkpointMode + ")");

            // 累积总长，插值出 1Hz 的点
            // 生成 → 校验分段配速 → 微调配速重生成（最多 3 轮）。
            // 200m 分段的配速有离散化波动，窄区间时中值也可能被顶出边界，
            // 因此用实测分段配速反推一个更安全的配速再生成。
            double pace = targetPaceSecPerKm;
            double[] best = null;
            for (int round = 0; round < 3; round++) {
                List<double[]> raw = interpolateRing(ring, distanceMeters,
                        1000.0 / Math.max(60.0, pace));
                double[] pts = toPointArray(raw, pace, cadenceSpm);
                // 一旦 200m 分段配速全部合规，直接采用，保持目标配速不被修正逻辑抹掉
                if (paceFits(pts)) return pts;
                if (best == null || segmentPaceSpread(pts) < segmentPaceSpread(best)) {
                    best = pts;
                }
                // 分段配速越界时只做最小幅度的向内侧修正：
                // 旧版把 pace 重置为「波动余量后的区间中值」，会把偏快的目标
                // 直接拉回 450 s/km，抵消提速。这里只挪到刚好容纳波动的位置。
                double lo = AutoBrushPolicy.minPace();
                double hi = AutoBrushPolicy.maxPace();
                double spread = Math.max(paceSpread(pts), 6.0);
                double minOk = lo > 0 ? lo + spread : 180.0 + spread;
                double maxOk = hi > 0 ? hi - spread : 720.0 - spread;
                double next = Math.max(minOk, Math.min(maxOk, pace));
                if (Math.abs(next - pace) < 1.0) break;
                pace = next;
            }
            return best;
        } catch (Throwable t) {
            Log.e(TAG, "buildTrack: " + t);
            return null;
        }
    }

    /** 需要经过的打卡点数量：优先用策略里的 requiredCheckpointCount。 */
    private static int requiredCount() {
        int n = AutoBrushPolicy.requiredCheckpoints();
        if (n <= 0) n = 4;
        return n;
    }

    /**
     * 选择要经过的打卡点。
     *
     * 需求：轨迹要经过**所有**打卡点（服务端只要求"至少 N 个"，
     * 但经过全部一定满足要求，且不会漏掉任何必须打卡的位置）。
     * 因此这里取全部打卡点；requiredCount 仅作为"至少"的下限参考。
     */
    private static List<double[]> selectCheckpoints(int n) {
        List<double[]> all = new ArrayList<>(checkpointList);
        if (all.isEmpty()) return all;
        // 全部经过：按打卡点原始顺序取全集
        Log.i("AutoBrushFence", "selectCheckpoints: using ALL " + all.size()
                + " checkpoints (required=" + n + ")");
        return all;
    }

    /**
     * 从合并后的打卡点里挑出「距中心最近的那一簇」。
     *
     * 用「以每个点为种子，统计 2.2km 内的同伴数」的方式找最大簇：
     * 同一校区/场地的围栏点彼此在几百米~2km 内，会聚成簇；
     * 其他校区的点离得几十上百公里，自然分属别的簇。
     */
    private static List<double[]> selectPrimaryCluster(List<double[]> pts) {
        List<double[]> out = new ArrayList<double[]>();
        try {
            int n = pts.size();
            if (n <= 2) return pts;
            final double R = 2200.0;      // 米
            int best = -1, bestCount = 0;
            double[] seed = null;
            for (int i = 0; i < n; i++) {
                int c = 0;
                for (int j = 0; j < n; j++) {
                    if (distM(pts.get(i), pts.get(j)) <= R) c++;
                }
                if (c > bestCount) { bestCount = c; best = i; seed = pts.get(i); }
            }
            if (best < 0) return pts;
            for (int j = 0; j < n; j++) {
                if (distM(seed, pts.get(j)) <= R) out.add(pts.get(j));
            }
        } catch (Throwable t) {
            Log.e(TAG, "selectPrimaryCluster: " + t);
            return pts;
        }
        return out;
    }

    /** 两点间距离（米）。 */
    private static double distM(double[] a, double[] b) {
        double dlat = (b[0] - a[0]) * 111320.0;
        double dlon = (b[1] - a[1]) * 111320.0 * Math.cos(Math.toRadians(a[0]));
        return Math.sqrt(dlat * dlat + dlon * dlon);
    }

    /** 以中心为极点按方位角排序，形成不交叉的巡回顺序。 */
    private static List<double[]> orderByAngle(List<double[]> sel) {
        List<double[]> out = new ArrayList<>(sel);
        final double clat = centerLat, clon = centerLon;
        Collections.sort(out, new java.util.Comparator<double[]>() {
            @Override public int compare(double[] a, double[] b) {
                double aa = Math.atan2(a[1] - clon, (a[0] - clat) * Math.cos(Math.toRadians(clat)));
                double bb = Math.atan2(b[1] - clon, (b[0] - clat) * Math.cos(Math.toRadians(clat)));
                return Double.compare(aa, bb);
            }
        });
        return out;
    }

    /**
     * 沿环插值出密集点，附加轻微横向抖动（模拟真实跑动，不走直线）。
     */
    /**
     * 沿闭合环生成「绕圈过点」的平滑轨迹。
     *
     * 与旧版「打卡点间直线插值 + 向中心收缩折返」不同：
     *  1. 每段用闭合 Catmull-Rom 样条穿过相邻打卡点，弯道自然贴合跑道；
     *  2. 样条若越出围栏多边形，则回退为该段直线插值，保证全程在围栏内；
     *  3. 对每段样条按弧长等距重采样（目标点距 1.0m），段首点精确取
     *     打卡点原始坐标（误差 0m），因此每个打卡点都精确命中；
     *  4. 点距均匀使「位移/时间」稳定，200m 分段配速精确等于设定配速。
     */
    private static List<double[]> interpolateRing(List<double[]> ring, int targetDistance,
                                                  double speedMps) {
        List<double[]> out = new ArrayList<>();
        int n = ring.size();
        if (n < 3) return out;

        // 先为每段生成 Catmull-Rom 密点折线
        List<List<double[]>> segCurves = new ArrayList<List<double[]>>();
        double perimeter = 0;
        for (int seg = 0; seg < n; seg++) {
            double[] p0 = ring.get((seg - 1 + n) % n);
            double[] p1 = ring.get(seg);
            double[] p2 = ring.get((seg + 1) % n);
            double[] p3 = ring.get((seg + 2) % n);
            double chord = haversine(p1[0], p1[1], p2[0], p2[1]);
            int dense = Math.max(8, (int) Math.ceil(chord / 0.5));
            List<double[]> curve = new ArrayList<double[]>();
            for (int j = 0; j < dense; j++) {
                double t = (double) j / dense;
                double[] c = catmullRom(p0, p1, p2, p3, t);
                if (!isInsideFence(c[0], c[1])) {
                    // 弯道外凸越界时回退到直线插值，保证轨迹留在围栏内
                    c = new double[]{p1[0] + (p2[0] - p1[0]) * t,
                                     p1[1] + (p2[1] - p1[1]) * t};
                }
                curve.add(c);
            }
            segCurves.add(curve);
            perimeter += polylineLength(curve, p2);
        }
        if (perimeter < 1) return out;

        // 目标总长：至少绕环一圈
        double lapLen = Math.max(targetDistance, perimeter);
        int laps = (int) Math.ceil(lapLen / perimeter);
        if (laps < 1) laps = 1;
        if (laps > 50) laps = 50;

        final double step = 1.0;
        for (int lap = 0; lap < laps; lap++) {
            for (int seg = 0; seg < n; seg++) {
                List<double[]> curve = segCurves.get(seg);
                double[] nextCp = ring.get((seg + 1) % n);
                double arc = polylineLength(curve, nextCp);
                int k = Math.max(1, (int) Math.round(arc / step));
                for (int j = 0; j < k; j++) {
                    if (j == 0) {
                        out.add(ring.get(seg));   // 精确打卡点
                    } else {
                        out.add(pointAtArc(curve, nextCp, arc * j / k));
                    }
                }
            }
        }
        return out;
    }

    /** 闭合 Catmull-Rom 样条插值（tension=0.5），t∈[0,1) 对应 p1→p2。 */
    private static double[] catmullRom(double[] p0, double[] p1, double[] p2, double[] p3, double t) {
        double t2 = t * t, t3 = t2 * t;
        double lat = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3);
        double lon = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3);
        return new double[]{lat, lon};
    }

    /** 折线长度（可带闭合尾点）。 */
    private static double polylineLength(List<double[]> curve, double[] tail) {
        double len = 0;
        for (int i = 1; i < curve.size(); i++) {
            len += haversine(curve.get(i - 1)[0], curve.get(i - 1)[1],
                    curve.get(i)[0], curve.get(i)[1]);
        }
        if (tail != null && !curve.isEmpty()) {
            double[] last = curve.get(curve.size() - 1);
            len += haversine(last[0], last[1], tail[0], tail[1]);
        }
        return len;
    }

    /** 在折线上按弧长取点。 */
    private static double[] pointAtArc(List<double[]> curve, double[] tail, double want) {
        double acc = 0;
        for (int i = 1; i < curve.size(); i++) {
            double[] a = curve.get(i - 1), b = curve.get(i);
            double d = haversine(a[0], a[1], b[0], b[1]);
            if (acc + d >= want) {
                double f = d > 0 ? (want - acc) / d : 0;
                return new double[]{a[0] + (b[0] - a[0]) * f,
                                    a[1] + (b[1] - a[1]) * f};
            }
            acc += d;
        }
        if (tail != null && !curve.isEmpty()) {
            double[] a = curve.get(curve.size() - 1);
            double d = haversine(a[0], a[1], tail[0], tail[1]);
            double f = d > 0 ? Math.min(1.0, (want - acc) / d) : 0;
            return new double[]{a[0] + (tail[0] - a[0]) * f,
                                a[1] + (tail[1] - a[1]) * f};
        }
        return curve.isEmpty() ? new double[]{0, 0} : curve.get(curve.size() - 1);
    }
    /** 判定点是否在围栏多边形内（射线法）。 */
    public static boolean isInsideFence(double lat, double lon) {
        if (polygonList.size() < 3) return true;
        boolean inside = false;
        int n = polygonList.size();
        for (int i = 0, j = n - 1; i < n; j = i++) {
            double yi = polygonList.get(i)[0], xi = polygonList.get(i)[1];
            double yj = polygonList.get(j)[0], xj = polygonList.get(j)[1];
            boolean intersect = ((yi > lat) != (yj > lat))
                    && (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi);
            if (intersect) inside = !inside;
        }
        return inside;
    }



    /** 实测分段配速的波动幅度（最大段与最小段之差的一半）。 */
    private static double paceSpread(double[] pts) {
        double lo = AutoBrushPolicy.minPace();
        double hi = AutoBrushPolicy.maxPace();
        int total = pts.length / 7;
        double segDist = 0, maxP = 0, minP = 1e9;
        long segStartT = 0;
        for (int i = 1; i < total; i++) {
            int b = i * 7, pb = (i - 1) * 7;
            segDist += haversine(pts[pb + 1], pts[pb + 2], pts[b + 1], pts[b + 2]);
            if (segDist >= 200.0) {
                double dur = (pts[b] - segStartT) / 1000.0;
                if (dur > 0) {
                    double sp = dur / (segDist / 1000.0);
                    if (sp > maxP) maxP = sp;
                    if (sp < minP) minP = sp;
                }
                segDist = 0;
                segStartT = (long) pts[b];
            }
        }
        if (maxP <= 0 || minP >= 1e9) return 0;
        double half = (maxP - minP) / 2.0;
        // 留一点额外保险
        return half * 1.15;
    }

    /**
     * 依据实测分段配速算出配速修正系数。
     * 返回 >1 表示应放慢（配速数值变大），<1 表示应加快。
     */
    private static double paceAdjustFactor(double[] pts) {
        double lo = AutoBrushPolicy.minPace();
        double hi = AutoBrushPolicy.maxPace();
        int total = pts.length / 7;
        double segDist = 0, maxP = 0, minP = 1e9;
        long segStartT = 0;
        for (int i = 1; i < total; i++) {
            int b = i * 7, pb = (i - 1) * 7;
            segDist += haversine(pts[pb + 1], pts[pb + 2], pts[b + 1], pts[b + 2]);
            if (segDist >= 200.0) {
                double dur = (pts[b] - segStartT) / 1000.0;
                if (dur > 0) {
                    double sp = dur / (segDist / 1000.0);
                    if (sp > maxP) maxP = sp;
                    if (sp < minP) minP = sp;
                }
                segDist = 0;
                segStartT = (long) pts[b];
            }
        }
        if (maxP <= 0) return 0;
        if (hi > 0 && maxP > hi) {
            // 最快段超上限：按比例放慢
            return maxP / hi;
        }
        if (lo > 0 && minP < lo) {
            // 最慢段低于下限：按比例加快（数值变小）
            return lo / minP;
        }
        return 0;
    }

    /** 200m 分段配速是否全部落在策略区间内。 */
    private static boolean paceFits(double[] pts) {
        double lo = AutoBrushPolicy.minPace();
        double hi = AutoBrushPolicy.maxPace();
        if (lo <= 0 && hi <= 0) return true;
        int total = pts.length / 7;
        double segDist = 0;
        long segStartT = 0, segStartSteps = 0;
        for (int i = 1; i < total; i++) {
            int b = i * 7, pb = (i - 1) * 7;
            segDist += haversine(pts[pb + 1], pts[pb + 2], pts[b + 1], pts[b + 2]);
            if (segDist >= 200.0) {
                double dur = (pts[b] - segStartT) / 1000.0;
                if (dur > 0) {
                    double segPace = dur / (segDist / 1000.0);
                    if (lo > 0 && segPace < lo) return false;
                    if (hi > 0 && segPace > hi) return false;
                }
                segDist = 0;
                segStartT = (long) pts[b];
                segStartSteps = (long) pts[b + 6];
            }
        }
        return true;
    }

    /** 各分段配速的离散程度（用于择优）。 */
    private static double segmentPaceSpread(double[] pts) {
        int total = pts.length / 7;
        double segDist = 0, spread = 0, first = -1;
        long segStartT = 0;
        for (int i = 1; i < total; i++) {
            int b = i * 7, pb = (i - 1) * 7;
            segDist += haversine(pts[pb + 1], pts[pb + 2], pts[b + 1], pts[b + 2]);
            if (segDist >= 200.0) {
                double dur = (pts[b] - segStartT) / 1000.0;
                if (dur > 0) {
                    double segPace = dur / (segDist / 1000.0);
                    if (first < 0) first = segPace;
                    double d = Math.abs(segPace - first);
                    if (d > spread) spread = d;
                }
                segDist = 0;
                segStartT = (long) pts[b];
            }
        }
        return spread;
    }

    /** 转成与 track.txt 相同的点格式：t,lat,lon,speed,bearing,acc,steps */
    private static double[] toPointArray(List<double[]> raw, double paceSecPerKm, int cadenceSpm) {
        int n = raw.size();
        double[] out = new double[n * 7];
        double speed = 1000.0 / paceSecPerKm;         // m/s
        // 步长：优先用策略推导的步长，保证步频/步长判据都落在要求区间
        double stepLen = AutoBrushPolicy.deriveStride(paceSecPerKm);
        long t = 0;
        long steps = 0;
        double cumDist = 0;
        double prevLat = 0, prevLon = 0;
        for (int i = 0; i < n; i++) {
            double[] p = raw.get(i);
            double[] q = raw.get((i + 1) % n);
            double d = haversine(p[0], p[1], q[0], q[1]);
            // 时间戳按实际位移/速度推进（毫秒精度，与真实 GPS 一致）：
            // 每 200m 分段的时长与里程成固定比例，分段配速因此精确稳定。
            if (i > 0) {
                double prevD = haversine(prevLat, prevLon, p[0], p[1]);
                t += (long) Math.round(prevD / speed * 1000.0);
            }

            double bearing = bearingOf(p[0], p[1], q[0], q[1]);
            int b = i * 7;
            out[b] = t;
            out[b + 1] = p[0];
            out[b + 2] = p[1];
            out[b + 3] = speed;
            out[b + 4] = bearing;
            out[b + 5] = 3.5 + (i % 7) * 0.35;    // accuracy 3.5~5.5m
            // 步数：由「累计距离 / 目标步长」直接求得，而不是逐段累加取整。
            // 逐段累加会让每段都带 ±0.5 步误差，200m 分段统计时步长/步频波动被放大；
            // 直接由累计距离求值可使全程步长严格贴合目标值，分段统计也稳定。
            if (i > 0) {
                double dd = haversine(prevLat, prevLon, p[0], p[1]);
                cumDist += dd;
                steps = (long) Math.round(cumDist / stepLen);
            }
            out[b + 6] = steps;
            prevLat = p[0];
            prevLon = p[1];
        }
        return out;
    }

    private static double bearingOf(double lat1, double lon1, double lat2, double lon2) {
        double y = Math.sin(Math.toRadians(lon2 - lon1)) * Math.cos(Math.toRadians(lat2));
        double x = Math.cos(Math.toRadians(lat1)) * Math.sin(Math.toRadians(lat2))
                - Math.sin(Math.toRadians(lat1)) * Math.cos(Math.toRadians(lat2)) * Math.cos(Math.toRadians(lon2 - lon1));
        double br = Math.toDegrees(Math.atan2(y, x));
        return (br + 360.0) % 360.0;
    }

    static double haversine(double lat1, double lon1, double lat2, double lon2) {
        double dLat = Math.toRadians(lat2 - lat1);
        double dLon = Math.toRadians(lon2 - lon1);
        double a = Math.sin(dLat / 2) * Math.sin(dLat / 2)
                + Math.cos(Math.toRadians(lat1)) * Math.cos(Math.toRadians(lat2))
                * Math.sin(dLon / 2) * Math.sin(dLon / 2);
        double c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
        return EARTH_R * c;
    }
}
