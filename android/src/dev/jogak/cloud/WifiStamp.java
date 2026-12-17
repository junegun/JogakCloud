package dev.jogak.cloud;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Locale;

/** An access point and its subnet, independent of the device's DHCP lease. */
final class WifiStamp {
    private WifiStamp() {}

    static String id(String ssid, String bssid, int ip, int prefix) {
        if (ssid == null || ssid.isEmpty() || "\"\"".equals(ssid) || "<unknown ssid>".equalsIgnoreCase(ssid)
                || bssid == null || prefix < 8 || prefix > 30) return "";
        String mac = bssid.toLowerCase(Locale.ROOT);
        if (!mac.matches("[0-9a-f][02468ace](:[0-9a-f]{2}){5}")
                || "02:00:00:00:00:00".equals(mac) || "00:00:00:00:00:00".equals(mac)) return "";
        int subnet = ip & (-1 << (32 - prefix));
        String input = "JogakCloud/wifi/1/" + prefix + "/" + subnet + "/" + mac + "/" + ssid;
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(input.getBytes(StandardCharsets.UTF_8));
            StringBuilder out = new StringBuilder(64);
            for (byte b : digest) out.append(Integer.toHexString((b & 255) + 256).substring(1));
            return out.toString();
        } catch (NoSuchAlgorithmException unavailable) {
            return "";
        }
    }
}
