package android.location;

import java.util.List;

public class LocationManager {
  public static final String GPS_PROVIDER = "gps";
  public static final String NETWORK_PROVIDER = "network";
  public static final String PASSIVE_PROVIDER = "passive";
  public void addTestProvider(String name, boolean requiresNetwork, boolean requiresSatellite,
      boolean requiresCell, boolean hasMonetaryCost, boolean supportsAltitude,
      boolean supportsSpeed, boolean supportsBearing, int powerRequirement, int accuracy) {}
  public void removeTestProvider(String name) {}
  public void setTestProviderLocation(String provider, Location location) {}
  public void setTestProviderEnabled(String provider, boolean enabled) {}
  public void requestLocationUpdates(String provider, long minTimeMs, float minDistanceM,
      Object listener, Object looper) {}
  public List<String> getAllProviders() { return null; }
  public boolean isProviderEnabled(String provider) { return false; }
}
