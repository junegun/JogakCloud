package dev.jogak.cloud;

import java.net.InetAddress;

/** Host-JVM checks for the exact subnet predicate. No sockets or Android runtime required. */
public final class LanTest {
    private static void check(String host, int bits, String client, boolean expected) throws Exception {
        if (Lan.allowed(InetAddress.getByName(host), bits, InetAddress.getByName(client)) != expected)
            throw new AssertionError(host + "/" + bits + " <- " + client);
    }

    public static void main(String[] args) throws Exception {
        check("192.168.1.150", 25, "192.168.1.129", true);
        check("192.168.1.150", 25, "192.168.1.126", false);
        check("192.168.1.150", 25, "192.168.1.128", false);
        check("192.168.1.150", 25, "192.168.1.255", false);
        check("192.168.1.2", 24, "192.168.2.2", false);
        check("192.168.1.2", 24, "::1", false);
        check("192.168.1.2", 24, "127.0.0.1", false);
        check("192.168.1.2", 15, "192.168.1.3", false);
        check("172.16.0.1", 12, "172.31.255.254", true);
        check("172.16.0.1", 12, "172.32.0.2", false);
        check("172.32.0.1", 24, "172.32.0.2", false);
        check("10.1.2.1", 30, "10.1.2.2", true);
        check("10.1.2.1", 31, "10.1.2.2", false);
        check("10.1.2.1", 0, "10.1.2.2", false);
        check("10.1.2.1", -1, "10.1.2.2", false);
        check("10.1.2.1", 8, "10.2.3.4", true);
        check("100.64.1.1", 10, "100.64.2.3", false);
        check("169.254.1.1", 16, "169.254.1.2", false);
        check("::1", 64, "10.1.2.3", false);
        DashboardNetwork subnet = DashboardNetwork.parse("192.168.56.0/24");
        if (!subnet.accepts(InetAddress.getByName("192.168.56.42"))
                || subnet.accepts(InetAddress.getByName("192.168.55.42"))
                || subnet.accepts(InetAddress.getByName("192.168.56.0"))
                || subnet.accepts(InetAddress.getByName("192.168.56.255"))
                || subnet.accepts(InetAddress.getByName("::1"))
                || DashboardNetwork.parse("").accepts(InetAddress.getByName("192.168.56.42")))
            throw new AssertionError("optional network scope");
        if (!DashboardNetwork.parse("172.31.48.9/32").accepts(InetAddress.getByName("172.31.48.9"))
                || DashboardNetwork.parse("172.31.48.9/32").accepts(InetAddress.getByName("172.31.48.10"))
                || !DashboardNetwork.parse("10.20.0.0/16").accepts(InetAddress.getByName("10.20.7.42"))
                || !DashboardNetwork.parse("10.20.0.0/31").accepts(InetAddress.getByName("10.20.0.1")))
            throw new AssertionError("prefix boundary");
        for (String input : new String[]{"0.0.0.0/0", "8.8.8.0/24", "100.64.0.0/16", "172.32.0.0/16",
                "10.0.0.0/15", "172.15.0.0/24", "10.1.0.1/24", "192.168.01.0/24", "192.168.1.0/33",
                "10.257.0.0/24", "::1/32", "localhost/24", "127.0.0.1/32", "10.2.2.2"}) {
            try {
                DashboardNetwork.parse(input);
                throw new AssertionError("unexpected network accepted");
            } catch (IllegalArgumentException expected) {}
        }
        System.out.println("LAN and additional dashboard network checks passed");
    }
}
