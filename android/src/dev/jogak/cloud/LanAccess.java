package dev.jogak.cloud;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.LongSupplier;

/** In-memory browser access scoped to one Wi-Fi listener. */
final class LanAccess {
    private static final long CODE_MS = 5 * 60_000L;
    private static final long SESSION_MS = 8 * 60 * 60_000L;
    private static final long WINDOW_MS = 60_000L;
    private static final int MAX_SESSIONS = 8;
    private static final int MAX_CODE_FAILURES = 5;
    private static final int MAX_WINDOW_FAILURES = 10;
    private static final String HEX = "0123456789abcdef";

    private final SecureRandom random = new SecureRandom();
    private final LongSupplier clock;
    private final List<Session> sessions = new ArrayList<>();
    private String code = "";
    private boolean control, closed;
    private long issuedAt, windowStart;
    private int failures, windowFailures;

    LanAccess() { this(System::currentTimeMillis); }

    LanAccess(LongSupplier clock) { this.clock = clock; }

    synchronized void issue(boolean control) {
        if (closed) return;
        long now = refresh();
        if (sessions.size() >= MAX_SESSIONS) return;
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
        long now = refresh();
        if (code.isEmpty() || peer == null || peer.isEmpty()
                || windowFailures >= MAX_WINDOW_FAILURES) return null;
        if (!matches(code, candidate)) {
            // One fixed budget for the whole listener, even across peers and code rotations.
            if (windowFailures++ == 0) windowStart = now;
            if (++failures >= MAX_CODE_FAILURES) clearCode();
            return null;
        }
        String token = newToken();
        sessions.add(new Session(peer, token, control ? 2 : 1, now));
        clearCode();
        return token;
    }

    synchronized int role(String peer, String token) {
        refresh();
        for (Session session : sessions) {
            if (session.matches(peer, token)) return session.role;
        }
        return 0;
    }

    synchronized void logout(String peer, String token) {
        sessions.removeIf(session -> session.matches(peer, token));
    }

    synchronized int count() {
        refresh();
        return sessions.size();
    }

    synchronized void revoke() {
        clearCode();
        sessions.clear();
    }

    synchronized void close() {
        closed = true;
        revoke();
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
        final String peer, token;
        final int role;
        final long start;

        Session(String peer, String token, int role, long start) {
            this.peer = peer;
            this.token = token;
            this.role = role;
            this.start = start;
        }

        boolean matches(String peer, String token) {
            return this.peer.equals(peer) && LanAccess.matches(this.token, token);
        }
    }
}
