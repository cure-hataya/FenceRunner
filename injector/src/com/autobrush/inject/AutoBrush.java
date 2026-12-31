package com.autobrush.inject;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.lang.reflect.InvocationHandler;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Timer;
import java.util.TimerTask;

/**
 * 内置注入器。随 App 进程启动，读取 assets/autobrush/track.txt，
 * 按 1Hz 节奏把伪造 AppLocation 喂给 TrackRecorder。
 *
 * 不引入 Frida/Xposed/外部 so，因此不触发 AntiCheatManager 的
 * FRIDA_INDICATORS / XPOSED_INDICATORS / 端口 27042 检测。
 */
public final class AutoBrush {

    private static final String TAG = "AutoBrush";
    // 喂点是否已跑完（跑完后停止喂点，但保持接管以便跑中抽检仍放行）
    private static volatile boolean feedFinished = false;
    // 轨迹参数：优先由服务端下发的判据推导，兜底用下列默认值
    private static volatile double paceSecPerKm = 225.0;
    private static volatile int cadenceSpm = 180;
    private static volatile int targetDistanceM = 5000;
    private static volatile boolean userOverride = false;   // 用户是否手动指定过参数
    private static volatile boolean enabled = false;
    private static volatile boolean feeding = false;
    private static volatile boolean stopFlag = false;
    private static Object recorderRef = null;
    private static Context appCtx = null;
    private static double[] pts = null;   // 每点 7 个: t,lat,lon,speed,bearing,acc,steps
    private static int idx = 0;
    private static long baseNs = 0L;
    private static long baseWall = 0L;
    private static Timer timer = null;
    private static Handler main = null;
    // 真实定位锚点：轨迹整体平移到这个位置，保证落在学校围栏内
    private static volatile double anchorLat = Double.NaN;
    private static volatile double anchorLon = Double.NaN;
    private static volatile double shiftLat = 0.0;
    private static volatile double shiftLon = 0.0;
    // LocationManager 实例（由 LocationForegroundService 捕获），用于无 GPS 时主动注入
    private static volatile Object locationManagerRef = null;
    // 当前轨迹是否为围栏轨迹（决定围栏捕获后是否需要重建）
    private static volatile boolean usingFenceTrack = false;
    // 自动模式：捕获到围栏后自动开启刷圈（省去手动找开关的步骤）
    private static volatile boolean autoStartOnFence = false;

    /** 由 Receiver 的 cmd=auto 设置。 */
    public static void setAutoStartOnFence(boolean on) {
        autoStartOnFence = on;
        Log.i(TAG, "autoStartOnFence=" + on);
    }
    // 定位通道状态（供状态面板显示）
    private static volatile boolean injectOk = false;   // 主动注入是否成功
    private static volatile boolean spoofOk = false;    // 系统 GPS 回调是否已改写
    private static volatile int injectCount = 0;        // 注入成功次数
    private static volatile int injectFailCount = 0;    // 注入失败次数
    private static volatile String lastInjectErr = "";

    public static void markInjectOk(boolean ok) {
        injectOk = ok;
        if (ok) {
            injectCount++;
        } else {
            injectFailCount++;
        }
    }

    public static void markInjectError(String msg) {
        lastInjectErr = msg == null ? "" : msg;
    }

    public static void markSpoofOk(boolean ok) {
        spoofOk = ok;
    }

    /** 由 LocationForegroundService 创建 LocationManager 后调用，捕获实例。 */
    public static void captureLocationManager(Object lm) {
        if (lm == null) return;
        locationManagerRef = lm;
        Log.i(TAG, "locationManager captured: " + lm.getClass().getName());
        // 刷圈已开启时，Service 起来即可开始注入（Service 启动 = 用户点了「开始」）
        if (enabled && timer == null) {
            try {
                startFeeding();
            } catch (Throwable t) {
                Log.e(TAG, "captureLocationManager startFeeding: " + t);
            }
        }
    }

    public static Object locationManager() { return locationManagerRef; }

    private AutoBrush() {}

    public static void init(Context ctx) {
        appCtx = ctx.getApplicationContext();
        main = new Handler(Looper.getMainLooper());
        try {
            loadTrack();
            registerControl(ctx);
            // 安装系统级 mock provider（替换系统 gps/network provider）
            // 先清掉上次运行残留的 test provider（App 被杀时系统不会自动清理，
            // 会导致真实定位永久失效）
            try {
                MockLocation.clearStale(appCtx);
            } catch (Throwable ignore) {}
            // 注意：这里**不**安装 mock provider。
            // provider 一旦替换系统的 gps/network，真实定位就彻底没了；
            // 未开刷圈时应该让 App 用真实定位。
            // 因此推迟到「开启刷圈」时才接管，关掉时恢复。
            Log.i(TAG, "mock provider: " + MockLocation.status());
            // 在每个 Activity 的 onResume 里确保悬浮按钮存在
            AutoBrushUi.installLifecycleHook(appCtx);
            Log.i(TAG, "init OK points=" + (pts != null ? pts.length / 7 : -1));
            // 启动即打印完整状态：用户一打开 App 就能在 logcat 确认注入器是否活着
            Log.i(TAG, "BOOT_STATUS\n" + status());
            Log.i(TAG, "BOOT_HINT: 开关可用 adb 广播："
                    + "adb shell am broadcast -n com.gscakids.campusrun.a8fe61b7491164303a149007e9fc18d05"
                    + "/com.autobrush.inject.AutoBrushReceiver -a com.autobrush.inject.CONTROL --es cmd toggle");
        } catch (Throwable t) {
            Log.e(TAG, "init failed: " + t);
        }
    }

    /** 注册广播：adb shell am broadcast -a com.example.xyp.AUTOBRUSH --es cmd start|stop */
    private static void registerControl(Context ctx) {
        try {
            BroadcastReceiver r = new BroadcastReceiver() {
                @Override public void onReceive(Context c, Intent i) {
                    String cmd = i.getStringExtra("cmd");
                    if (cmd == null) return;
                    if ("pace".equals(cmd)) {
                        // --ei pace 300 --ei distance 3000
                        Object p = i.getExtras() == null ? null : i.getExtras().get("pace");
                        Object d = i.getExtras() == null ? null : i.getExtras().get("distance");
                        if (p instanceof Number) {
                            // 手动配速同样受学校硬门槛 180~720 s/km 约束，避免误设作弊值
                            paceSecPerKm = Math.max(180.0, Math.min(720.0, ((Number) p).doubleValue()));
                        }
                        if (d instanceof Number) targetDistanceM = ((Number) d).intValue();
                        userOverride = true;
                        Log.i(TAG, "params pace=" + paceSecPerKm + " distance=" + targetDistanceM);
                        return;
                    }
                    if ("start".equals(cmd)) setEnabled(true);
                    else if ("stop".equals(cmd)) setEnabled(false);
                }
            };
            IntentFilter f = new IntentFilter("com.example.xyp.AUTOBRUSH");
            ctx.registerReceiver(r, f);
            Log.i(TAG, "control receiver registered");
        } catch (Throwable t) {
            Log.e(TAG, "registerControl: " + t);
        }
    }

    private static void loadTrack() {
        List<double[]> list = new ArrayList<double[]>();
        BufferedReader br = null;
        try {
            br = new BufferedReader(new InputStreamReader(
                    appCtx.getAssets().open("autobrush/track.txt"), "UTF-8"));
            String first = br.readLine();
            int n = Integer.parseInt(first.trim());
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.length() == 0) continue;
                String[] f = line.split(",");
                double[] row = new double[]{
                        Double.parseDouble(f[0]), Double.parseDouble(f[1]),
                        Double.parseDouble(f[2]), Double.parseDouble(f[3]),
                        Double.parseDouble(f[4]), Double.parseDouble(f[5]),
                        Double.parseDouble(f[6])
                };
                list.add(row);
            }
            pts = new double[list.size() * 7];
            for (int i = 0; i < list.size(); i++) {
                System.arraycopy(list.get(i), 0, pts, i * 7, 7);
            }
        } catch (Throwable t) {
            Log.e(TAG, "loadTrack: " + t);
        } finally {
            if (br != null) try { br.close(); } catch (Throwable ignore) {}
        }
    }

/**
 * 一键启停。on=true 时：
 *  - enabled 立即置位，人脸核验/步数补丁即刻生效
 *  - 喂点定时器在 recorder 就绪后自动开始
 * on=false 时完全关闭（停止喂点 + 关闭人脸/步数接管）。
 */
    public static void setEnabled(boolean on) {
        if (on && !enabled) {
            enabled = true;
            stopFlag = false;
            feedFinished = false;
            Log.i(TAG, "enabled ON (recorder ready=" + (recorderRef != null) + ")");
            // 此刻才接管系统定位：provider 替换后真实定位就没了，
            // 所以必须同时启动心跳持续供给位置。
            if (appCtx != null) {
                MockLocation.install(appCtx);
                MockLocation.startHeartbeat();
                Log.i(TAG, "mock provider: " + MockLocation.status());
            }
            startFeeding();
        } else if (!on && enabled) {
            enabled = false;
            stopFlag = true;
            feedFinished = false;
            stopFeeding();
            // 关闭刷圈：撤掉 mock provider，让 App 恢复真实定位
            MockLocation.stopHeartbeat();
            MockLocation.uninstall();
            Log.i(TAG, "stopped at idx=" + idx + ", mock provider removed");
        }
    }

    /** 只停止喂点，保留接管状态（人脸/步数仍生效）。 */
    private static void stopFeeding() {
        if (timer != null) { timer.cancel(); timer = null; }
    }

    public static boolean isEnabled() { return enabled; }

    /**
     * 轨迹点之间的时间步长（毫秒）。
     *
     * 心跳必须按这个节奏推进，否则「每秒推一个点」会把轨迹的时间轴拉伸，
     * 位移/时间比失真 → App 算出的配速偏离目标值。
     * pts 每点 7 个数：{t, lat, lon, speed, bearing, acc, steps}，
     * pts[0] 是第一点时间、pts[7] 是第二点时间。
     */
    public static synchronized long pointIntervalMs() {
        if (pts == null || pts.length < 14) return 1000L;
        long d = (long) (pts[7] - pts[0]);
        if (d <= 0) return 1000L;
        return d;
    }

    /**
     * 下一个轨迹点相对于当前点的真实时间间隔（毫秒）。
     *
     * 心跳必须按「每个点自己的时间差」推进，而不是固定使用首段间隔：
     * 平滑绕圈轨迹的段弧长略有差异，等距点的间距在 0.95~1.05m 波动，
     * 固定间隔会让真实位移/时间比随之漂移，200m 分段配速踩出策略区间。
     * 按逐点时间差调度可使实际配速严格等于 pts 内时间戳推导的配速。
     */
    public static synchronized long nextPointIntervalMs() {
        if (pts == null || pts.length < 14) return 1000L;
        int total = pts.length / 7;
        int k = Math.min(Math.max(idx - 1, 0), total - 2);
        long d = (long) (pts[(k + 1) * 7] - pts[k * 7]);
        if (d <= 0) return pointIntervalMs();
        return d;
    }

    /**
     * 围栏被捕获后的回调。
     *
     * 场景：用户先开刷圈开关（此时还没有围栏，用的是 assets 里的默认轨迹），
     * 之后才在「阳光跑」里选围栏。此时必须**重建轨迹并重置游标**，
     * 否则会用错误坐标跑完全程。
     */
    public static void onFenceCaptured() {
        try {
            if (!AutoBrushFence.hasFence()) return;
            if (pts != null && usingFenceTrack) return;   // 已经是围栏轨迹，无需重建
            if (!enabled) {
                // 自动模式：捕获到围栏就开跑（用户不需要再找开关）
                if (autoStartOnFence) {
                    Log.i(TAG, "fence captured -> auto start");
                    setEnabled(true);
                }
                return;
            }
            Log.i(TAG, "fence captured while enabled -> rebuilding track");
            stopFeeding();
            idx = 0;
            startFeeding();
            // 立刻推一个围栏内的位置，别等下一个心跳周期
            MockLocation.pushCurrent();
        } catch (Throwable t) {
            Log.e(TAG, "onFenceCaptured: " + t);
        }
    }

    /** 服务端判据到达后重建轨迹（仅尚未真正开跑时；已开跑不打断）。 */
    public static void onPolicyCaptured() {
        try {
            if (!enabled || !AutoBrushFence.hasFence()) return;
            if (timer != null && idx > 2) return;
            stopFeeding();
            usingFenceTrack = false;
            idx = 0;
            startFeeding();
            MockLocation.pushCurrent();
            Log.i(TAG, "policy captured -> fence track rebuilt");
        } catch (Throwable t) {
            Log.e(TAG, "onPolicyCaptured: " + t);
        }
    }

    /** 供 UI 显示当前状态。 */
    /** 悬浮球状态面板：显示整条链路的实时状态，便于真机定位卡点。 */
    public static String status() {
        StringBuilder sb = new StringBuilder();
        if (!enabled) {
            sb.append("刷圈 OFF");
        } else if (feedFinished) {
            sb.append("刷圈已完成\n").append(idx).append("/")
              .append(pts == null ? 0 : pts.length / 7);
        } else {
            sb.append("刷圈 ON\n").append(idx).append("/")
              .append(pts == null ? 0 : pts.length / 7);
        }

        // ① 围栏
        if (AutoBrushFence.hasFence()) {
            sb.append("\n围栏 ").append(AutoBrushFence.checkpointCount()).append("点");
        } else {
            sb.append("\n围栏未加载");
        }

        // ② 系统级接管状态（mock provider）
        sb.append("\n系统 ").append(MockLocation.status());
        // ③ 定位通道
        String loc = locationChannelState();
        sb.append("\n定位 ").append(loc);

        // ③ 当前伪造坐标（GCJ02）
        double[] cur = currentGcj02Point();
        if (cur != null) {
            sb.append(String.format(Locale.US, "\n位置 %.5f,%.5f", cur[0], cur[1]));
        }

        // ④ 已走里程与配速步频（注入器自己的统计）
        double[] m = progress();
        if (m != null) {
            sb.append(String.format(Locale.US, "\n注入 %.0fm 配速%.0fs/km 步频%.0f",
                    m[0], m[1], m[2]));
        }

        // ⑤ App 侧实际记录到的（证明注入真的流进了 recorder）
        String app = appRecorded();
        if (app != null) sb.append("\nApp ").append(app);

        // ⑤ 服务端判据
        String pol = AutoBrushPolicy.summary();
        if (pol != null && pol.length() > 0) sb.append("\n").append(pol);
        if (AutoBrushPolicy.hasRule()) {
            sb.append("\n参数 ").append(Math.round(AutoBrushPolicy.resolvedPace()))
              .append("s/km ").append(AutoBrushPolicy.resolvedCadence())
              .append("spm 步长").append(String.format(Locale.US, "%.2f", AutoBrushPolicy.resolvedStride()));
        }
        return sb.toString();
    }

    /**
     * 读取 App 侧 recorder 实际记录到的轨迹统计。
     * 返回 null 表示还没拿到 recorder。
     */
    private static String appRecorded() {
        Object rec = recorderRef;
        if (rec == null) return "待Service";
        try {
            Field tp = rec.getClass().getField("trackPoints");
            Object pts = tp.get(rec);
            int n = 0;
            if (pts instanceof List) n = ((List<?>) pts).size();
            Field st = rec.getClass().getField("trackState");
            Object flow = st.get(rec);
            double dist = -1;
            if (flow != null) {
                try {
                    // StateFlow.getValue() → TrackState
                    Method gv = flow.getClass().getMethod("getValue");
                    Object state = gv.invoke(flow);
                    if (state != null) {
                        Method gm = state.getClass().getMethod("getTotalDistance");
                        Object d = gm.invoke(state);
                        if (d instanceof Number) dist = ((Number) d).doubleValue();
                    }
                } catch (Throwable ignore) {}
            }
            StringBuilder sb = new StringBuilder();
            sb.append("已记").append(n).append("点");
            if (dist >= 0) sb.append(String.format(Locale.US, " %.0fm", dist));
            return sb.toString();
        } catch (Throwable t) {
            return "读取失败";
        }
    }

    /** 定位通道状态：判定注入是否真正生效。 */
    private static String locationChannelState() {
        if (locationManagerRef == null) return "待Service启动";
        if (injectCount > 0) {
            return spoofOk ? ("已欺骗" + injectCount) : ("已注入" + injectCount);
        }
        if (injectFailCount > 0) {
            String e = lastInjectErr;
            return "注入失败" + (e.isEmpty() ? "" : "(" + e + ")");
        }
        return "未开始";
    }

    /** 已走里程、平均配速、步频。 */
    private static double[] progress() {
        if (pts == null || idx <= 0) return null;
        int total = pts.length / 7;
        int k = Math.min(idx, total) - 1;
        if (k < 0) return null;
        double dist = 0;
        for (int i = 1; i <= k; i++) {
            int b = i * 7, pb = (i - 1) * 7;
            dist += haversine(pts[pb + 1], pts[pb + 2], pts[b + 1], pts[b + 2]);
        }
        double durMs = pts[k * 7];
        double pace = durMs > 0 ? (durMs / 1000.0) / (dist / 1000.0) : 0;
        double steps = pts[k * 7 + 6];
        double cad = durMs > 0 ? steps / (durMs / 60000.0) : 0;
        return new double[]{dist, pace, cad};
    }

    private static double haversine(double lat1, double lon1, double lat2, double lon2) {
        double R = 6371000.0;
        double p1 = Math.toRadians(lat1), p2 = Math.toRadians(lat2);
        double dp = Math.toRadians(lat2 - lat1), dl = Math.toRadians(lon2 - lon1);
        double x = Math.sin(dp / 2) * Math.sin(dp / 2)
                + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
        return R * 2 * Math.atan2(Math.sqrt(x), Math.sqrt(1 - x));
    }

    private static void startFeeding() {
        if (pts == null) { loadTrack(); }
        if (pts == null || pts.length < 14) {
            Log.e(TAG, "no track, cannot start");
            enabled = false;
            return;
        }
        // 注入主通道是 LocationManager（原生链路），recorder 只是兜底。
        // 两者都没有时还不能开始：Service 未启动，running=false，注入会被忽略。
        // 围栏轨迹必须在「等 locationManager/recorder」之前构建：
        // 点「开始」之前 Service 还没起、recorder 还没有，
        // 若把构建放在后面会直接 return，pts 仍是 assets 里的默认轨迹，
        // 于是推出去的位置在别的城市 → App 判定「当前位置在围栏外」。
        // v1.7.15 兼容：必须在构建围栏轨迹之前先按服务端判据求解配速/步频。
        // 旧顺序是先 buildTrack(默认 330s/km) 再 resolve()，导致「先开开关、
        // 后起 Service」时轨迹按默认值固定下来，策略到达后也不会重建；
        // 服务端把 200m 连续段/异常次数改为可配置后，这可能踩线。
        if (!userOverride && AutoBrushPolicy.hasRule()) {
            AutoBrushPolicy.resolve();
            paceSecPerKm = AutoBrushPolicy.resolvedPace();
            cadenceSpm = AutoBrushPolicy.resolvedCadence();
            targetDistanceM = AutoBrushPolicy.deriveDistance();
        }
        usingFenceTrack = false;
        // 服务端围栏未下发时启用已验证的目标围栏兜底，绝不回退到 assets 默认坐标
        AutoBrushFence.ensureFallbackFence();
        if (AutoBrushFence.hasFence()) {
            double[] fencePts = AutoBrushFence.buildTrack(
                    paceSecPerKm, cadenceSpm, targetDistanceM);
            if (fencePts != null && fencePts.length >= 14) {
                pts = fencePts;
                usingFenceTrack = true;
                Log.i(TAG, "using fence track, points=" + (pts.length / 7)
                        + " checkpoints=" + AutoBrushFence.checkpointCount());
            } else {
                Log.e(TAG, "fence track build failed, fallback to asset track");
            }
        }

        // 心跳是轨迹推进器，必须启动（位置要持续变化，App 才会持续做围栏判定）
        MockLocation.startHeartbeat();

        // computeShift 必须在 waiting 分支**之前**执行：
        // 围栏捕获时 Service/recorder 还没就绪，若此时提前 return，
        // shift 会保留上一轮的旧值（真实定位锚点算出来的平移量），
        // 把整条围栏轨迹平移几百米 → 位置又跑到围栏外。
        computeShift();

        if (locationManagerRef == null && recorderRef == null) {
            Log.i(TAG, "waiting for location manager / recorder");
            // 即使喂点还没开始，也要把围栏内的位置推出去（围栏校验/地图需要）
            MockLocation.pushCurrent();
            return;
        }
        // 依据服务端下发的判据求解配速/步频/步长（用户手动指定过则不覆盖）
        if (!userOverride && AutoBrushPolicy.hasRule()) {
            AutoBrushPolicy.resolve();
            paceSecPerKm = AutoBrushPolicy.resolvedPace();
            cadenceSpm = AutoBrushPolicy.resolvedCadence();
            targetDistanceM = AutoBrushPolicy.deriveDistance();
            Log.i(TAG, "policy-derived: pace=" + Math.round(paceSecPerKm) + "s/km cadence="
                    + cadenceSpm + " distance=" + targetDistanceM + "m  ("
                    + AutoBrushPolicy.summary() + ")");
        }

        // 围栏感知：若已拿到围栏配置，用围栏内经过打卡点的轨迹
        idx = 0;
        long now = System.currentTimeMillis();
        baseWall = now;
        baseNs = System.nanoTime();
        stopFlag = false;
        final long interval = Math.max(1L, (long) (pts[7] - pts[0]));
        timer = new Timer("AutoBrushFeeder", true);
        timer.schedule(new TimerTask() {
            @Override public void run() { tick(); }
        }, 0, interval);
        Log.i(TAG, "started interval=" + interval + " points=" + pts.length / 7);
    }

    /**
 * 计算轨迹平移量：把内置轨迹首点平移到真实定位锚点。
 * 用米级偏移换算经纬度增量，保持 haversine 距离不变（配速/步频/分段判据不受影响）。
 */
    private static void computeShift() {
        if (pts == null || pts.length < 14) return;
        // 围栏模式下轨迹本来就落在围栏里（与服务端围栏同坐标系），
        // 不能再按真实定位平移，否则会被拉出围栏。
        if (AutoBrushFence.hasFence()) {
            Log.i(TAG, "fence mode: no anchor shift");
            shiftLat = 0; shiftLon = 0;
            return;
        }
        if (Double.isNaN(anchorLat)) {
            Log.i(TAG, "no anchor yet, use original coords");
            shiftLat = 0; shiftLon = 0;
            return;
        }
        double baseLat = pts[1], baseLon = pts[2];
        double dLatMeters = (anchorLat - baseLat) * 111320.0;
        double dLonMeters = (anchorLon - baseLon) * 111320.0
                * Math.cos(Math.toRadians(baseLat));
        shiftLat = dLatMeters / 111320.0;
        shiftLon = dLonMeters / (111320.0 * Math.cos(Math.toRadians(baseLat)));
        Log.i(TAG, "shift lat=" + shiftLat + " lon=" + shiftLon
                + " (anchor " + anchorLat + "," + anchorLon + ")");
    }

    /**
     * 在 TrackRecorder.onLocationReceived 方法开头调用。
     *
     * 注意：定位欺骗已在上游（LocationManager 的系统 GPS 回调入口）完成，
     * 这里的 AppLocation 已经是伪造好的，因此**不再吞掉**它——
     * 否则地图显示（走 locationFlow）仍是真实位置，而轨迹却是假的，两者不一致。
     * 返回 false 表示不拦截，交由 App 原逻辑处理。
     */
    public static boolean intercept(Object recorder, Object loc) {
        // mock provider 已接管系统定位时，onLocationReceived 收到的本来就是伪造位置，
        // **绝不能吞掉**——吞掉会让 TrackRecorder 收不到任何点，
        // 它的「总距离」恒为 0 米，提交给服务端的轨迹也是空的（成绩无效）。
        // 只有「App 内注入」模式（没有 mock provider）才需要吞掉真实定位。
        if (MockLocation.isInstalled()) {
            Log.i(TAG, "mock provider active, keep native recorder path");
            return false;
        }
        if (feeding) return false;      // 自己喂的点不吞
        boolean firstRef = (recorderRef == null && recorder != null);
        if (firstRef) {
            recorderRef = recorder;
            Log.i(TAG, "recorder captured, ready=" + enabled);
        }
        if (!enabled) return false;
        captureAnchor(loc);
        // 轨迹就绪后启动兜底注入（无 GPS 信号时由定时器驱动）
        if (firstRef && timer == null) {
            startFeeding();
        }
        return false;
    }

    /** 捕获真实定位作为轨迹锚点，保证伪造轨迹落在用户所在围栏内。 */
    private static void captureAnchor(Object loc) {
        if (loc == null || !Double.isNaN(anchorLat)) return;
        try {
            Method gLat = loc.getClass().getMethod("getLatitude");
            Method gLon = loc.getClass().getMethod("getLongitude");
            double la = ((Number) gLat.invoke(loc)).doubleValue();
            double lo = ((Number) gLon.invoke(loc)).doubleValue();
            if (la == 0.0 && lo == 0.0) return;
            anchorLat = la;
            anchorLon = lo;
            Log.i(TAG, "anchor captured: " + la + "," + lo);
        } catch (Throwable t) {
            Log.e(TAG, "captureAnchor: " + t);
        }
    }

/**
 * TrackRecorder.stopRun() 调用：用户在 App 内结束跑步。
 * 只停喂点，保留接管（人脸/步数补丁继续生效，保证结算数据正常）。
 */
    public static void onRunStopped() {
        if (!enabled) return;
        stopFeeding();
        Log.i(TAG, "run stopped by app, feeding stopped at idx=" + idx);
    }

    /**
     * StepSensorManager.getSessionStepCount 调用：>=0 时覆盖，-1 表示走原逻辑。
     * 注意：接管期间必须始终返回注入值，否则真实计步器（≈0）会触发 S2/S4 判据。
     */
    public static long currentSteps() {
        if (!enabled || pts == null) return -1L;
        int total = pts.length / 7;
        if (total == 0) return -1L;
        // 尚未喂点时也返回 0 步（与真实计步器初始值一致），接管期间不回落
        int k = Math.min(Math.max(idx - 1, 0), total - 1);
        return (long) pts[k * 7 + 6];
    }

    /**
     * 取一个可用的起点（不要求 enabled）。
     *
     * 用途：mock provider 一装上就替换了系统的 gps/network，
     * 如果此时不立刻给一个位置，App 会「45 秒内没有获得有效定位」而超时失败。
     * 所以装 provider 的瞬间必须有一个点可推。
     */
    public static synchronized double[] anyPoint() {
        if (pts == null) return null;
        int total = pts.length / 7;
        if (total == 0) return null;
        return new double[]{pts[1], pts[2]};      // 轨迹首点
    }

    /**
     * 取当前轨迹点（GCJ-02），不推进游标。
     * 供系统 GPS 回调改写使用：与定时器注入的位置保持一致，不会重复推进。
     */
    public static synchronized double[] currentGcj02Point() {
        if (pts == null) return null;
        int total = pts.length / 7;
        if (total == 0) return null;
        int k = Math.min(Math.max(idx - 1, 0), total - 1);
        return new double[]{pts[k * 7 + 1] + shiftLat, pts[k * 7 + 2] + shiftLon};
    }

    /**
     * 取轨迹上的下一个点（GCJ-02，高德坐标 —— 与服务端围栏同坐标系）。
     * 内部维护游标，供平台定位改写与 recorder 直喂共用。
     */
    public static synchronized double[] nextGcj02Point() {
        if (!enabled || pts == null) return null;
        int total = pts.length / 7;
        if (total == 0) return null;
        if (idx >= total) {
            // 轨迹走完：停在最后一点，不越界
            int last = (total - 1) * 7;
            return new double[]{pts[last + 1], pts[last + 2]};
        }
        int b = idx * 7;
        double lat = pts[b + 1] + shiftLat;
        double lon = pts[b + 2] + shiftLon;
        idx++;
        return new double[]{lat, lon};
    }

    /**
     * 取轨迹上的下一个点并反算成 WGS-84，供系统 GPS 回调改写。
     * App 的 handlePlatformLocation 会再做 GPS→GCJ02 转换，最终落到围栏内。
     */
    public static double[] nextWgs84Point() {
        double[] g = nextGcj02Point();
        if (g == null) return null;
        return CoordTransform.gcj02ToWgs84(g[0], g[1]);
    }

    /** 当前点的 GCJ-02 坐标反算成 WGS-84（不推进游标）。 */
    public static double[] currentWgs84Point() {
        double[] g = currentGcj02Point();
        if (g == null) return null;
        return CoordTransform.gcj02ToWgs84(g[0], g[1]);
    }

    /** 当前点的速度（m/s），供伪造定位设置 speed。 */
    public static double nextSpeed() {
        if (!enabled || pts == null) return 0;
        int total = pts.length / 7;
        int k = Math.min(Math.max(idx - 1, 0), total - 1);
        return pts[k * 7 + 3];
    }

    /** 当前点的累计步数。 */
    public static long currentStepCount() {
        if (!enabled || pts == null) return 0;
        int total = pts.length / 7;
        int k = Math.min(Math.max(idx - 1, 0), total - 1);
        return (long) pts[k * 7 + 6];
    }

    /**
     * decideOfflineIdentity 调用：注入时返回 passed=true。
     */
    public static Object faceDecision(Object decision) {
        if (!enabled) return decision;
        return makeDecision(true);
    }

    /**
     * 构造一个 passed=true 的 OfflineIdentityDecision。
     *
     * 由 smali 在 decideOfflineIdentity 的构造点调用，替代在 smali 里手写
     * new-instance + 浮点常量 —— smali 的 const 对浮点字面量会产生
     * "imprecise constant"，导致 dex verifier 拒绝整个类
     * （报错：args to 'if' (Undefined, Imprecise Constant: 127) must be integral）。
     */
    public static Object buildPassedDecision() {
        return makeDecision(true);
    }

    /**
     * 供 smali 在 getPassed() 调用点做 null 保护：
     * 返回一个 passed=true 的 OfflineIdentityDecision 实例。
     * 反射构造失败时返回一个非 null 的占位，避免调用方 NPE。
     */
    public static Object passedDecision() {
        Object d = makeDecision(true);
        if (d != null) return d;
        try {
            // 兜底：直接用 Unsafe/反射拿不到时，返回一个最小可用对象
            Class<?> c = Class.forName("com.campus.run.OfflineIdentityDecision");
            Constructor<?> ctor = c.getDeclaredConstructor(boolean.class, float.class, int.class, int.class);
            ctor.setAccessible(true);
            return ctor.newInstance(Boolean.TRUE, Float.valueOf(0.95f), Integer.valueOf(2), Integer.valueOf(2));
        } catch (Throwable t) {
            Log.e(TAG, "passedDecision fallback failed: " + t);
            return null;
        }
    }

    private static Object makeDecision(boolean passed) {
        try {
            Class<?> c = Class.forName("com.campus.run.OfflineIdentityDecision");
            Constructor<?> ctor = c.getDeclaredConstructor(boolean.class, float.class, int.class, int.class);
            ctor.setAccessible(true);
            return ctor.newInstance(passed, 0.95f, 2, 2);
        } catch (Throwable t) {
            Log.e(TAG, "makeDecision: " + t);
            return null;
        }
    }

    private static void tick() {
        if (!enabled || pts == null) return;
        int total = pts.length / 7;
        if (idx >= total) {
            // 轨迹跑完：停止喂点，但保持接管（人脸/步数继续生效，保证跑中抽检通过）
            feedFinished = true;
            stopFeeding();
            Log.i(TAG, "finished all points=" + total + ", feeding stopped");
            return;
        }
        try {
            // 轨迹推进已由 MockLocation 的 1Hz 心跳负责（它同时推给 mock provider）。
            // tick 只做兜底：mock provider 不可用时，才走 App 内注入 / 直喂 recorder。
            boolean pushed = false;
            if (!MockLocation.isInstalled()) {
                Object lm = locationManagerRef;
                pushed = (lm != null) && AutoBrushSpoof.inject(lm);
                if (!pushed) feedRecorderDirect();
            } else {
                pushed = true;
            }
            if (idx % 200 == 0) Log.i(TAG, "fed " + idx + "/" + total);
        } catch (Throwable t2) {
            Log.e(TAG, "tick @idx=" + idx + ": " + t2);
        }
    }

    /** 兜底：直接把伪造的 AppLocation 喂给 TrackRecorder（拿不到 LocationManager 时）。 */
    private static void feedRecorderDirect() {
        if (recorderRef == null) return;
        int total = pts.length / 7;
        int b = Math.min(idx, total - 1) * 7;
        double t = pts[b], lat = pts[b + 1] + shiftLat, lon = pts[b + 2] + shiftLon;
        double speed = pts[b + 3], bearing = pts[b + 4], acc = pts[b + 5];
        idx++;
        try {
            Object loc = makeLocation(lat, lon, speed, bearing, acc, (long) t);
            if (loc == null) return;
            feeding = true;
            try {
                Class<?> cbClass = Class.forName("kotlin.jvm.functions.Function2");
                Object callback = Proxy.newProxyInstance(
                        AutoBrush.class.getClassLoader(),
                        new Class<?>[]{cbClass},
                        new InvocationHandler() {
                            @Override public Object invoke(Object p, Method m, Object[] args) {
                                return null; // 回调仅用于通知 gate 状态，忽略即可
                            }
                        });
                Method m = recorderRef.getClass().getMethod(
                        "onLocationReceived",
                        Class.forName("com.example.xyp.location.AppLocation"),
                        cbClass);
                m.setAccessible(true);
                m.invoke(recorderRef, loc, callback);
            } finally {
                feeding = false;
            }
        } catch (Throwable t2) {
            Log.e(TAG, "feedRecorderDirect @idx=" + idx + ": " + t2);
        }
    }

    private static Object makeLocation(double lat, double lon, double speed,
                                       double bearing, double acc, long tMs) {
        try {
            Class<?> cLoc = Class.forName("com.example.xyp.location.AppLocation");
            Class<?> cSrc = Class.forName("com.example.xyp.location.AppLocationSource");
            Class<?> cClock = Class.forName("com.example.xyp.location.RunLocationClockSnapshot");
            Class<?> cInt = Class.forName("java.lang.Integer");

            Object src = cSrc.getField("SATELLITE").get(null);
            long elapsedNs = baseNs + tMs * 1000000L;
            long wall = baseWall + tMs;
            Constructor<?> clkCtor = cClock.getDeclaredConstructor(long.class, long.class);
            clkCtor.setAccessible(true);
            Object clock = clkCtor.newInstance(elapsedNs, wall);
            Object sat = cInt.getMethod("valueOf", int.class).invoke(null, 12);

            // (D,D,J,J,F,F,F,Z,AppLocationSource,Z,Integer,RunLocationClockSnapshot)
            Class<?>[] sig = new Class<?>[]{
                    double.class, double.class, long.class, long.class,
                    float.class, float.class, float.class, boolean.class,
                    cSrc, boolean.class, cInt, cClock
            };
            Constructor<?> ctor = cLoc.getDeclaredConstructor(sig);
            ctor.setAccessible(true);
            return ctor.newInstance(
                    lat, lon, wall, elapsedNs,
                    (float) speed, (float) acc, (float) bearing,
                    true, src, false, sat, clock);
        } catch (Throwable t) {
            Log.e(TAG, "makeLocation: " + t);
            return null;
        }
    }
}
