package android.view;

import android.content.Context;

public interface WindowManager {
  public static class LayoutParams extends ViewGroup.LayoutParams {
    public static final int WRAP_CONTENT = -2;
    public static final int MATCH_PARENT = -1;
    public static final int TYPE_APPLICATION_PANEL = 2;
    public static final int TYPE_APPLICATION_OVERLAY = 2038;
    public static final int FLAG_NOT_FOCUSABLE = 0x8;
    public static final int FLAG_NOT_TOUCH_MODAL = 0x20;
    public int type, flags, format, gravity, x, y;
    public android.os.IBinder token;
    public LayoutParams(int w, int h, int type, int flags, int format) {
      super(w, h);
      this.type = type; this.flags = flags; this.format = format;
    }
  }
  public void addView(View v, ViewGroup.LayoutParams p);
  public void removeView(View v);
  public void updateViewLayout(View v, ViewGroup.LayoutParams p);
}
