package com.autobrush.inject;

import android.app.Activity;
import android.app.Application;
import android.content.Context;
import android.content.res.Resources;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.util.Log;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;

/**
 * 应用内一键启停悬浮按钮。
 *
 * 由 MainActivity.onCreate 末尾调用 attachButton(Activity) 触发，
 * 以普通 View 形式叠加到 android.R.id.content 中，
 * 不需要 SYSTEM_ALERT_WINDOW 权限，也不改动任何 Compose 代码。
 */
public final class AutoBrushUi {

    private static volatile boolean lifecycleInstalled = false;
    private static volatile boolean toastShown = false;

    private AutoBrushUi() {}

    /** 已挂载过按钮的 Activity，避免重复添加。 */
    private static final java.util.Set<Activity> attached =
            java.util.Collections.newSetFromMap(new java.util.WeakHashMap<Activity, Boolean>());

    /**
     * 注册 Activity 生命周期回调，在每个 Activity 的 onResume 时确保按钮存在。
     *
     * 单靠 MainActivity.onCreate 挂载不够稳：
     *   · Activity 重建（配置变化/进程恢复）时 onCreate 可能不重跑
     *   · 首次布局尚未完成时 addView 可能被 Compose 覆盖
     * 在 onResume 里兜底检查，能保证任何时候进 App 都能看到按钮。
     */
    public static void installLifecycleHook(final Context appCtx) {
        try {
            if (lifecycleInstalled) return;
            lifecycleInstalled = true;
            Application app = null;
            try {
                app = (Application) appCtx;
            } catch (Throwable ignore) {}
            if (app == null) {
                Log.w("AutoBrushUi", "installLifecycleHook: ctx is not Application");
                return;
            }
            app.registerActivityLifecycleCallbacks(new Application.ActivityLifecycleCallbacks() {
                @Override public void onActivityCreated(Activity a, android.os.Bundle b) {
                    try { attachButton(a); } catch (Throwable ignore) {}
                }
                @Override public void onActivityStarted(Activity a) {
                    try { if (!isAttached(a)) attachButton(a); } catch (Throwable ignore) {}
                }
                @Override public void onActivityResumed(Activity a) {
                    try {
                        if (!isAttached(a)) attachButton(a);
                        // 首次进入界面时弹一次提示：确认注入器确实已加载
                        if (!toastShown) {
                            toastShown = true;
                            new Handler(Looper.getMainLooper()).postDelayed(new Runnable() {
                                @Override public void run() {
                                    try {
                                        Toast.makeText(a, "刷圈" + VER
                                                + " 已加载（右下角悬浮球，点击开关）",
                                                Toast.LENGTH_LONG).show();
                                        new Handler(Looper.getMainLooper()).postDelayed(
                                            new Runnable() {
                                                @Override public void run() {
                                                    try {
                                                        Toast.makeText(a,
                                                                "若无悬浮球，可用广播开关：\n"
                                                                + "adb shell am broadcast -n com.gscakids."
                                                                + "campusrun.a8fe61b7491164303a149007e9fc18d05/"
                                                                + "com.autobrush.inject.AutoBrushReceiver"
                                                                + " -a com.autobrush.inject.CONTROL --es cmd toggle\n"
                                                                + "（先在阳光跑页选好围栏再开）",
                                                                Toast.LENGTH_LONG).show();
                                                    } catch (Throwable ignore) {}
                                                }
                                            }, 4000L);
                                    } catch (Throwable ignore) {}
                                }
                            }, 1500L);
                        }
                    } catch (Throwable ignore) {}
                }
                @Override public void onActivityPaused(Activity a) {}
                @Override public void onActivityStopped(Activity a) {}
                @Override public void onActivitySaveInstanceState(Activity a, android.os.Bundle b) {}
                @Override public void onActivityDestroyed(Activity a) {}
            });
            Log.i("AutoBrushUi", "lifecycle hook installed");
        } catch (Throwable t) {
            Log.e("AutoBrushUi", "installLifecycleHook: " + t);
        }
    }

    /** 由 smali 调用：MainActivity.onCreate 末尾 attachButton(p0)。 */
    public static void attachButton(final Activity act) {
        try {
            // 已经（或即将）挂过就不再挂。
            // 注意：onActivityCreated/Started/Resumed + 三个延迟重试会在同一毫秒内
            // 并发调用 attachButton，所以必须在入口就占位，
            // 否则 4 个调用都会通过检查 → 叠出 4 个同款按钮与 4 个窗口。
            if (isAttached(act)) {
                Log.i("AutoBrushUi", "already attached, skip");
                return;
            }
            try { attachedActs.add(act); } catch (Throwable ignore) {}
            Log.i("AutoBrushUi", "attachButton called, act=" + act);
            final Handler h = new Handler(Looper.getMainLooper());
            // 延迟到 Compose 完成首次布局后再叠加，避免被 setContentView 覆盖
            h.postDelayed(new Runnable() {
                @Override public void run() { doAttach(act); }
            }, 800L);
            // 兜底：若 800ms 后仍未挂上（root 为空等），再试两次
            h.postDelayed(new Runnable() {
                @Override public void run() {
                    if (!isAttached(act)) doAttach(act);
                }
            }, 2500L);
            h.postDelayed(new Runnable() {
                @Override public void run() {
                    if (!isAttached(act)) doAttach(act);
                }
            }, 6000L);
        } catch (Throwable t) {
            Log.e("AutoBrushUi", "attachButton: " + t);
        }
    }

    private static boolean isAttached(Activity act) {
        try {
            ViewGroup root = (ViewGroup) act.getWindow().getDecorView()
                    .findViewById(android.R.id.content);
            if (root != null) {
                for (int i = 0; i < root.getChildCount(); i++) {
                    View c = root.getChildAt(i);
                    if (c != null && "autobrush_fab".equals(c.getTag())) return true;
                }
            }
        } catch (Throwable ignore) {}
        // WindowManager 独立窗口方式：记录已挂载的 Activity
        try {
            if (attachedActs.contains(act)) return true;
        } catch (Throwable ignore) {}
        return false;
    }

    /** 已经通过 WindowManager 挂上悬浮球的 Activity。 */
    private static final java.util.Set<Activity> attachedActs =
            java.util.Collections.newSetFromMap(
                    new java.util.WeakHashMap<Activity, Boolean>());

    private static void doAttach(final Activity act) {
        try {
            // 用 Activity.addContentView：它会把 View 加到 content 的最上层，
            // 比手动 findViewById(android.R.id.content) 更可靠
            //（edge-to-edge 下 content 布局在某些 ROM 上取不到或被覆盖）。
            final ViewGroup root;
            try {
                root = (ViewGroup) act.getWindow()
                        .getDecorView()
                        .findViewById(android.R.id.content);
            } catch (Throwable t) {
                Log.e("AutoBrushUi", "root lookup: " + t);
                try { attachedActs.remove(act); } catch (Throwable ignore) {}
                return;
            }
            Log.i("AutoBrushUi", "doAttach on " + act.getClass().getSimpleName()
                    + ", root=" + (root == null ? "null" : root.getClass().getSimpleName()));
            // 避免重复添加
            for (int i = 0; i < root.getChildCount(); i++) {
                View c = root.getChildAt(i);
                if (c != null && "autobrush_fab".equals(c.getTag())) {
                    Log.i("AutoBrushUi", "fab already attached");
                    return;
                }
            }

            final TextView fab = new TextView(act);
            fab.setTag("autobrush_fab");
            fab.setText(shortLabel(AutoBrush.isEnabled()));
            fab.setTextColor(Color.WHITE);
            fab.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f);
            fab.setGravity(Gravity.CENTER);
            fab.setMaxWidth(dp(act, 190));
            fab.setMinWidth(dp(act, 120));
            fab.setPadding(dp(act, 14), dp(act, 10), dp(act, 14), dp(act, 10));
            fab.setElevation(dp(act, 12));

            GradientDrawable bg = new GradientDrawable();
            bg.setColor(AutoBrush.isEnabled() ? Color.parseColor("#2E7D32") : Color.parseColor("#B71C1C"));
            bg.setCornerRadius(dp(act, 20));
            fab.setBackground(bg);

            fab.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    boolean on = !AutoBrush.isEnabled();
                    AutoBrush.setEnabled(on);
                    fab.setText(shortLabel(on));
                    GradientDrawable g = new GradientDrawable();
                    g.setColor(on ? Color.parseColor("#2E7D32") : Color.parseColor("#B71C1C"));
                    g.setCornerRadius(dp(act, 20));
                    fab.setBackground(g);
                    Log.i("AutoBrushUi", "toggle -> " + (on ? "ON" : "OFF"));
                    // 开启后提示下一步：在 App 内点「开始」
                    if (on) {
                        try {
                            Toast.makeText(act, "刷圈已开启，去跑步页点「开始」即可", Toast.LENGTH_LONG).show();
                        } catch (Throwable ignore) {}
                    }
                }
            });

            // 长按展开详细状态面板：显示定位通道、围栏、里程、配速步频
            fab.setOnLongClickListener(new View.OnLongClickListener() {
                @Override public boolean onLongClick(View v) {
                    showPanel(act, root);
                    return true;
                }
            });

            // 挂在右下角：避开状态栏与 App 顶栏，比右上角更不容易被遮挡
            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    Gravity.BOTTOM | Gravity.END);
            lp.bottomMargin = dp(act, 140);
            lp.rightMargin = dp(act, 16);

            // 三级挂载策略，任一成功即停。
            // ① WindowManager 独立窗口（TYPE_APPLICATION_PANEL）：
            //    Android 14 + Compose 下，往 content 里 addView 的 View 可能在
            //    Compose 后续布局重建时被吞掉（Toast 能显示但按钮不见了就是这个症状）。
            //    独立窗口不依赖 content 布局，天然在最上层，且不需要额外权限。
            if (attachViaWindowManager(act, fab)) {
                try { attachedActs.add(act); } catch (Throwable ignore) {}
                Log.i("AutoBrushUi", "floating button attached via WindowManager");
                try {
                    Toast.makeText(act, "悬浮球已就位（右下角，点击开关）",
                            Toast.LENGTH_SHORT).show();
                } catch (Throwable ignore) {}
            } else {
                try {
                    // ② addContentView：加到 content 顶层
                    act.addContentView(fab, lp);
                    fab.bringToFront();
                    Log.i("AutoBrushUi", "floating button attached via addContentView, text=" + fab.getText());
                    try {
                        Toast.makeText(act, "悬浮球已就位（右下角，点击开关）",
                                Toast.LENGTH_SHORT).show();
                    } catch (Throwable ignore) {}
                } catch (Throwable t) {
                    Log.e("AutoBrushUi", "addContentView failed: " + t);
                    if (root != null) {
                        try {
                            // ③ 直接往 content 里加
                            root.addView(fab, lp);
                            fab.bringToFront();
                            Log.i("AutoBrushUi", "floating button attached via root.addView");
                            try {
                                Toast.makeText(act, "悬浮球已就位（右下角，点击开关）",
                                        Toast.LENGTH_SHORT).show();
                            } catch (Throwable ignore) {}
                        } catch (Throwable t2) {
                            Log.e("AutoBrushUi", "root.addView failed: " + t2);
                            // 连 content 都挂不上：至少用 Toast 让用户知道状态
                            try {
                                Toast.makeText(act,
                                        "刷圈" + VER + " 已加载（悬浮球挂载失败，可用 adb 广播开关）",
                                        Toast.LENGTH_LONG).show();
                            } catch (Throwable ignore) {}
                        }
                    }
                }
            }

            // 定期刷新按钮文字（显示喂点进度）
            final Handler h = new Handler(Looper.getMainLooper());
            h.postDelayed(new Runnable() {
                @Override public void run() {
                    try {
                        fab.setText(shortLabel(AutoBrush.isEnabled()));
                        h.postDelayed(this, 1000L);
                    } catch (Throwable ignore) {}
                }
            }, 1000L);

            Log.i("AutoBrushUi", "floating button attached");
        } catch (Throwable t) {
            Log.e("AutoBrushUi", "attachButton: " + t);
        }
    }

    /**
     * 用 WindowManager 的独立窗口挂载悬浮球（TYPE_APPLICATION_PANEL）。
     *
     * 为什么不直接用 content：Android 14 上 App 开启了 edge-to-edge
     * （WindowCompat.setDecorFitsSystemWindows(window, false)），
     * 且界面是 Compose，content 的子 View 会在 Compose 重建布局时被替换掉，
     * 表现为「Toast 能弹、按钮却永远不出现」。
     *
     * TYPE_APPLICATION_PANEL 只需要一个有效的 window token，
     * 不需要 SYSTEM_ALERT_WINDOW 权限（那是 TYPE_APPLICATION_OVERLAY 才有）。
     */
    private static boolean attachViaWindowManager(final Activity act, final TextView fab) {
        try {
            android.view.WindowManager wm =
                    (android.view.WindowManager) act.getWindowManager();
            if (wm == null) return false;
            android.view.WindowManager.LayoutParams lp =
                    new android.view.WindowManager.LayoutParams(
                            android.view.WindowManager.LayoutParams.WRAP_CONTENT,
                            android.view.WindowManager.LayoutParams.WRAP_CONTENT,
                            android.view.WindowManager.LayoutParams.TYPE_APPLICATION_PANEL,
                            android.view.WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                                    | android.view.WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                            android.graphics.PixelFormat.TRANSLUCENT);
            // 必须带上 Activity 的 window token，否则抛 BadTokenException。
            // 用 Window.getAttributes().token —— 这是公开 API；
            // View.getWindowToken() 是 hidden API，在 Android 14 上不存在（会 NoSuchMethodError）。
            try {
                android.view.WindowManager.LayoutParams attrs =
                        act.getWindow().getAttributes();
                lp.token = (attrs != null) ? attrs.token : null;
            } catch (Throwable t) {
                Log.w("AutoBrushUi", "getAttributes().token failed: " + t);
            }
            // 用 RIGHT 而不是 END：END 会被系统按 layoutDirection 解析，
            // 在部分机型上被当成 START，导致按钮贴到左边（实测 dumpsys: gr=BOTTOM START CENTER）。
            lp.gravity = Gravity.BOTTOM | Gravity.RIGHT;
            lp.x = dp(act, 16);
            lp.y = dp(act, 56);        // 贴近屏幕底部，避免压住「在所选围栏内运动可计入成绩」等提示
            wm.addView(fab, lp);
            try { attachedActs.add(act); } catch (Throwable ignore) {}
            Log.i("AutoBrushUi", "WindowManager addView ok, token=" + (lp.token != null)
                    + ", text=" + fab.getText());
            return true;
        } catch (Throwable t) {
            Log.e("AutoBrushUi", "WindowManager addView failed: " + t);
            return false;
        }
    }

    /** 版本号：肉眼可辨，方便确认装的是哪一版。 */
    public static final String VER = "v24";

    /** 按钮上的简短状态（完整状态靠长按展开面板）。 */
    private static String shortLabel(boolean on) {
        if (!on) return "刷圈 OFF\n" + VER;
        String s = AutoBrush.status();
        // 只取第一行 + 定位通道那一行
        String[] lines = s.split("\n");
        StringBuilder sb = new StringBuilder("刷圈 ON\n" + VER);
        if (lines.length > 2) sb.append("\n").append(lines[2]);
        return sb.toString();
    }

    /** 详细状态面板：覆盖一层可关闭的浮层。 */
    private static void showPanel(final Activity act, final ViewGroup root) {
        try {
            // 已存在则先移除
            for (int i = 0; i < root.getChildCount(); i++) {
                View c = root.getChildAt(i);
                if (c != null && "autobrush_panel".equals(c.getTag())) {
                    root.removeView(c);
                    return;
                }
            }
            TextView panel = new TextView(act);
            panel.setTag("autobrush_panel");
            panel.setText(AutoBrush.status());
            panel.setTextColor(Color.WHITE);
            panel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f);
            panel.setGravity(Gravity.START);
            panel.setPadding(dp(act, 12), dp(act, 10), dp(act, 12), dp(act, 10));
            GradientDrawable bg = new GradientDrawable();
            bg.setColor(0xE6202020);
            bg.setCornerRadius(dp(act, 10));
            panel.setBackground(bg);

            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    Gravity.BOTTOM | Gravity.END);
            lp.bottomMargin = dp(act, 220);
            lp.rightMargin = dp(act, 16);
            try {
                act.addContentView(panel, lp);
            } catch (Throwable t) {
                if (root != null) try { root.addView(panel, lp); } catch (Throwable ignore) {}
            }
            panel.bringToFront();

            // 8 秒后自动收起
            new Handler(Looper.getMainLooper()).postDelayed(new Runnable() {
                @Override public void run() {
                    try {
                        for (int i = 0; i < root.getChildCount(); i++) {
                            View c = root.getChildAt(i);
                            if (c != null && "autobrush_panel".equals(c.getTag())) {
                                root.removeView(c);
                                break;
                            }
                        }
                    } catch (Throwable ignore) {}
                }
            }, 8000L);

            // 点击面板关闭
            panel.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    try { root.removeView(v); } catch (Throwable ignore) {}
                }
            });
        } catch (Throwable t) {
            Log.e("AutoBrushUi", "showPanel: " + t);
        }
    }

    private static int dp(Context c, int v) {
        try {
            return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                    c.getResources().getDisplayMetrics());
        } catch (Throwable t) {
            return v * 3;
        }
    }
}
