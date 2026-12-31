package com.autobrush.inject;

import android.location.Location;
import android.os.SystemClock;
import android.util.Log;

import java.lang.reflect.Field;
import java.lang.reflect.Method;

/**
 * 平台定位伪造：在系统 GPS 回调入口（LocationManager$locationListener$1.onLocationChanged）
 * 改写 android.location.Location 的经纬度。
 *
 * 为什么必须在这里：
 *   - 围栏/打卡点坐标是服务端下发的 GCJ-02（高德坐标）
 *   - 系统 GPS 给的是 WGS-84
 *   - App 的 LocationManager.handlePlatformLocation 会做 GPS→GCJ02 转换
 *   - 若在这里喂 GCJ-02，会被二次转换，位置偏移数百米而落在围栏外
 *   - 所以要喂反算后的 WGS-84，让 App 原生转换链产出目标 GCJ-02
 *
 * 改写后，地图显示、轨迹记录、围栏判定、步频/配速计算全部自然一致——
 * 这才是真正的"定位欺骗"，而不是只改下游消费端。
 */
public final class AutoBrushSpoof {

    private static final String TAG = "AutoBrushSpoof";

    private AutoBrushSpoof() {}

    /**
     * 把系统定位改写成轨迹上的当前点（不推进游标）。
     * 返回 true 表示已改写。改写后由 App 原生链路继续处理：
     * 坐标转换 → 有效性校验 → AppLocation → locationFlow（地图/轨迹/围栏）。
     */
    public static boolean spoof(Location real) {
        if (!AutoBrush.isEnabled()) return false;
        if (real == null) return false;
        // 关键：mock provider 已经在推送 WGS-84 坐标了，系统回调拿到的就是它。
        // 此时**绝不能**再改写——否则会把 WGS-84 当成 GCJ-02 再设一遍，
        // App 随后再做一次 GPS→GCJ-02 转换 → 双重转换 → 位置偏出围栏几百米。
        // v1.7.15 兼容：新版 LocationManager.startLocation 同时订阅 gps / fused / network，
        // fused 是系统真实 provider，不会被 mock provider 覆盖；若放行，真实坐标会经
        // SystemLocationSelection 混入 locationFlow，把轨迹拉出围栏。
        // 因此仅对 mock provider 自身的 gps/network 回调保持原样，其余 provider（fused 等）
        // 一律改写为当前轨迹点的 WGS-84 坐标。
        String provider = real.getProvider();
        if (MockLocation.isInstalled()
                && ("gps".equals(provider) || "network".equals(provider))) {
            Log.i(TAG, "mock provider active, keep original WGS-84: " + provider);
            return false;
        }
        try {
            double[] cur = AutoBrush.currentWgs84Point();
            if (cur == null) return false;

            real.setLatitude(cur[0]);
            real.setLongitude(cur[1]);

            // 速度/精度也要跟上，否则 RunLocationGate 会因速度异常拒绝该点
            float sp = (float) AutoBrush.nextSpeed();
            try {
                real.setSpeed(sp);
            } catch (Throwable ignore) {}
            try {
                real.setAccuracy(4.0f);
            } catch (Throwable ignore) {}
            try {
                long t = real.getTime();
                if (t <= 0) real.setTime(System.currentTimeMillis());
                long el = real.getElapsedRealtimeNanos();
                if (el <= 0) real.setElapsedRealtimeNanos(SystemClock.elapsedRealtimeNanos());
            } catch (Throwable ignore) {}

            Log.i(TAG, "spoofed -> " + cur[0] + "," + cur[1]);
            AutoBrush.markSpoofOk(true);
            return true;
        } catch (Throwable t) {
            Log.e(TAG, "spoof: " + t);
            return false;
        }
    }

    /**
     * 直接向 LocationManager 注入一个伪造定位（不依赖系统 GPS 回调）。
     * 用于室内无 GPS 信号、或系统回调频率不足时的兜底。
     *
     * @param locationManager LocationManager 实例
     * @return true 表示已注入
     */
    public static boolean inject(Object locationManager) {
        if (!AutoBrush.isEnabled() || locationManager == null) return false;
        try {
            // LocationManager.running 为 false 时 handlePlatformLocation 会直接丢弃该点，
            // 这里提前判断，避免"注入了但没生效"的困惑。
            try {
                Field rf = locationManager.getClass().getDeclaredField("running");
                rf.setAccessible(true);
                Object running = rf.get(locationManager);
                if (running instanceof Boolean && !((Boolean) running)) {
                    Log.w(TAG, "inject proceeds despite running=false");
                    AutoBrush.markInjectError("running=false");
                    return false;
                }
            } catch (Throwable ignore) {}

            double[] next = AutoBrush.nextWgs84Point();
            if (next == null) return false;

            Location fake = new Location("gps");
            fake.setLatitude(next[0]);
            fake.setLongitude(next[1]);
            fake.setSpeed((float) AutoBrush.nextSpeed());
            fake.setAccuracy(4.0f);
            fake.setTime(System.currentTimeMillis());
            fake.setElapsedRealtimeNanos(SystemClock.elapsedRealtimeNanos());

            Method m = null;
            Class<?> c = locationManager.getClass();
            while (c != null && m == null) {
                try {
                    m = c.getDeclaredMethod("handlePlatformLocation", Location.class);
                    m.setAccessible(true);
                } catch (NoSuchMethodException e) {
                    c = c.getSuperclass();
                }
            }
            if (m == null) {
                Log.e(TAG, "inject: handlePlatformLocation not found");
                AutoBrush.markInjectError("方法未找到");
                AutoBrush.markInjectOk(false);
                return false;
            }
            m.invoke(locationManager, fake);
            AutoBrush.markInjectOk(true);
            return true;
        } catch (Throwable t) {
            Log.e(TAG, "inject: " + t);
            AutoBrush.markInjectError(String.valueOf(t.getMessage()));
            AutoBrush.markInjectOk(false);
            return false;
        }
    }
}
