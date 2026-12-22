package dev.jogak.cloud;

import java.nio.charset.StandardCharsets;
import java.util.zip.CRC32;

/** One continuous battery-only trial. Only elapsed realtime earns credit. */
final class BatteryTrial {
    static final int LOW_LEVEL = 10;
    private static final long DAY_MS = 24L * 60 * 60 * 1000;
    private static final long MAX_GAP_MS = 120_000;

    interface Store {
        String read();
        boolean write(String value);
    }

    static final class Snapshot {
        final String state, reason;
        final long seconds, samples, gapSeconds, startedAt, endedAt;
        final int startLevel, endLevel;

        private Snapshot(BatteryTrial t) {
            state = t.state;
            reason = t.reason;
            seconds = t.healthyMs / 1000;
            samples = t.samples;
            // A 120,001 ms gap must not appear to be within the 120 s limit.
            gapSeconds = t.gapMs / 1000 + (t.gapMs % 1000 == 0 ? 0 : 1);
            startedAt = t.startedAt;
            endedAt = t.active() ? 0 : t.lastWall;
            startLevel = t.startLevel;
            endLevel = t.endLevel;
        }
    }

    private final Store store;
    private String state = "idle", reason = "";
    private long healthyMs, samples, gapMs, startedAt, lastWall;
    private int startLevel = -1, endLevel = -1;
    // A new service instance must never resume a timed interval.
    private long lastElapsed;

    BatteryTrial(Store store) {
        this.store = store;
        try {
            String value = store.read();
            if (value == null || value.isEmpty()) return;
            restore(value);
        } catch (RuntimeException invalid) {
            reset("failed");
            reason = "storage";
            return;
        }
        if ("running".equals(state)) interrupt("restart");
    }

    synchronized Snapshot snapshot() {
        return new Snapshot(this);
    }

    private boolean active() {
        return "armed".equals(state) || "running".equals(state);
    }

    private void reset(String next) {
        state = next;
        reason = "";
        healthyMs = samples = gapMs = startedAt = lastWall = lastElapsed = 0;
        startLevel = endLevel = -1;
    }

    synchronized boolean arm() {
        if (active()) return false;
        reset("armed");
        return save();
    }

    synchronized boolean cancel() {
        if (!active()) return false;
        state = "cancelled";
        reason = "user";
        return save();
    }

    /** Event callbacks have no clock sample. End at the last observation. */
    synchronized void interrupt(String why) {
        if (!"running".equals(state)) return;
        state = "failed";
        reason = failureCode(why);
        save();
    }

    // Never persist raw network or process error text.
    private static String failureCode(String why) {
        if (why == null) return "probe";
        switch (why) {
            case "power": case "screen": case "service": case "low": case "gap":
            case "restart": case "network": case "storage": case "probe":
                return why;
            default:
                return "probe";
        }
    }

    synchronized void tick(long elapsedMs, long wallMs, boolean plugged, boolean interactive,
                           int level, String failure) {
        if (!active()) return;
        if (level < 0 || level > 100) level = -1;
        String why = "";
        if (plugged) why = "power";
        else if (interactive) why = "screen";
        else if (level == -1) why = "probe";
        else if (level <= LOW_LEVEL) why = "low";
        else if (!"".equals(failure)) why = failureCode(failure);

        if ("armed".equals(state)) {
            if (!why.isEmpty() || elapsedMs < 0) {
                save();
                return;
            }
            state = "running";
            startedAt = wallMs;
            startLevel = level;
        } else if (elapsedMs < lastElapsed) {
            why = "restart";
        } else {
            long delta = elapsedMs - lastElapsed;
            gapMs = Math.max(gapMs, delta);
            if (delta > MAX_GAP_MS) why = "gap";
            if (why.isEmpty()) healthyMs += delta;
        }
        samples++;
        lastElapsed = elapsedMs;
        lastWall = wallMs;
        endLevel = level;
        // A failed observation at the deadline never completes a trial.
        if (!why.isEmpty()) {
            state = "failed";
            reason = why;
        } else if (healthyMs >= DAY_MS) {
            state = "passed";
        }
        save();
    }

    private boolean save() {
        if (write()) return true;
        state = "failed";
        reason = "storage";
        // A failed commit can still change an in-memory preference. Replace it
        // with a failure, especially if we were about to report a pass.
        write();
        return false;
    }

    private static String checksum(String body) {
        CRC32 crc = new CRC32();
        crc.update(body.getBytes(StandardCharsets.UTF_8));
        return Long.toHexString(crc.getValue());
    }

    private boolean write() {
        String body = "1:" + state + ":" + reason + ":" + healthyMs + ":" + samples + ":" + gapMs
            + ":" + startedAt + ":" + lastWall + ":" + startLevel + ":" + endLevel;
        try {
            return store.write(body + ":" + checksum(body));
        } catch (RuntimeException unavailable) {
            return false;
        }
    }

    private void restore(String value) {
        if (value.length() > 256) throw new IllegalArgumentException();
        String[] f = value.split(":", -1);
        if (f.length != 11 || !"1".equals(f[0])
                || !checksum(value.substring(0, value.lastIndexOf(':'))).equals(f[10]))
            throw new IllegalArgumentException();
        state = f[1];
        reason = f[2];
        healthyMs = Long.parseLong(f[3]);
        samples = Long.parseLong(f[4]);
        gapMs = Long.parseLong(f[5]);
        startedAt = Long.parseLong(f[6]);
        lastWall = Long.parseLong(f[7]);
        startLevel = Integer.parseInt(f[8]);
        endLevel = Integer.parseInt(f[9]);
        if (healthyMs < 0 || samples < 0 || gapMs < 0 || startLevel < -1 || startLevel > 100
                || endLevel < -1 || endLevel > 100) throw new IllegalArgumentException();
        switch (state) {
            case "armed":
                if (samples == 0 && healthyMs == 0 && reason.isEmpty()) return;
                break;
            case "running":
            case "passed":
                if (reason.isEmpty() && samples > 0 && gapMs <= MAX_GAP_MS
                        && startLevel > LOW_LEVEL && endLevel > LOW_LEVEL
                        && (healthyMs >= DAY_MS) == "passed".equals(state)) return;
                break;
            case "cancelled":
                if ("user".equals(reason)) return;
                break;
            case "failed":
                if (failureCode(reason).equals(reason)) return;
                break;
            default:
                break;
        }
        throw new IllegalArgumentException();
    }
}
