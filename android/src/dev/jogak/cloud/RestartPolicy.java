package dev.jogak.cloud;

import java.util.HashMap;
import java.util.Map;

/** Per-engine watchdog. The caller supplies monotonic elapsed time and serializes engine actions. */
final class RestartPolicy {
    private static final long[] DELAYS_MS = {3_500, 7_000, 14_000, 28_000, 56_000, 112_000, 300_000};
    private static final long STABLE_MS = 60_000;
    private final Map<String, Retry> retries = new HashMap<>();
    private int attempts;

    private static final class Retry {
        long downSince = -1, runningSince = -1;
        int delayIndex;
    }

    /** A true result reserves one automatic start. Skip observation during maintenance or shutdown. */
    synchronized boolean shouldRestart(String name, String state, boolean desired, long nowMillis) {
        if (!desired || "stopping".equals(state)) {
            reset(name);
            return false;
        }
        Retry retry = retries.get(name);
        if (!"idle".equals(state) && !"error".equals(state)) {
            if (retry == null) return false;
            retry.downSince = -1;
            if (!"running".equals(state)) {
                retry.runningSince = -1;
            } else if (retry.runningSince < 0 || nowMillis < retry.runningSince) {
                retry.runningSince = nowMillis;
            } else if (nowMillis - retry.runningSince >= STABLE_MS) {
                reset(name);
            }
            return false;
        }
        if (retry == null) {
            retry = new Retry();
            retries.put(name, retry);
        }
        retry.runningSince = -1;
        if (retry.downSince < 0 || nowMillis < retry.downSince) retry.downSince = nowMillis;
        if (nowMillis - retry.downSince < DELAYS_MS[retry.delayIndex]) return false;

        // A slow poll grants only one attempt, even after a long sleep.
        retry.downSince = nowMillis;
        if (retry.delayIndex < DELAYS_MS.length - 1) retry.delayIndex++;
        if (attempts < Integer.MAX_VALUE) attempts++;
        return true;
    }

    synchronized void reset(String name) {
        retries.remove(name);
    }

    /** Total automatic start attempts since this service instance was created. */
    synchronized int count() {
        return attempts;
    }
}
