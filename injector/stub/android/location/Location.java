package android.location;

public class Location {
  public Location(String provider) {}
  public void setLatitude(double lat) {}
  public void setLongitude(double lon) {}
  public double getLatitude() { return 0; }
  public double getLongitude() { return 0; }
  public void setSpeed(float s) {}
  public float getSpeed() { return 0; }
  public void setAccuracy(float a) {}
  public void setBearing(float b) {}
  public float getBearing() { return 0; }
  public float getAccuracy() { return 0; }
  public void setTime(long t) {}
  public long getTime() { return 0; }
  public void setElapsedRealtimeNanos(long n) {}
  public long getElapsedRealtimeNanos() { return 0; }
  public String getProvider() { return null; }
}
