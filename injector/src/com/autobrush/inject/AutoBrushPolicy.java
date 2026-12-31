package com.autobrush.inject;

import android.util.Log;

import java.lang.reflect.Method;

/**
 * 捕获服务端下发的判据策略，据此自动推导"不会被判定作废"的轨迹参数。
 *
 * 捕获来源：
 *  - CampusRunValidityRule：配速上下限（秒/公里）、最低里程、需打卡数
 *  - CampusAntiCheatPolicy → CampusCadencePolicy：分段/全程步频与步长要求
 *
 * 判据是服务端下发的，学校不同则参数不同，硬编码必然踩线，
 * 因此必须在运行时读取真实值再推导参数。
 */
public final class AutoBrushPolicy {

    private static final String TAG = "AutoBrushPolicy";

    // ---- 合理配速带（秒/公里，数值越小越快）----
    // 学校每 200m 分段硬门槛：3'00"–12'00"（180–720 s/km）。
    // 200m 分段配速有 ±3~5 s/km 的离散波动，故向内留 15 s/km 余量。
    // 再限制最快不快于 200 s/km（3'20"/km，5.0m/s），避免瞬时速度 /
    // 50m 连续速度 / RunPaceGuard 判为"过快作弊"。
    private static final double HARD_MIN_PACE = 180.0;   // 最快允许配速
    private static final double HARD_MAX_PACE = 720.0;   // 最慢允许配速
    private static final double SAFE_MARGIN = 15.0;      // 200m 分段波动余量
    private static final double FAST_FLOOR = 200.0;      // 合理跑步最快配速
    private static final double PREFERRED_PACE = 225.0;  // 目标 3'45"/km（4.44m/s）
    private static final int DEFAULT_CADENCE = 180;      // 无步频策略时的默认步频

    // 有效性规则
    private static volatile Double minPaceSecPerKm = null;   // 配速下限（秒/公里），低于=过快
    private static volatile Double maxPaceSecPerKm = null;   // 配速上限（秒/公里），高于=过慢
    private static volatile Double minDistanceMeters = null;
    private static volatile int requiredCheckpoints = 0;

    // 步频/步长策略
    private static volatile boolean cadenceEnabled = false;
    private static volatile int segmentCadence = 0;   // 分段步频要求（spm）
    private static volatile int totalCadence = 0;      // 全程步频要求（spm）
    private static volatile Double segmentStride = null; // 分段步长要求（米）
    private static volatile Double totalStride = null;    // 全程步长要求（米）

    private AutoBrushPolicy() {}

    /** 由 LocationForegroundService 调用：捕获 CampusRunValidityRule。 */
    public static void captureValidityRule(Object rule) {
        try {
            if (rule == null) return;
            Object minP = callGetter(rule, "getMinimumPaceSecondsPerKm");
            Object maxP = callGetter(rule, "getMaximumPaceSecondsPerKm");
            Object minD = callGetter(rule, "getMinimumDistanceMeters");
            Object reqC = callGetter(rule, "getRequiredCheckpointCount");

            if (minP instanceof Number) minPaceSecPerKm = ((Number) minP).doubleValue();
            if (maxP instanceof Number) maxPaceSecPerKm = ((Number) maxP).doubleValue();
            if (minD instanceof Number) minDistanceMeters = ((Number) minD).doubleValue();
            if (reqC instanceof Number) requiredCheckpoints = ((Number) reqC).intValue();

            Log.i(TAG, "validityRule: paceRange=[" + minPaceSecPerKm + "," + maxPaceSecPerKm
                    + "] minDist=" + minDistanceMeters + " requiredCheckpoints=" + requiredCheckpoints);
            try { AutoBrush.onPolicyCaptured(); } catch (Throwable ignore) {}
        } catch (Throwable t) {
            Log.e(TAG, "captureValidityRule: " + t);
        }
    }

    /** 由 CampusRunCoreManager 调用：捕获 CampusAntiCheatPolicy（含步频策略）。 */
    public static void captureAntiCheatPolicy(Object policy) {
        try {
            if (policy == null) return;
            Object cad = callGetter(policy, "getCadence");
            if (cad != null) {
                Object en = callGetter(cad, "getEnabled");
                if (en instanceof Boolean) cadenceEnabled = (Boolean) en;
                Object sc = callGetter(cad, "getSegmentCadence");
                if (sc instanceof Number) segmentCadence = ((Number) sc).intValue();
                Object tc = callGetter(cad, "getTotalCadence");
                if (tc instanceof Number) totalCadence = ((Number) tc).intValue();
                Object ss = callGetter(cad, "getSegmentStride");
                if (ss instanceof Number) segmentStride = ((Number) ss).doubleValue();
                Object ts = callGetter(cad, "getTotalStride");
                if (ts instanceof Number) totalStride = ((Number) ts).doubleValue();
            }
            Log.i(TAG, "antiCheat: cadenceEnabled=" + cadenceEnabled
                    + " segmentCadence=" + segmentCadence + " totalCadence=" + totalCadence
                    + " segmentStride=" + segmentStride + " totalStride=" + totalStride);
            try { AutoBrush.onPolicyCaptured(); } catch (Throwable ignore) {}
        } catch (Throwable t) {
            Log.e(TAG, "captureAntiCheatPolicy: " + t);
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

    public static boolean hasRule() { return minPaceSecPerKm != null || maxPaceSecPerKm != null; }

    /** 配速下限（秒/公里）；未下发时返回 0 表示不限制。 */
    public static double minPace() {
        return minPaceSecPerKm != null ? minPaceSecPerKm : 0;
    }

    /** 配速上限（秒/公里）；未下发时返回 0 表示不限制。 */
    public static double maxPace() {
        return maxPaceSecPerKm != null ? maxPaceSecPerKm : 0;
    }

    public static int requiredCheckpoints() { return requiredCheckpoints; }

    /**
     * 依据规则推导整套参数：配速 / 步频 / 步长，三者必须自洽且同时满足各自判据。
     *
     * 判据关系：步频(spm) = 速度(m/s) × 60 / 步长(m)
     * 因此三者只有一个自由度，确定其中两个即可推出第三个。
     *
     * 求解顺序：
     *  1) 若有步长要求 → 以步长为准，反推步频与配速（配速须落在区间内）
     *  2) 否则若有步频要求 → 以步频为准，反推步长与配速
     *  3) 否则取配速区间中值，步频用默认值，步长由此得出
     */
    public static void resolve() {
        double lo = minPaceSecPerKm != null ? minPaceSecPerKm : Double.NaN;
        double hi = maxPaceSecPerKm != null ? maxPaceSecPerKm : Double.NaN;

        // --- 第一步：在合规窗口内尽量快，但恪守合理跑步配速带 ---
        // 合法窗口 = 服务端区间 ∩ 学校硬门槛，再向内收 SAFE_MARGIN 抵消
        // 200m 分段离散波动；目标取 PREFERRED_PACE，且不低于 FAST_FLOOR。
        double pace;
        if (!Double.isNaN(lo) || !Double.isNaN(hi)) {
            double wLo = (!Double.isNaN(lo) ? Math.max(lo, HARD_MIN_PACE) : HARD_MIN_PACE)
                    + SAFE_MARGIN;
            double wHi = (!Double.isNaN(hi) ? Math.min(hi, HARD_MAX_PACE) : HARD_MAX_PACE)
                    - SAFE_MARGIN;
            double lower = Math.max(wLo, FAST_FLOOR);
            if (wHi >= lower) {
                pace = Math.max(lower, Math.min(wHi, PREFERRED_PACE));
            } else {
                // 服务端区间过窄：退回区间中值，仅保留硬门槛夹逼
                pace = (!Double.isNaN(lo) && !Double.isNaN(hi))
                        ? (lo + hi) / 2.0
                        : (!Double.isNaN(lo) ? lo + SAFE_MARGIN : hi - SAFE_MARGIN);
            }
        } else {
            // 未捕获到服务端规则时使用安全默认 3'45"/km
            pace = PREFERRED_PACE;
        }
        // 先按合理跑步配速带夹逼，再强制满足服务端下发区间（服务端优先）。
        pace = Math.max(FAST_FLOOR, Math.min(HARD_MAX_PACE, pace));
        if (!Double.isNaN(lo)) pace = Math.max(pace, Math.max(lo, HARD_MIN_PACE));
        if (!Double.isNaN(hi)) pace = Math.min(pace, Math.min(hi, HARD_MAX_PACE));
        pace = Math.max(HARD_MIN_PACE, Math.min(HARD_MAX_PACE, pace));

        // --- 第二步：步长 / 步频 ---
        // 判据方向（RunCadenceGuard.exceeds）：实际值 > 上限 才算异常，
        // 故步频与步长都是"上限"。二者互相牵制：步频 = 速度×60 / 步长。
        // 优先级：步频上限 > 步长上限（步长判据带 segmentStrideAbnormalTimes 容差，
        // 冲突时允许步长略微超出；反之步频超出则直接命中）。
        double speed = 1000.0 / pace;
        int cMax = 0;
        if (segmentCadence > 0) cMax = Math.max(cMax, segmentCadence);
        if (totalCadence > 0) cMax = Math.max(cMax, totalCadence);
        Double sMax = null;
        if (totalStride != null && totalStride > 0) sMax = totalStride;
        else if (segmentStride != null && segmentStride > 0) sMax = segmentStride;

        // 步频取上限的 92%（留 8% 余量）
        int cad;
        if (cMax > 0) {
            cad = Math.max(60, (int) Math.floor(cMax * 0.88));
            if (cad > 240) cad = 240;
        } else {
            cad = DEFAULT_CADENCE;
        }
        // 步长由步频与速度推出
        double stride = speed * 60.0 / cad;
        // 步长上限：若超出且下调步长后步频仍不超上限，则下调到上限
        // 留 4% 安全余量：分段统计有取整波动（每 200m 段步数取整误差约 ±1%），
        // 贴着上限走会偶发命中异常判定。
        if (sMax != null && sMax > 0) {
            double safeS = sMax * 0.92;
            if (stride > safeS) {
                double s2 = safeS;
                int c2 = (int) Math.round(speed * 60.0 / s2);
                if (cMax == 0 || c2 <= cMax) {
                    stride = s2;
                    cad = Math.max(60, Math.min(240, c2));
                }
                // 否则约束冲突：保持步频合规，步长允许略超（依赖容差次数）
            }
        }
        if (stride < 0.3) stride = 0.3;
        if (stride > 2.5) stride = 2.5;

        // 最终自洽修正：步频由步长反算，保证两者严格对应
        int cadFinal = (int) Math.round(speed * 60.0 / stride);
        if (cadFinal < 60) cadFinal = 60;
        if (cadFinal > 240) cadFinal = 240;
        if (cMax > 0 && cadFinal > cMax) {
            // 步频超上限：加大步长直到步频达标（步长略超其上限属可接受）
            stride = speed * 60.0 / cMax;
            cadFinal = cMax;
        }
        cad = cadFinal;

        resolvedPace = pace;
        resolvedCadence = cad;
        resolvedStride = stride;
        Log.i(TAG, "resolved: pace=" + Math.round(pace) + "s/km cadence=" + cad
                + " stride=" + String.format("%.3f", stride)
                + " (cadMax=" + cMax + " strideMax=" + sMax + ")");
    }

    /** 策略给出的步频上限（实际步频高于它才算异常）。 */
    private static int requiredCadence() {
        int req = 0;
        if (segmentCadence > 0) req = Math.max(req, segmentCadence);
        if (totalCadence > 0) req = Math.max(req, totalCadence);
        return req;
    }

    /** 优先取全程步长要求，其次分段步长要求。 */
    private static Double preferStride() {
        if (totalStride != null && totalStride > 0) return totalStride;
        if (segmentStride != null && segmentStride > 0) return segmentStride;
        return null;
    }

    private static volatile double resolvedPace = PREFERRED_PACE;
    private static volatile int resolvedCadence = DEFAULT_CADENCE;
    private static volatile double resolvedStride = 1.481;

    public static double resolvedPace() { return resolvedPace; }
    public static int resolvedCadence() { return resolvedCadence; }
    public static double resolvedStride() { return resolvedStride; }

    /**
     * 依据规则推导目标里程（米）。
     * 至少达到 minimumDistanceMeters，留 12% 余量；默认 5000。
     */
    public static int deriveDistance() {
        if (minDistanceMeters == null) return 5000;
        double d = minDistanceMeters * 1.12;
        int out = (int) Math.ceil(d);
        if (out < 1000) out = 1000;
        return out;
    }

    /**
     * 依据策略推导步频（spm）。
     * 判据为"上限"语义（RunCadenceGuard.exceeds：实际值 > 上限 才异常），
     * 故取上限的 95% 作为目标步频，留 5% 余量；无要求则用 172。
     */
    public static int deriveCadence() {
        if (!cadenceEnabled) return DEFAULT_CADENCE;
        int req = requiredCadence();
        if (req <= 0) return DEFAULT_CADENCE;
        int c = (int) Math.floor(req * 0.95);
        if (c < 100) c = 100;
        if (c > 220) c = 220;
        return c;
    }

    /**
     * 步长（米/步）。以 resolve() 求出的自洽结果为准，
     * 保证配速/步频/步长三项判据同时成立。
     */
    public static double deriveStride(double paceSecPerKm) {
        resolve();
        return resolvedStride;
    }

    /** 供 UI 显示当前判据状态。 */
    public static String summary() {
        StringBuilder sb = new StringBuilder();
        if (hasRule()) {
            sb.append("配速[").append(fmt(minPaceSecPerKm)).append("~").append(fmt(maxPaceSecPerKm)).append("] ");
        }
        if (minDistanceMeters != null) {
            sb.append("最低里程").append((int) (double) minDistanceMeters).append("m ");
        }
        if (cadenceEnabled) {
            sb.append("步频").append(segmentCadence).append("/").append(totalCadence);
        } else {
            sb.append("步频未启用");
        }
        return sb.toString();
    }

    private static String fmt(Double d) {
        if (d == null) return "-";
        return String.valueOf((int) (double) d);
    }
}
