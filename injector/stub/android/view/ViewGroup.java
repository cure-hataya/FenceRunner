package android.view;
import android.content.Context;
public class ViewGroup extends View {
  public ViewGroup(Context c){ super(c); }
  public int getChildCount(){ return 0; }
  public View getChildAt(int i){ return null; }
  public void addView(View v, ViewGroup.LayoutParams p){}
  public void removeView(View v){}
  public static class LayoutParams {
    public static final int WRAP_CONTENT = -2;
    public static final int MATCH_PARENT = -1;
    public LayoutParams(int w,int h){}
    public LayoutParams(int w,int h,int g){}
    public int topMargin, rightMargin, leftMargin, bottomMargin;
  }
}
