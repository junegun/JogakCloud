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
        System.out.println("19 LAN address checks passed");
    }
}
