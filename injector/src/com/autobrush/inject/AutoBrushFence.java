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

    private AutoBrushFence() {}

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

            // 路径顺序：
            //   ORDERED（有序打卡）→ 必须按服务端 getCheckpoints() 的原始顺序，
            //       否则打卡顺序不对，服务端不认。聚类过滤保持原顺序 ✓
            //   FREE / NONE（无序打卡）→ 按绕中心方位角排序，成不交叉的巡回顺序
            List<double[]> ring;
            if ("ORDERED".equals(checkpointMode)) {
                ring = new ArrayList<double[]>(sel);
                Log.i(TAG, "ordered mode: keep original checkpoint order (" + ring.size() + ")");
            } else {
                ring = orderByAngle(sel);
            }

            // 关键修复：21 个打卡点可能横跨整个城区（实测清新区↔黄埔区约 50 公里），
            // 直接把它们连成环，这条环**大部分落在服务端围栏多边形之外**。
            // 服务端的「有效里程」只统计多边形内的部分 → creditedMeters 恒为 0 → 成绩无效。
            //
            // 做法：每段先走到「朝围栏中心收缩 85%」的内部点，再精确回到打卡点。
            //   · 内部点位于「中心→顶点」的连线上，多边形为凸时必在内部 → 有效里程能累计
            //   · 打卡点仍是精确命中 → 打卡点打卡不受影响
            List<double[]> shaped = new ArrayList<double[]>();
            for (int i = 0; i < ring.size(); i++) {
                double[] cp = ring.get(i);
                shaped.add(new double[]{
                        centerLat + (cp[0] - centerLat) * 0.85,
                        centerLon + (cp[1] - centerLon) * 0.85});
                shaped.add(cp);
            }
            ring = shaped;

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
                if (best == null || segmentPaceSpread(pts) < segmentPaceSpread(best)) {
                    best = pts;
                }
                if (paceFits(pts)) break;
                // 分段配速存在固定的离散波动幅度（约 ±3s/km），
                // 所以目标配速不能取区间正中，而要取「留出波动余量」后的中值：
                //     目标 ∈ [lo + spread, hi - spread]
                // 否则即使落在区间内，波动也会把它顶出边界。
                double lo = AutoBrushPolicy.minPace();
                double hi = AutoBrushPolicy.maxPace();
                double spread = paceSpread(pts);
                double newLo = lo > 0 ? lo + spread : 0;
                double newHi = hi > 0 ? hi - spread : 0;
                if (newLo > 0 && newHi > 0 && newLo <= newHi) {
                    pace = (newLo + newHi) / 2.0;
                } else {
                    // 区间比波动还窄：只能取中值，靠 App 的 ABNORMAL_LIMIT 容差
                    pace = (lo > 0 && hi > 0) ? (lo + hi) / 2.0 : pace;
                }
                if (lo > 0 && pace < lo) pace = lo;
                if (hi > 0 && pace > hi) pace = hi;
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
     * 沿环插值出 1Hz 的点。
     *
     * 按「段」插值：环被切成 n 段（每段两端都是打卡点），
     * 每段的第一个点直接用该打卡点的原始坐标（不加抖动），
     * 因此**每个打卡点都精确落在轨迹上**（误差 0 m），
     * 而不是靠全局弧长等分去逼近（那样会偏 1~2 m）。
     */
    private static List<double[]> interpolateRing(List<double[]> ring, int targetDistance,
                                                  double speedMps) {
        List<double[]> out = new ArrayList<>();
        int n = ring.size();
        if (n == 0) return out;

        // 计算环周长
        double perimeter = 0;
        for (int i = 0; i < n; i++) {
            double[] a = ring.get(i);
            double[] b = ring.get((i + 1) % n);
            perimeter += haversine(a[0], a[1], b[0], b[1]);
        }
        if (perimeter < 1) return out;

        // 目标总长：至少绕环一圈
        double lapLen = Math.max(targetDistance, perimeter);
        int laps = (int) Math.ceil(lapLen / perimeter);
        if (laps < 1) laps = 1;
        if (laps > 50) laps = 50;

        // 点距 1.0m：让每 200m 分段的实际里程精确，
        // 分段配速 = 段时长/段里程 才能稳定等于设定值。
        double step = 1.0;

        // 每段要生成的点数（按段长分配）
        int[] segCount = new int[n];
        for (int seg = 0; seg < n; seg++) {
            double[] a = ring.get(seg);
            double[] b = ring.get((seg + 1) % n);
            double segLen = haversine(a[0], a[1], b[0], b[1]);
            int k = (int) Math.ceil(segLen / step);
            if (k < 1) k = 1;
            segCount[seg] = k;
        }

        int gIdx = 0;
        for (int lap = 0; lap < laps; lap++) {
            for (int seg = 0; seg < n; seg++) {
                double[] a = ring.get(seg);
                double[] b = ring.get((seg + 1) % n);
                int k = segCount[seg];
                for (int j = 0; j < k; j++) {
                    double f = (double) j / k;
                    double lat = a[0] + (b[0] - a[0]) * f;
                    double lon = a[1] + (b[1] - a[1]) * f;
                    // 段首 = 打卡点原始坐标，不加抖动，保证精确经过
                    if (j != 0) {
                        double jitterM = 0.45 * (Math.sin(gIdx * 0.07) * 0.6
                                + Math.sin(gIdx * 0.023 + 1.7) * 0.4);
                        double bearing = Math.atan2(b[1] - a[1],
                                (b[0] - a[0]) * Math.cos(Math.toRadians(lat)));
                        double dLat = jitterM * Math.cos(bearing) / 111320.0;
                        double dLon = jitterM * Math.sin(bearing)
                                / (111320.0 * Math.max(0.1, Math.cos(Math.toRadians(lat))));
                        double jLat = lat + dLat, jLon = lon + dLon;
                        if (isInsideFence(jLat, jLon)) { lat = jLat; lon = jLon; }
                    }
                    gIdx++;
                    out.add(new double[]{lat, lon});
                }
            }
        }
        return out;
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
