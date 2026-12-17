package android.view;
import android.content.Context;
public class View {
  public static final int VISIBLE = 0;
  public View(Context c){}
  public Object getTag(){ return null; }
  public void setTag(Object t){}
  public void setOnClickListener(OnClickListener l){}
  public void setOnLongClickListener(OnLongClickListener l){}
  public void setPadding(int l,int t,int r,int b){}
  public void setElevation(float e){}
  public void setBackground(android.graphics.drawable.Drawable b){}
  public View findViewById(int id){ return null; }
  public void bringToFront(){}
  public int[] getLocationOnScreen(){ return new int[2]; }
  public int getWidth(){ return 0; }
  public int getHeight(){ return 0; }
  public boolean isShown(){ return false; }
  public interface OnClickListener { void onClick(View v); }
  public interface OnLongClickListener { boolean onLongClick(View v); }
}
