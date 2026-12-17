package android.content;
import android.content.res.AssetManager;
import android.content.res.Resources;
public class Context {
  public Object getSystemService(String name){ return null; }
  public static final String LOCATION_SERVICE = "location";
  public Context getApplicationContext(){return this;}
  public AssetManager getAssets(){return null;}
  public Resources getResources(){return null;}
  public void registerReceiver(BroadcastReceiver r, IntentFilter f){}
}
