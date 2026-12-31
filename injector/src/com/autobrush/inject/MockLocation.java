package com.autobrush.inject;

import android.content.Context;
import android.location.Criteria;
import android.location.Location;
import android.location.LocationManager;
import android.os.SystemClock;
import android.util.Log;

import java.util.Timer;
import java.util.TimerTask;

/**
 * 系统级定位欺骗：用 mock location provider 替换系统的 gps / network provider。
 *
 * 为什么必须做到系统级：
 *   App 通过系统 LocationManager 订阅 "gps" / "network" provider 拿定位，
 *   只有把这两个 provider 本身替换掉，App 才真的"拿不到真实定位"——
 *   无论是它自己的 LocationManager、还是任何第三方定位 SDK，
 *   拿到的都是我们推送的假位置。这才是真正的定位欺骗，
 *   而不是只改 App 内部某个消费端。
 *
 * 坐标��：
 *   系统 GPS 原始坐标是 WGS-84；App 拿到后会自己做 GPS→GCJ-02 转换；
 *   服务端围栏/打卡点坐标本身就是 GCJ-02。
 *   所以这里推送的必须是 WGS-84（由围栏 GCJ-02 反算而来），
 *   否则会被二次转换，位置偏移数百米而落在围栏外。
 *
 * 前置条件：需要 ACCESS_MOCK_LOCATION 权限，且用户需在
 *   「开发者选项 → 模拟位置信息应用」中选中本 App。
 */
public final class MockLocation {

    private static final String TAG = "AutoBrushMock";
    private static final String GPS = LocationManager.GPS_PROVIDER;
    private static final String NET = LocationManager.NETWORK_PROVIDER;

    private static volatile boolean installed = false;
    private static volatile String failReason = "";
    private static LocationManager sysLm = null;
    private static Timer heartbeat = null;

    private MockLocation() {}

    /**
     * 启动心跳：每 1 秒推一次当前位置。
     *
     * 为什么必须有：provider 一旦替换了系统的 gps/network，
     * 系统就**不再有任何真实定位**。若不持续推送，App 会立刻报
     * 「45 秒内没有获得有效定位」而围栏校验失败。
     *
     * 心跳推的是「当前轨迹点」——围栏捕获后 pts 会被换成围栏轨迹，
     * 于是心跳自动改推围栏内的位置，围栏校验自然通过。
     */
    public static void startHeartbeat() {
        if (heartbeat != null) return;
        try {
            heartbeat = new Timer("AutoBrushMockHeartbeat", true);
            scheduleNext(heartbeat);
            Log.i(TAG, "heartbeat started (adaptive interval)");
        } catch (Throwable t) {
            Log.e(TAG, "startHeartbeat: " + t);
        }
    }

    /** 按当前轨迹点自身的时间差调度下一次推点，保证真实配速不漂移。 */
    private static void scheduleNext(final Timer t) {
        long delay = Math.max(50L, AutoBrush.nextPointIntervalMs());
        try {
            t.schedule(new TimerTask() {
                @Override public void run() {
                    try {
                        if (!installed || heartbeat != t) return;
                        // 心跳即轨迹推进器：每次取「下一个点」并推进游标。
                        // 位置必须持续变化，App 才会持续重新做围栏判定；
                        // 若一直推同一个静止点，App 只判一次「围栏外」就不再更新。
                        double[] g = AutoBrush.nextGcj02Point();
                        if (g == null) g = AutoBrush.anyPoint();
                        if (g == null) return;
                        double[] w = CoordTransform.gcj02ToWgs84(g[0], g[1]);
                        push(w[0], w[1], AutoBrush.nextSpeed(), 0f);
                    } catch (Throwable ex) {
                        Log.e(TAG, "heartbeat: " + ex);
                    }
                    try { scheduleNext(t); } catch (Throwable ignore) {}
                }
            }, delay);
        } catch (Throwable ignore) {}
    }

    public static void stopHeartbeat() {
        try {
            if (heartbeat != null) { heartbeat.cancel(); heartbeat = null; }
        } catch (Throwable ignore) {}
    }

    /** 安装 mock provider（替换系统 gps / network）。 */
    public static boolean install(Context ctx) {
        if (installed) return true;
        try {
            LocationManager lm = (LocationManager) ctx.getSystemService(Context.LOCATION_SERVICE);
            if (lm == null) {
                fail("无 LocationManager");
                return false;
            }
            sysLm = lm;

            // 先移除可能已存在的 test provider，避免 addTestProvider 抛重复异常
            try { lm.removeTestProvider(GPS); } catch (Throwable ignore) {}
            try { lm.removeTestProvider(NET); } catch (Throwable ignore) {}

            boolean gpsOk = add(lm, GPS);
            boolean netOk = add(lm, NET);
            if (!gpsOk && !netOk) {
                fail("需在开发者选项中把本应用选为模拟位置应用");
                return false;
            }
            // 必须显式 enable：Android 的 test provider 默认是 disabled，
            // 若不 enable，系统的 isProviderEnabled("gps") 会返回 false，
            // App 就会判定"卫星定位不可用"而拒绝启动定位。
            boolean enOk = true;
            try { lm.setTestProviderEnabled(GPS, true); } catch (Throwable t) {
                enOk = false;
                Log.w(TAG, "setTestProviderEnabled(gps) failed: " + t);
            }
            try { lm.setTestProviderEnabled(NET, true); } catch (Throwable ignore) {}
            installed = true;
            failReason = "";
            Log.i(TAG, "mock provider installed: gps=" + gpsOk + " network=" + netOk
                    + " enabled=" + enOk);
            // 立刻推一个位置：App 订阅 gps 后第一帧就能拿到有效定位
            pushInitial();
            return true;
        } catch (Throwable t) {
            fail(String.valueOf(t.getMessage()));
            Log.e(TAG, "install: " + t);
            return false;
        }
    }

    private static boolean add(LocationManager lm, String provider) {
        try {
            lm.addTestProvider(provider,
                    false,   // requiresNetwork
                    false,   // requiresSatellite
                    false,   // requiresCell
                    false,   // hasMonetaryCost
                    true,    // supportsAltitude
                    true,    // supportsSpeed
                    true,    // supportsBearing
                    Criteria.POWER_LOW,
                    Criteria.ACCURACY_FINE);
            return true;
        } catch (Throwable t) {
            Log.w(TAG, "addTestProvider(" + provider + ") failed: " + t);
            return false;
        }
    }

    /**
     * 推送一个伪造位置到 mock provider。
     *
     * @param lat WGS-84 纬度
     * @param lon WGS-84 经度
     * @param speedMps 速度（m/s）
     * @return 是否推送成功
     */
    public static boolean push(double lat, double lon, double speedMps, float bearing) {
        if (!installed || sysLm == null) return false;
        try {
            Location loc = new Location(GPS);
            loc.setLatitude(lat);
            loc.setLongitude(lon);
            loc.setAccuracy(4.0f);
            loc.setSpeed((float) speedMps);
            try { loc.setBearing(bearing); } catch (Throwable ignore) {}
            loc.setTime(System.currentTimeMillis());
            loc.setElapsedRealtimeNanos(SystemClock.elapsedRealtimeNanos());
            sysLm.setTestProviderLocation(GPS, loc);
            pushCount++;
            try {
                Location loc2 = new Location(NET);
                loc2.setLatitude(lat);
                loc2.setLongitude(lon);
                loc2.setAccuracy(8.0f);
                loc2.setSpeed((float) speedMps);
                loc2.setTime(System.currentTimeMillis());
                loc2.setElapsedRealtimeNanos(SystemClock.elapsedRealtimeNanos());
                sysLm.setTestProviderLocation(NET, loc2);
            } catch (Throwable ignore) {}
            return true;
        } catch (Throwable t) {
            Log.e(TAG, "push: " + t);
            fail(String.valueOf(t.getMessage()));
            installed = false;
            return false;
        }
    }

    /** 安装完成后立即推送轨迹首点，避免 App 订阅后长时间收不到定位。 */
    private static void pushInitial() {
        try {
            // 用 anyPoint()（不要求 enabled）：装 provider 时刷圈可能还没开，
            // 但 provider 一旦替换了系统 gps，就必须立刻有位置可提供，
            // 否则 App 会报「45 秒内没有获得有效定位」而超时。
            double[] g = AutoBrush.anyPoint();
            if (g == null) {
                Log.w(TAG, "pushInitial: no track point available");
                return;
            }
            double[] w = CoordTransform.gcj02ToWgs84(g[0], g[1]);
            push(w[0], w[1], 1.0, 0f);
            Log.i(TAG, "initial position pushed: " + w[0] + "," + w[1]);
        } catch (Throwable t) {
            Log.e(TAG, "pushInitial: " + t);
        }
    }

    /** 立刻把「当前轨迹点」推出去（围栏捕获后调用，避免等心跳周期）。 */
    public static boolean pushCurrent() {
        try {
            double[] g = AutoBrush.currentGcj02Point();
            if (g == null) g = AutoBrush.anyPoint();
            if (g == null) return false;
            double[] w = CoordTransform.gcj02ToWgs84(g[0], g[1]);
            return push(w[0], w[1], AutoBrush.nextSpeed(), 0f);
        } catch (Throwable t) {
            Log.e(TAG, "pushCurrent: " + t);
            return false;
        }
    }

    /**
     * 清理上一次运行残留的 test provider。
     *
     * 为什么需要：Android **不会**在 App 进程被杀时自动移除 test provider。
     * 若上次用完刷圈直接杀进程，系统的 gps provider 会被永久替换成 mock，
     * 真实定位失效，直到本 App 再次启动并清理为止。
     * 所以每次 App 启动都要先清理残留。
     */
    public static void clearStale(Context ctx) {
        try {
            LocationManager lm = (LocationManager) ctx.getSystemService(Context.LOCATION_SERVICE);
            if (lm == null) return;
            lm.removeTestProvider(GPS);
            lm.removeTestProvider(NET);
            Log.i(TAG, "stale test providers cleared");
        } catch (Throwable t) {
            // 没装过 provider 时 removeTestProvider 会抛异常，属正常
        }
    }

    /** 卸载 mock provider，让系统恢复真实定位。 */
    public static void uninstall() {
        try {
            if (sysLm != null) {
                try { sysLm.removeTestProvider(GPS); } catch (Throwable ignore) {}
                try { sysLm.removeTestProvider(NET); } catch (Throwable ignore) {}
            }
            installed = false;
            Log.i(TAG, "mock provider removed, real GPS restored");
        } catch (Throwable t) {
            Log.e(TAG, "uninstall: " + t);
        }
    }

    public static boolean isInstalled() { return installed; }

    private static volatile int pushCount = 0;

    public static String status() {
        if (installed) return "已接管(推" + pushCount + "次)";
        if (!failReason.isEmpty()) return "接管失败:" + failReason;
        return "未接管";
    }

    private static void fail(String r) {
        failReason = r == null ? "" : r;
    }
}
