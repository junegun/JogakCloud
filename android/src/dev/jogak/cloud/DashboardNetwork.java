package dev.jogak.cloud;

import java.net.Inet4Address;
import java.net.InetAddress;

/** Optional second source range for the HTTPS sign-in page only. No DNS lookups. */
final class DashboardNetwork {
    static final DashboardNetwork LOCAL = new DashboardNetwork("", 0, 0);
    final String cidr;
    private final int base, mask;

    private DashboardNetwork(String cidr, int base, int mask) {
        this.cidr = cidr;
        this.base = base;
        this.mask = mask;
    }

    static DashboardNetwork parse(String value) {
        if (value == null || value.isEmpty()) return LOCAL;
        if (!value.matches("[0-9]{1,3}(?:[.][0-9]{1,3}){3}/[0-9]{2}"))
            throw new IllegalArgumentException();
        String[] parts = value.split("[./]");
        int base = 0;
        for (int i = 0; i < 4; i++) {
            int octet = Integer.parseInt(parts[i]);
            if (octet > 255 || !Integer.toString(octet).equals(parts[i])) throw new IllegalArgumentException();
            base = (base << 8) | octet;
        }
        int bits = Integer.parseInt(parts[4]);
        if (bits < 16 || bits > 32 || ((base >>> 24) != 10 && (base >>> 20) != 0xac1
                && (base >>> 16) != 0xc0a8)) throw new IllegalArgumentException();
        int mask = -1 << (32 - bits);
        if ((base & mask) != base) throw new IllegalArgumentException();
        return new DashboardNetwork(value, base, mask);
    }

    boolean accepts(InetAddress peer) {
        if (this == LOCAL || !(peer instanceof Inet4Address)) return false;
        int address = 0;
        for (byte b : peer.getAddress()) address = (address << 8) | (b & 255);
        if ((address & mask) != base) return false;
        // Both endpoints of /31 and the single address of /32 are usable.
        return ~mask < 2 || ((address & ~mask) != 0 && (address & ~mask) != ~mask);
    }
}
