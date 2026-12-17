package dev.jogak.cloud;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.location.LocationManager;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;

import java.net.Inet4Address;
import java.net.InetAddress;

/** Fail closed when Android obscures access point identity. Never request GPS coordinates. */
final class WifiTrust {
    private WifiTrust() {}

    static boolean permitted(Context app) {
        return app.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
            && app.checkSelfPermission(Manifest.permission.ACCESS_BACKGROUND_LOCATION) == PackageManager.PERMISSION_GRANTED
            && app.getSystemService(LocationManager.class).isLocationEnabled();
    }

    @SuppressWarnings("deprecation")
    static String current(Context context) {
        Context app = context.getApplicationContext();
        try {
            if (!permitted(app)) return "";
            ConnectivityManager cm = app.getSystemService(ConnectivityManager.class);
            Network network = cm.getActiveNetwork();
            if (network == null) return "";
            NetworkCapabilities caps = cm.getNetworkCapabilities(network);
            if (caps == null || !caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                    || !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
                    || caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
                    || caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) return "";
            LinkProperties props = cm.getLinkProperties(network);
            if (props == null) return "";
            // getConnectionInfo also works on API 29-30. Check the Wi-Fi IPv4 against the
            // active default network so an in-flight handover cannot authorize a different site.
            WifiInfo info = app.getSystemService(WifiManager.class).getConnectionInfo();
            if (info == null || !network.equals(cm.getActiveNetwork())) return "";
            for (LinkAddress link : props.getLinkAddresses()) {
                InetAddress ip = link.getAddress();
                int prefix = link.getPrefixLength();
                if (!(ip instanceof Inet4Address) || !Lan.allowed(ip, prefix, ip)) continue;
                int value = 0;
                for (byte octet : ip.getAddress()) value = (value << 8) | (octet & 255);
                if (Integer.reverseBytes(value) != info.getIpAddress()) continue;
                return WifiStamp.id(info.getSSID(), info.getBSSID(), value, prefix);
            }
        } catch (RuntimeException denied) {
            // Revoked permission, restricted user, unavailable Wi-Fi or locked storage.
        }
        return "";
    }
}
