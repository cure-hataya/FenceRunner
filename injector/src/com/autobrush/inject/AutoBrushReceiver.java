package com.autobrush.inject;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * 独立的控制入口（导出），供 adb 显式广播触发，不依赖悬浮按钮。
 *
 * 用法：
 *   adb shell am broadcast -n com.gscakids.campusrun.a8fe61b7491164303a149007e9fc18d05/com.autobrush.inject.AutoBrushReceiver -a com.autobrush.inject.CONTROL --es cmd toggle
 *   ... --es cmd on | off | status
 *
 * 为什么需要它：应用内悬浮按钮依赖 MainActivity 正常启动并完成布局，
 * 若 UI 挂载失败（异常、Compose 覆盖、Activity 重建等），就没有任何手动开关。
 * 这个 Receiver 在进程启动时即可响应，且能直接回显当前状态到 logcat。
 */
public class AutoBrushReceiver extends BroadcastReceiver {

    private static final String TAG = "AutoBrush";

    @Override
    public void onReceive(Context ctx, Intent intent) {
        try {
            String cmd = intent != null ? intent.getStringExtra("cmd") : null;
            if (cmd == null) cmd = "status";
            switch (cmd) {
                case "on":
                    AutoBrush.setEnabled(true);
                    break;
                case "off":
                    AutoBrush.setEnabled(false);
                    break;
                case "toggle":
                    AutoBrush.setEnabled(!AutoBrush.isEnabled());
                    break;
                case "auto":
                    // 自动模式：选好围栏后自动开跑
                    AutoBrush.setAutoStartOnFence(true);
                    if (AutoBrush.isEnabled()) AutoBrush.setEnabled(false);
                    Log.i(TAG, "auto mode on: 选好围栏后会自动开跑");
                    break;
                case "autooff":
                    AutoBrush.setAutoStartOnFence(false);
                    break;
                case "status":
                    break;
                default:
                    Log.w(TAG, "unknown cmd: " + cmd);
            }
            Log.i(TAG, "RECEIVED cmd=" + cmd + " enabled=" + AutoBrush.isEnabled()
                    + "\n--- status ---\n" + AutoBrush.status());
        } catch (Throwable t) {
            Log.e(TAG, "receiver error: " + t);
        }
    }
}
