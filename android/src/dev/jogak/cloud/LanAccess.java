package dev.jogak.cloud;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.LongSupplier;

/** One-time codes and temporary sessions for one listener plus optional trusted browsers. */
final class LanAccess {
    private static final long CODE_MS = 5 * 60_000L;
    private static final long SESSION_MS = 8 * 60 * 60_000L;
    private static final long WINDOW_MS = 60_000L;
    static final int MAX_SESSIONS = 8;
    private static final int MAX_CODE_FAILURES = 5;
    private static final int MAX_WINDOW_FAILURES = 10;
    private static final String HEX = "0123456789abcdef";

    private final SecureRandom random = new SecureRandom();
    private final LongSupplier clock;
    private final List<Session> sessions = new ArrayList<>();
    private TrustedBrowsers trusted;
    private String code = "";
    private boolean control, closed;
    private long issuedAt, windowStart;
    private int failures, windowFailures;

    LanAccess() { this(System::currentTimeMillis); }

    LanAccess(LongSupplier clock) { this(clock, null); }

    LanAccess(LongSupplier clock, TrustedBrowsers trusted) {
        this.clock = clock;
        this.trusted = trusted;
    }

    synchronized void setTrusted(TrustedBrowsers trusted) {
        if (!closed) this.trusted = trusted;
    }

    synchronized boolean canRemember() { return trusted != null; }

    synchronized void issue(boolean control) {
        if (closed) return;
        long now = refresh();
        if (sessionCount() >= MAX_SESSIONS) return;
        String previous = code;
        do {
            code = String.format(Locale.ROOT, "%08d", random.nextInt(100_000_000));
        } while (code.equals(previous));
        this.control = control;
        issuedAt = now;
        failures = 0;
    }

    synchronized String code() {
        refresh();
        return code;
    }

    synchronized int remaining() {
        long now = refresh();
        return code.isEmpty() ? 0 : (int) ((CODE_MS - (now - issuedAt) + 999) / 1000);
    }

    synchronized boolean control() {
        refresh();
        return control;
    }

    synchronized String login(String peer, String candidate) {
        return login(peer, candidate, false);
    }

    synchronized String login(String peer, String candidate, boolean remember) {
        long now = refresh();
        if (remember && trusted == null) return null;
        if (code.isEmpty() || peer == null || peer.isEmpty()
                || windowFailures >= MAX_WINDOW_FAILURES) return null;
        if (!matches(code, candidate)) {
            // One fixed budget for the whole listener, even across peers and code rotations.
            if (windowFailures++ == 0) windowStart = now;
            if (++failures >= MAX_CODE_FAILURES) clearCode();
            return null;
        }
        if (sessionCount() >= MAX_SESSIONS) return null;
        String token = newToken();
        int role = control ? 2 : 1;
        if (remember) {
            if (!trusted.remember(token, role)) return null;
        } else {
            sessions.add(new Session(peer, TrustedBrowsers.hash(token), role, now));
        }
        clearCode();
        return token;
    }

    synchronized int role(String peer, String token) {
        return role(peer, token, false);
    }

    synchronized int role(String peer, String token, boolean local) {
        refresh();
        if (closed || peer == null || peer.isEmpty() || token == null || token.length() != 64) return 0;
        String digest = TrustedBrowsers.hash(token);
        for (Session session : sessions) {
            if (session.matches(peer, digest)) return session.role;
        }
        return local && trusted != null ? trusted.role(token) : 0;
    }

    synchronized void logout(String peer, String token) {
        logout(peer, token, false);
    }

    synchronized boolean logout(String peer, String token, boolean local) {
        if (token == null || token.length() != 64) return true;
        String digest = TrustedBrowsers.hash(token);
        sessions.removeIf(session -> session.matches(peer, digest));
        return !local || trusted == null || trusted.forget(token);
    }

    private int sessionCount() {
        return sessions.size() + (trusted == null ? 0 : trusted.count());
    }

    synchronized int count() {
        refresh();
        return sessionCount();
    }

    synchronized boolean revoke() { return revoke(null); }

    // A manually shared dashboard on a second Wi-Fi has no attached store.
    // Owner revocation must still invalidate grants saved on the trusted Wi-Fi.
    synchronized boolean revoke(TrustedBrowsers saved) {
        clearCode();
        sessions.clear();
        boolean ok = trusted == null || trusted.clear();
        if (saved != null && saved != trusted && !saved.clear()) ok = false;
        return ok;
    }

    synchronized void close() {
        closed = true;
        trusted = null; // Reboot and network loss discard only short-lived logins.
        clearCode();
        sessions.clear();
    }

    private void clearCode() {
        code = "";
        control = false;
    }

    private long refresh() {
        long now = clock.getAsLong();
        if (now < issuedAt || now - issuedAt >= CODE_MS) clearCode();
        sessions.removeIf(session -> now < session.start || now - session.start >= SESSION_MS);
        if (now < windowStart || now - windowStart >= WINDOW_MS) windowFailures = 0;
        return now;
    }

    private static boolean matches(String expected, String candidate) {
        return candidate != null && expected.length() == candidate.length()
                && MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8),
                                         candidate.getBytes(StandardCharsets.UTF_8));
    }

    private String newToken() {
        byte[] bytes = new byte[32];
        random.nextBytes(bytes);
        StringBuilder token = new StringBuilder(64);
        for (byte b : bytes) token.append(HEX.charAt((b & 255) >>> 4)).append(HEX.charAt(b & 15));
        return token.toString();
    }

    private static final class Session {
        final String peer, digest;
        final int role;
        final long start;

        Session(String peer, String digest, int role, long start) {
            this.peer = peer;
            this.digest = digest;
            this.role = role;
            this.start = start;
        }

        boolean matches(String peer, String digest) {
            return this.peer.equals(peer) && LanAccess.matches(this.digest, digest);
        }
    }
}
