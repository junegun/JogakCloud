package dev.jogak.cloud;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.List;
import java.util.function.LongSupplier;

/** A single owner-approved network. Only salted digests and grant metadata leave memory. */
final class TrustedBrowsers {
    static final int MAX_AGE_SECONDS = 30 * 24 * 60 * 60;

    interface Store {
        String read();
        boolean write(String value);
    }

    private final Store store;
    private final String scope;
    private final LongSupplier wallClock;
    private boolean failed;

    TrustedBrowsers(Store store, String networkId) {
        this(store, networkId, System::currentTimeMillis);
    }

    TrustedBrowsers(Store store, String networkId, LongSupplier wallClock) {
        if (networkId == null || networkId.trim().isEmpty()) throw new IllegalArgumentException();
        this.store = store;
        this.scope = hash("JogakCloud-browser-v1:" + networkId);
        this.wallClock = wallClock;
    }

    static String hash(String value) {
        try {
            byte[] bytes = MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
            StringBuilder text = new StringBuilder(64);
            for (byte b : bytes) text.append(Character.forDigit((b >>> 4) & 15, 16))
                                     .append(Character.forDigit(b & 15, 16));
            return text.toString();
        } catch (NoSuchAlgorithmException impossible) {
            throw new AssertionError(impossible);
        }
    }

    private String digest(long issued, int role, String token) {
        // Bind the token to the original scope, issue time and permission.
        return hash(scope + ":" + issued + ":" + role + ":" + token);
    }

    private static final class Grant {
        final long issued;
        final int role;
        final String digest;
        Grant(long issued, int role, String digest) {
            this.issued = issued;
            this.role = role;
            this.digest = digest;
        }
    }

    private boolean save(List<Grant> grants) {
        StringBuilder text = new StringBuilder();
        if (!grants.isEmpty()) {
            text.append(scope);
            for (Grant g : grants) {
                text.append('\n').append(g.issued).append(':').append(g.role).append(':').append(g.digest);
            }
        }
        failed = !store.write(text.toString());
        return !failed;
    }

    /** Re-read on use so owner revocation also affects a recreated listener. */
    private List<Grant> current(long now) {
        List<Grant> grants = new ArrayList<>();
        if (failed) return grants;
        String data = store.read();
        if (data == null || data.isEmpty() || data.length() > 1024) return grants;
        String[] lines = data.split("\n", -1);
        if (!scope.equals(lines[0]) || lines.length > LanAccess.MAX_SESSIONS + 1) return grants;
        for (int i = 1; i < lines.length; i++) {
            if (!lines[i].matches("[0-9]{1,18}:[12]:[0-9a-f]{64}")) continue;
            String[] fields = lines[i].split(":");
            long issued = Long.parseLong(fields[0]);
            if (now >= issued && now - issued < MAX_AGE_SECONDS * 1000L)
                grants.add(new Grant(issued, Integer.parseInt(fields[1]), fields[2]));
        }
        // Expired grants and clock rollback cannot revive when the clock changes again.
        if (grants.size() != lines.length - 1 && !save(grants)) grants.clear();
        return grants;
    }

    synchronized boolean remember(String token, int role) {
        long now = wallClock.getAsLong();
        List<Grant> grants = current(now);
        if (failed || now < 0 || grants.size() >= LanAccess.MAX_SESSIONS ||
                role < 1 || role > 2 || token == null || !token.matches("[0-9a-f]{64}")) return false;
        grants.add(new Grant(now, role, digest(now, role, token)));
        return save(grants);
    }

    private Grant find(List<Grant> grants, String token) {
        if (token == null || !token.matches("[0-9a-f]{64}")) return null;
        for (Grant g : grants) {
            if (MessageDigest.isEqual(g.digest.getBytes(StandardCharsets.US_ASCII),
                    digest(g.issued, g.role, token).getBytes(StandardCharsets.US_ASCII))) return g;
        }
        return null;
    }

    synchronized int role(String token) {
        Grant g = find(current(wallClock.getAsLong()), token);
        return g == null ? 0 : g.role;
    }

    synchronized int count() { return current(wallClock.getAsLong()).size(); }

    synchronized boolean forget(String token) {
        List<Grant> grants = current(wallClock.getAsLong());
        Grant g = find(grants, token);
        return g == null ? !failed : grants.remove(g) && save(grants);
    }

    synchronized boolean clear() { return save(new ArrayList<>()); }
}
