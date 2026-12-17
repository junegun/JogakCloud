package dev.jogak.cloud;

public final class WifiStampTest {
    static void check(boolean value) { if (!value) throw new AssertionError(); }

    public static void main(String[] args) {
        String mac="12:34:56:ab:cd:ef";
        String a=WifiStamp.id("lab", mac, 0xc0a80101, 24);
        check(a.matches("[a-f0-9]{64}"));
        check(a.equals(WifiStamp.id("lab", mac.toUpperCase(java.util.Locale.ROOT), 0xc0a801fb, 24)));
        check(!a.equals(WifiStamp.id("lab", mac, 0xc0a80201, 24)));
        check(!a.equals(WifiStamp.id("lab", mac, 0xc0a80101, 25)));
        check(!a.equals(WifiStamp.id("other", mac, 0xc0a80101, 24)));
        check(!a.equals(WifiStamp.id("lab", "12:34:56:00:00:01", 0xc0a80101, 24)));
        check(WifiStamp.id("<unknown ssid>", mac, 0xc0a80101, 24).isEmpty());
        for(String bad:new String[]{"",null,"00:00:00:00:00:00","02:00:00:00:00:00","ff:ff:ff:ff:ff:ff","bad"})
            check(WifiStamp.id("lab",bad,0xc0a80101,24).isEmpty());
        System.out.println("Access point binding, DHCP changes and redaction checks passed");
    }
}
